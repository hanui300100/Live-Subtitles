"""faster-whisper 기반 실시간(스트리밍) 음성 인식.

동작 방식
- 오디오 청크를 버퍼에 쌓으면서 음량으로 말소리/무음을 구분한다.
- 말하는 중에는 partial_interval 마다 버퍼 전체를 빠르게 인식해 '부분 자막'을 보낸다.
  (CPU 에서는 작은 미리보기 모델(base)을 써서 1초 안팎으로 갱신)
- silence_ms 이상 조용해지면 문장을 확정한다.
  · 미리보기 결과를 즉시 '임시 확정 자막'으로 보내고 (바로 번역 시작)
  · 별도 스레드에서 선택한 정확한 모델로 다시 인식해 결과가 다르면 교체한다.
- 배경음 때문에 무음이 오지 않으면, Whisper 가 나눈 구간 중 끝난 구간부터 확정한다.

on_final(seg_id, text, duration, lang, provisional)
  provisional=True  : 미리보기 결과(곧 교체될 수 있음)
  provisional=False : 최종 결과 (text 가 비면 해당 줄 삭제)
"""
from __future__ import annotations

import itertools
import os
import queue
import re
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from .config import MODEL_DIR, Config

SR = 16000
PREVIEW_MODEL = "base"       # CPU 미리보기
PREVIEW_MODEL_GPU = "small"  # AMD GPU(Vulkan) 미리보기
_DEBUG = bool(os.environ.get("SUBTRANS_DEBUG"))
_MODEL_RANK = {"tiny": 0, "base": 1, "small": 2, "medium": 3, "large-v3-turbo": 4, "large-v3": 5}
_SEG_IDS = itertools.count(1)  # 세션이 바뀌어도 겹치지 않는 문장 번호

# Whisper 가 무음/음악에서 자주 만들어내는 환각 문구
_HALLUCINATION_SUBSTR = [
    "thank you for watching", "thanks for watching", "please subscribe",
    "subtitles by", "amara.org", "transcribed by", "subscribe to",
    "시청해주셔서 감사합니다", "시청해 주셔서 감사합니다", "구독과 좋아요", "구독 좋아요",
    "자막 제공", "mbc 뉴스", "ご視聴ありがとうございました", "チャンネル登録",
    "请不吝点赞", "订阅", "訂閱", "字幕由", "字幕提供",
]
_HALLUCINATION_EXACT = {
    "you", "thank you", "thanks", "bye", "okay", "감사합니다", "네", "ありがとうございました",
    "谢谢", "谢谢观看", "다음 영상에서 만나요",
}


def _norm(t: str) -> str:
    return re.sub(r"[\s\.\,\!\?…·。、！？]+", " ", t.lower()).strip()


def is_hallucination(text: str, no_speech_prob: float, avg_logprob: float) -> bool:
    n = _norm(text)
    if not n:
        return True
    if any(s in n for s in _HALLUCINATION_SUBSTR):
        return True
    if n in _HALLUCINATION_EXACT and (no_speech_prob > 0.3 or avg_logprob < -0.7):
        return True
    # 같은 글자/단어의 과도한 반복
    if re.search(r"(.{1,8})\1{5,}", n.replace(" ", "")):
        return True
    return False


# faster-whisper(CTranslate2)가 NVIDIA GPU 에서 쓰는 CUDA 12 라이브러리 (CTranslate2 에 포함되지 않음)
_CUDA_DLLS = ("cublas64_12.dll", "cublasLt64_12.dll", "cudnn_ops64_9.dll", "cudnn_cnn64_9.dll")
CUDA_HELP = ("NVIDIA GPU(CUDA)를 쓰려면 cuBLAS·cuDNN 라이브러리를 설치하세요:\n"
             "%USERPROFILE%\\SubTrans\\venv\\Scripts\\python.exe -m pip install "
             "nvidia-cublas-cu12 \"nvidia-cudnn-cu12==9.*\"\n"
             "또는 연산 장치를 'AMD / Intel GPU (Vulkan)'로 바꾸세요 (NVIDIA 에서도 동작).")
_cuda_ok: Optional[bool] = None


def _add_nvidia_pip_dirs() -> None:
    """pip 로 설치한 nvidia-cublas-cu12 / nvidia-cudnn-cu12 의 DLL 폴더(nvidia/*/bin)를 검색 경로에 넣는다."""
    import glob
    import importlib.util
    try:
        spec = importlib.util.find_spec("nvidia")
    except Exception:
        spec = None
    if spec is None or not spec.submodule_search_locations:
        return
    path = os.environ.get("PATH", "")
    for base in spec.submodule_search_locations:
        for d in glob.glob(os.path.join(base, "*", "bin")):
            if d not in path:
                path = d + os.pathsep + path  # CTranslate2 는 PATH 를 포함한 기본 순서로 DLL 을 찾는다
                try:
                    os.add_dll_directory(d)
                except OSError:
                    pass
    os.environ["PATH"] = path


def cuda_available() -> bool:
    """NVIDIA GPU 가 있고 CUDA 12 라이브러리(cuBLAS, cuDNN 9)도 불러올 수 있는지."""
    global _cuda_ok
    if _cuda_ok is None:
        _cuda_ok = False
        try:
            import ctranslate2
            if ctranslate2.get_cuda_device_count() > 0:
                _add_nvidia_pip_dirs()
                import ctypes
                for dll in _CUDA_DLLS:
                    ctypes.WinDLL(dll, winmode=0)  # 0 = PATH 포함 기본 검색 (CTranslate2 와 같은 방식)
                _cuda_ok = True
        except Exception as e:
            if _DEBUG:
                print(f"  [cuda] 사용 불가: {e}", flush=True)
    return _cuda_ok


def resolve_device(pref: str) -> Tuple[str, str]:
    """(장치, 연산 형식). vulkan 은 whisper.cpp 엔진(AMD/Intel/NVIDIA GPU)을 뜻한다.
    auto 는 CUDA 라이브러리까지 갖춰진 NVIDIA GPU 일 때만 GPU, 아니면 CPU."""
    if pref == "cpu":
        return "cpu", "int8"
    if pref == "vulkan":
        return "vulkan", "ggml"
    if pref in ("auto", "cuda") and cuda_available():
        return "cuda", "float16"
    if pref == "cuda":
        raise RuntimeError(CUDA_HELP)
    return "cpu", "int8"


class ModelCache:
    """모델은 무거우므로 시작/정지 사이에 재사용한다."""
    _lock = threading.Lock()
    _models: Dict[tuple, object] = {}

    @classmethod
    def get(cls, size: str, device: str, compute: str, gpu_index: int = 0,
            status: Optional[Callable[[str], None]] = None):
        key = (size, device, compute, gpu_index if device != "cpu" else 0)
        with cls._lock:
            m = cls._models.get(key)
            if m is None:
                if device == "vulkan":
                    from .whispercpp import WhisperCppModel
                    m = WhisperCppModel(size, gpu_device=gpu_index, status=status)
                else:
                    from faster_whisper import WhisperModel
                    threads = min(8, max(1, (os.cpu_count() or 4) // 2))
                    m = WhisperModel(size, device=device, compute_type=compute,
                                     device_index=gpu_index if device == "cuda" else 0,
                                     cpu_threads=threads, download_root=MODEL_DIR)
                cls._models[key] = m
            return m, key

    @classmethod
    def keep_only(cls, keys: List[tuple]) -> None:
        with cls._lock:
            for k in list(cls._models):
                if k not in keys:
                    m = cls._models.pop(k)
                    if hasattr(m, "close"):  # GPU 메모리 즉시 반환
                        m.close()


class Transcriber(threading.Thread):
    def __init__(
        self,
        cfg: Config,
        audio_q: "queue.Queue[np.ndarray]",
        on_status: Callable[[str], None],
        on_partial: Callable[[str], None],
        on_final: Callable[[int, str, float, str, bool], None],
        on_error: Callable[[str], None],
    ):
        super().__init__(daemon=True, name="Transcriber")
        self.cfg = cfg
        self.q = audio_q
        self.on_status = on_status
        self.on_partial = on_partial
        self.on_final = on_final
        self.on_error = on_error
        self._halt = threading.Event()
        self.model = None          # 최종(정확) 모델
        self.preview_model = None  # 부분 자막용(빠른) 모델
        self.hybrid = False
        self.device_label = ""     # 실제로 쓰는 장치 (트레이 툴팁 표시용)
        self.detected_lang = ""    # 최근 문장의 언어 (번역 원문 언어로 사용)
        self._utt_lang: Optional[str] = None  # 현재 말하고 있는 문장의 언어
        self._final_q: "queue.Queue" = queue.Queue()
        self._final_thread: Optional[threading.Thread] = None

    def stop(self) -> None:
        self._halt.set()
        self._final_q.put(None)

    # ------------------------------------------------------------------ models
    def _load_models(self) -> None:
        device, compute = resolve_device(self.cfg.stt_device)
        size = self.cfg.model_size
        gpu = int(getattr(self.cfg, "gpu_index", 0))
        self.on_status(f"음성 인식 모델({size}) 준비 중… 처음 실행 시 다운로드로 몇 분 걸릴 수 있어요")
        self.model, key = ModelCache.get(size, device, compute, gpu, self.on_status)
        keys = [key]
        # 미리보기용 작은 모델: CPU 는 base, AMD GPU(Vulkan)는 small (측정: small ≈0.85초, turbo ≈2.4초/회)
        preview_size = PREVIEW_MODEL_GPU if device == "vulkan" else PREVIEW_MODEL
        self.hybrid = (self.cfg.fast_preview and device in ("cpu", "vulkan")
                       and _MODEL_RANK.get(size, 2) > _MODEL_RANK[preview_size])
        if self.hybrid:
            self.on_status(f"미리보기 모델({preview_size}) 준비 중…")
            self.preview_model, pkey = ModelCache.get(preview_size, device, compute, gpu, self.on_status)
            keys.append(pkey)
        else:
            self.preview_model = self.model
        ModelCache.keep_only(keys)  # 안 쓰는 모델은 메모리에서 내림
        name = getattr(self.model, "device_name", "")
        self.device_label = f"GPU: {name}" if name else ("NVIDIA GPU" if device == "cuda" else "CPU")
        if _DEBUG:
            print(f"  [model] {size} on {self.device_label}", flush=True)

    # ------------------------------------------------------------------ language
    def _lang_for_preview(self, audio: np.ndarray) -> Optional[str]:
        if self.cfg.source_lang != "auto":
            return self.cfg.source_lang
        if self._utt_lang:
            return self._utt_lang
        if len(audio) >= 1.5 * SR:  # 문장마다 한 번, 빠른 모델로 언어 감지
            return self._detect(audio)
        return self.detected_lang or None

    def _lang_for_commit(self, audio: np.ndarray) -> Optional[str]:
        if self.cfg.source_lang != "auto":
            return self.cfg.source_lang
        if self._utt_lang:
            return self._utt_lang
        if len(audio) >= 0.5 * SR:
            return self._detect(audio)
        return self.detected_lang or None

    def _detect(self, audio: np.ndarray) -> Optional[str]:
        try:
            lang, prob, _ = self.preview_model.detect_language(audio=self._gain(audio[-30 * SR:]))
            self._utt_lang = lang
            return lang
        except Exception:
            return self.detected_lang or None

    # ------------------------------------------------------------------ decode
    @staticmethod
    def _gain(audio: np.ndarray) -> np.ndarray:
        peak = float(np.abs(audio).max()) if len(audio) else 0.0
        if 0.0 < peak < 0.5:  # 작은 소리는 적당히 키워서 인식률 향상 (최대 10배)
            return audio * min(0.5 / peak, 10.0)
        return audio

    def _decode(self, audio: np.ndarray, final: bool, lang: Optional[str]) -> list:
        if len(audio) < SR * 0.3:
            return []
        model = self.model if final else self.preview_model
        t_start = time.perf_counter()
        segments, info = model.transcribe(
            self._gain(audio),
            language=lang,
            task="transcribe",
            beam_size=5 if final else 1,
            best_of=1,
            temperature=0.0,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=400, speech_pad_ms=200),
            condition_on_previous_text=False,
            no_speech_threshold=0.6,
            log_prob_threshold=-1.0,
            compression_ratio_threshold=2.4,
        )
        out = []
        for s in segments:
            if self._halt.is_set():
                break
            t = s.text.strip()
            if s.no_speech_prob > 0.6 and s.avg_logprob < -0.8:
                continue
            if s.compression_ratio > 2.6:
                continue
            if is_hallucination(t, s.no_speech_prob, s.avg_logprob):
                continue
            out.append(s)
        if _DEBUG:
            print(f"  [decode {'final' if final else 'prev '}] audio={len(audio)/SR:4.1f}s lang={lang} "
                  f"took={time.perf_counter()-t_start:4.2f}s segs={len(out)} q={self.q.qsize()}", flush=True)
        return out

    @staticmethod
    def _join(segs: list) -> str:
        return " ".join(s.text.strip() for s in segs).strip()

    # ------------------------------------------------------------------ commit
    def _commit(self, audio: np.ndarray, preview_text: str) -> None:
        """문장 하나를 확정한다. 이 문장의 언어 상태는 여기서 초기화된다."""
        lang = self._lang_for_commit(audio)
        self._utt_lang = None
        if lang:
            self.detected_lang = lang
        sid = next(_SEG_IDS)
        dur = len(audio) / SR
        if self.hybrid:
            if preview_text:
                self.on_final(sid, preview_text, dur, lang or "", True)
            self._final_q.put((sid, audio, lang, dur))
        else:
            text = self._join(self._decode(audio, final=True, lang=lang))
            self.on_final(sid, text, dur, lang or "", False)

    def _final_loop(self) -> None:
        """정확한 모델로 다시 인식해서 임시 자막을 교체 (미리보기 모드 전용)."""
        while True:
            item = self._final_q.get()
            if item is None or self._halt.is_set():
                return
            sid, audio, lang, dur = item
            try:
                text = self._join(self._decode(audio, final=True, lang=lang))
            except Exception as e:
                self.on_error(f"음성 인식 오류: {e}")
                return
            if not self._halt.is_set():
                self.on_final(sid, text, dur, lang or "", False)

    # -------------------------------------------------------------------- loop
    def run(self) -> None:
        try:
            self._load_models()
            self.on_status("")
        except Exception as e:
            self.on_error(f"모델 로딩 실패: {e}")
            return
        if self.hybrid:
            self._final_thread = threading.Thread(target=self._final_loop, daemon=True,
                                                  name="FinalDecoder")
            self._final_thread.start()

        cfg = self.cfg
        preroll = int(0.3 * SR)
        buf = np.zeros(0, np.float32)
        had_speech = False
        silence = 0
        noise_floor = 0.0
        last_partial_t = 0.0
        last_partial = ""
        last_preview: list = []      # 마지막 미리보기 결과
        last_preview_len = 0         # 그 결과가 커버한 버퍼 길이(샘플)

        def reset_utterance():
            nonlocal last_partial, last_preview, last_preview_len
            last_partial = ""
            last_preview = []
            last_preview_len = 0

        try:
            while not self._halt.is_set():
                chunks: List[np.ndarray] = []
                try:
                    chunks.append(self.q.get(timeout=0.1))
                    while True:
                        chunks.append(self.q.get_nowait())
                except queue.Empty:
                    pass

                for c in chunks:
                    rms = float(np.sqrt(np.mean(c * c))) if len(c) else 0.0
                    thr = max(cfg.vad_threshold, noise_floor * 2.5)
                    if rms > thr:
                        had_speech = True
                        silence = 0
                    else:
                        noise_floor = rms if noise_floor == 0.0 else 0.97 * noise_floor + 0.03 * rms
                        silence += len(c)
                    buf = np.concatenate((buf, c))

                if not had_speech:
                    if len(buf) > preroll:
                        buf = buf[-preroll:]
                    silence = 0
                    continue

                dur = len(buf) / SR
                soft_max = max(4.0, cfg.max_segment * 0.4)

                # 1) 무음 → 문장 확정
                if silence >= cfg.silence_ms * SR / 1000:
                    end = max(0, len(buf) - silence + int(0.2 * SR))
                    speech_part = buf[:end]
                    # 미리보기가 말 끝부분까지 못 봤으면 한 번 더 빠르게 인식
                    if self.hybrid and last_preview_len < end - int(0.3 * SR):
                        last_preview = self._decode(speech_part, False, self._lang_for_preview(speech_part))
                    self._commit(speech_part, self._join(last_preview) if self.hybrid else "")
                    self.on_partial("")
                    reset_utterance()
                    buf = buf[-preroll:]
                    had_speech = False
                    silence = 0
                    continue

                # 2) 말하는 중 → 부분 자막
                now = time.monotonic()
                if dur >= 0.6 and now - last_partial_t >= cfg.partial_interval:
                    segs = self._decode(buf, False, self._lang_for_preview(buf))
                    covered = len(buf)
                    # 길게 이어지는 말: 끝난 구간부터 확정 (또는 최대 길이 도달)
                    long_enough = dur >= soft_max and len(segs) >= 2 and segs[-2].end < dur - 0.8
                    if long_enough or (dur >= cfg.max_segment and len(segs) >= 2):
                        cut = int(segs[-1].start * SR)
                        self._commit(buf[:cut], self._join(segs[:-1]))
                        buf = buf[cut:]
                        covered -= cut
                        segs = segs[-1:]
                    elif dur >= cfg.max_segment:
                        self._commit(buf, self._join(segs))
                        reset_utterance()
                        buf = buf[-preroll:]
                        had_speech = False
                        self.on_partial("")
                        last_partial_t = time.monotonic()
                        continue
                    last_partial_t = time.monotonic()
                    last_preview, last_preview_len = segs, covered
                    text = self._join(segs)
                    if text != last_partial:
                        self.on_partial(text)
                        last_partial = text
        except Exception as e:
            self.on_error(f"음성 인식 오류: {e}")
