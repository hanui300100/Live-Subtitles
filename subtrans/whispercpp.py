"""whisper.cpp + Vulkan 음성 인식 엔진 (AMD / Intel / NVIDIA GPU 공용, Windows).

faster-whisper(CTranslate2)는 GPU 가속을 NVIDIA(CUDA)에서만 지원한다. AMD GPU 에서는
whisper.cpp 의 Vulkan 백엔드를 쓴다. Windows 용으로 미리 빌드된 Vulkan 런타임은
오픈소스 Whisper.net 프로젝트(MIT 라이선스)의 NuGet 패키지에서 받고,
SHA-256 이 아래 고정값과 일치할 때만 불러온다.

faster-whisper 의 WhisperModel 과 같은 모양의 transcribe() / detect_language() 를 제공해
transcriber.py 가 엔진 종류를 신경 쓰지 않고 쓸 수 있게 한다.
구조체 배치는 whisper.cpp v1.8.5(f24588a)의 include/whisper.h 를 그대로 옮겼다.
"""
from __future__ import annotations

import ctypes
import hashlib
import io
import math
import os
import re
import threading
import zipfile
import zlib
from collections import deque
from ctypes import (POINTER, Structure, c_bool, c_char_p, c_float, c_int,
                    c_int64, c_size_t, c_void_p)
from dataclasses import dataclass
from typing import Callable, Iterator, List, Optional, Tuple

import numpy as np

from .config import DATA_DIR, MODEL_DIR

_DEBUG = bool(os.environ.get("SUBTRANS_DEBUG"))
SR = 16000

# ---------------------------------------------------------------- 런타임 (고정 버전 + 해시)
RUNTIME_VERSION = "1.9.1"  # Whisper.net.Runtime.Vulkan 1.9.1 = whisper.cpp v1.8.5 (f24588a)
RUNTIME_URL = ("https://api.nuget.org/v3-flatcontainer/whisper.net.runtime.vulkan/"
               f"{RUNTIME_VERSION}/whisper.net.runtime.vulkan.{RUNTIME_VERSION}.nupkg")
RUNTIME_PKG_SHA256 = "25fbea771d8aaffc4588a1d6aa1345a7bbc74912a8ada895d1695bbacfc1135a"
RUNTIME_FILES = {  # 불러오는 순서대로 (의존하는 DLL 먼저)
    "ggml-base-whisper.dll": "0faff6ab28a1e10dfc7319dc92608259d1f68aacb897b8dbff60323dce46bcb8",
    "ggml-cpu-whisper.dll": "98120d5ebb99beb37a319d9de624ffdb61bfe528a9829f9a6a1a55af3dab06c5",
    "ggml-vulkan-whisper.dll": "e325725c18b88bed00443a2ca4ac3d6fdb7587fb055b52c623df3b04e87fb039",
    "ggml-whisper.dll": "4566056b3a710ffdf89c7627aa3ab7a73fb0f78374e14f13198628dcbf27cc2d",
    "whisper.dll": "56fe7c2e626fc0c981e87638d3e8c8bec39de8877636ac885929212b81ddb9ed",
}
RUNTIME_DIR = os.path.join(DATA_DIR, "runtime", f"whispercpp-vulkan-{RUNTIME_VERSION}")

# ---------------------------------------------------------------- 모델 (whisper.cpp 형식)
HF_REPO = "ggerganov/whisper.cpp"
GGML_DIR = os.path.join(MODEL_DIR, "ggml")
GGML_FILES = {  # 큰 모델은 품질 손실이 거의 없는 8비트/5비트 양자화본으로 용량 절약
    "tiny": ("ggml-tiny.bin", 78),
    "base": ("ggml-base.bin", 148),
    "small": ("ggml-small.bin", 488),
    "medium": ("ggml-medium-q8_0.bin", 823),
    "large-v3-turbo": ("ggml-large-v3-turbo-q8_0.bin", 874),
    "large-v3": ("ggml-large-v3-q5_0.bin", 1081),
}

StatusFn = Optional[Callable[[str], None]]


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


_runtime_verified = False


def runtime_ready() -> bool:
    """런타임 DLL 이 모두 있고 해시가 맞는지 (프로세스당 한 번 검사)."""
    global _runtime_verified
    if _runtime_verified:
        return True
    for name, digest in RUNTIME_FILES.items():
        p = os.path.join(RUNTIME_DIR, name)
        if not os.path.isfile(p) or _sha256_file(p) != digest:
            return False
    _runtime_verified = True
    return True


def ensure_runtime(status: StatusFn = None) -> str:
    if runtime_ready():
        return RUNTIME_DIR
    import requests

    if status:
        status("GPU(Vulkan) 런타임 다운로드 중… (약 37MB, 처음 한 번만)")
    r = requests.get(RUNTIME_URL, timeout=120)
    r.raise_for_status()
    data = r.content
    if hashlib.sha256(data).hexdigest() != RUNTIME_PKG_SHA256:
        raise RuntimeError("내려받은 GPU 런타임의 해시가 맞지 않아 사용하지 않았습니다.")
    os.makedirs(RUNTIME_DIR, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name, digest in RUNTIME_FILES.items():
            blob = z.read(f"build/win-x64/{name}")
            if hashlib.sha256(blob).hexdigest() != digest:
                raise RuntimeError(f"GPU 런타임 파일 해시 불일치: {name}")
            dst = os.path.join(RUNTIME_DIR, name)
            with open(dst + ".tmp", "wb") as f:
                f.write(blob)
            os.replace(dst + ".tmp", dst)
    if not runtime_ready():
        raise RuntimeError("GPU 런타임 설치를 확인하지 못했습니다.")
    return RUNTIME_DIR


def ensure_model(size: str, status: StatusFn = None) -> str:
    if size not in GGML_FILES:
        raise ValueError(f"GPU(Vulkan)에서 지원하지 않는 모델: {size}")
    fname, mb = GGML_FILES[size]
    path = os.path.join(GGML_DIR, fname)
    if os.path.isfile(path) and os.path.getsize(path) > mb * 1_000_000 * 0.9:
        return path
    if status:
        status(f"GPU용 음성 인식 모델({fname}, 약 {mb}MB) 다운로드 중… 처음 한 번만")
    from huggingface_hub import hf_hub_download
    return hf_hub_download(HF_REPO, fname, local_dir=GGML_DIR)


# ---------------------------------------------------------------- C 구조체 (whisper.h v1.8.5)
GREEDY, BEAM_SEARCH = 0, 1


class _Ahead(Structure):
    _fields_ = [("n_text_layer", c_int), ("n_head", c_int)]


class _Aheads(Structure):
    _fields_ = [("n_heads", c_size_t), ("heads", POINTER(_Ahead))]


class ContextParams(Structure):
    _fields_ = [
        ("use_gpu", c_bool),
        ("flash_attn", c_bool),
        ("gpu_device", c_int),
        ("dtw_token_timestamps", c_bool),
        ("dtw_aheads_preset", c_int),
        ("dtw_n_top", c_int),
        ("dtw_aheads", _Aheads),
        ("dtw_mem_size", c_size_t),
    ]


class VadParams(Structure):
    _fields_ = [
        ("threshold", c_float),
        ("min_speech_duration_ms", c_int),
        ("min_silence_duration_ms", c_int),
        ("max_speech_duration_s", c_float),
        ("speech_pad_ms", c_int),
        ("samples_overlap", c_float),
    ]


class _Greedy(Structure):
    _fields_ = [("best_of", c_int)]


class _Beam(Structure):
    _fields_ = [("beam_size", c_int), ("patience", c_float)]


class FullParams(Structure):
    _fields_ = [
        ("strategy", c_int),
        ("n_threads", c_int),
        ("n_max_text_ctx", c_int),
        ("offset_ms", c_int),
        ("duration_ms", c_int),
        ("translate", c_bool),
        ("no_context", c_bool),
        ("no_timestamps", c_bool),
        ("single_segment", c_bool),
        ("print_special", c_bool),
        ("print_progress", c_bool),
        ("print_realtime", c_bool),
        ("print_timestamps", c_bool),
        ("token_timestamps", c_bool),
        ("thold_pt", c_float),
        ("thold_ptsum", c_float),
        ("max_len", c_int),
        ("split_on_word", c_bool),
        ("max_tokens", c_int),
        ("debug_mode", c_bool),
        ("audio_ctx", c_int),
        ("tdrz_enable", c_bool),
        ("suppress_regex", c_char_p),
        ("initial_prompt", c_char_p),
        ("carry_initial_prompt", c_bool),
        ("prompt_tokens", POINTER(c_int)),
        ("prompt_n_tokens", c_int),
        ("language", c_char_p),
        ("detect_language", c_bool),
        ("suppress_blank", c_bool),
        ("suppress_nst", c_bool),
        ("temperature", c_float),
        ("max_initial_ts", c_float),
        ("length_penalty", c_float),
        ("temperature_inc", c_float),
        ("entropy_thold", c_float),
        ("logprob_thold", c_float),
        ("no_speech_thold", c_float),
        ("greedy", _Greedy),
        ("beam_search", _Beam),
        ("new_segment_callback", c_void_p),
        ("new_segment_callback_user_data", c_void_p),
        ("progress_callback", c_void_p),
        ("progress_callback_user_data", c_void_p),
        ("encoder_begin_callback", c_void_p),
        ("encoder_begin_callback_user_data", c_void_p),
        ("abort_callback", c_void_p),
        ("abort_callback_user_data", c_void_p),
        ("logits_filter_callback", c_void_p),
        ("logits_filter_callback_user_data", c_void_p),
        ("grammar_rules", c_void_p),
        ("n_grammar_rules", c_size_t),
        ("i_start_rule", c_size_t),
        ("grammar_penalty", c_float),
        ("vad", c_bool),
        ("vad_model_path", c_char_p),
        ("vad_params", VadParams),
    ]


# ---------------------------------------------------------------- 라이브러리 로딩
_LOGCB = ctypes.CFUNCTYPE(None, c_int, c_char_p, c_void_p)
_log_lines: "deque[str]" = deque(maxlen=400)


def _on_log(level, text, user_data):
    try:
        s = text.decode("utf-8", "replace") if text else ""
    except Exception:
        return
    _log_lines.append(s)
    if _DEBUG:
        print("[whisper.cpp]", s.rstrip(), flush=True)


_log_cb = _LOGCB(_on_log)  # 가비지 컬렉션되지 않도록 모듈 전역으로 붙잡아 둔다
_lib = None
_lib_lock = threading.Lock()
_dll_dir_handle = None
_keep_alive: list = []


def _bind(lib) -> None:
    def sig(name, restype, argtypes):
        fn = getattr(lib, name)
        fn.restype = restype
        fn.argtypes = argtypes

    sig("whisper_version", c_char_p, [])
    sig("whisper_print_system_info", c_char_p, [])
    sig("whisper_log_set", None, [_LOGCB, c_void_p])
    sig("whisper_context_default_params", ContextParams, [])
    sig("whisper_init_from_file_with_params", c_void_p, [c_char_p, ContextParams])
    sig("whisper_free", None, [c_void_p])
    sig("whisper_full_default_params", FullParams, [c_int])
    sig("whisper_full", c_int, [c_void_p, FullParams, POINTER(c_float), c_int])
    sig("whisper_full_n_segments", c_int, [c_void_p])
    sig("whisper_full_lang_id", c_int, [c_void_p])
    sig("whisper_lang_str", c_char_p, [c_int])
    sig("whisper_full_get_segment_t0", c_int64, [c_void_p, c_int])
    sig("whisper_full_get_segment_t1", c_int64, [c_void_p, c_int])
    sig("whisper_full_get_segment_text", c_char_p, [c_void_p, c_int])
    sig("whisper_full_get_segment_no_speech_prob", c_float, [c_void_p, c_int])
    sig("whisper_full_n_tokens", c_int, [c_void_p, c_int])
    sig("whisper_full_get_token_id", c_int, [c_void_p, c_int, c_int])
    sig("whisper_full_get_token_p", c_float, [c_void_p, c_int, c_int])
    sig("whisper_token_eot", c_int, [c_void_p])


def _close(a: float, b: float) -> bool:
    return abs(a - b) < 1e-4


def _check_layout(lib) -> None:
    """기본값을 알려진 값과 비교해 구조체 배치가 DLL 과 정확히 맞는지 확인한다.
    (맞지 않으면 잘못된 메모리를 건드리게 되므로 사용 전에 반드시 멈춘다)"""
    cp = lib.whisper_context_default_params()
    g = lib.whisper_full_default_params(GREEDY)
    b = lib.whisper_full_default_params(BEAM_SEARCH)
    checks = [
        cp.use_gpu, cp.gpu_device == 0, cp.dtw_n_top == -1, cp.dtw_mem_size == 128 * 1024 * 1024,
        g.strategy == GREEDY, g.n_max_text_ctx == 16384, g.no_context, g.print_progress,
        g.print_timestamps, _close(g.thold_pt, 0.01), g.language == b"en", g.suppress_blank,
        _close(g.max_initial_ts, 1.0), _close(g.length_penalty, -1.0),
        _close(g.temperature_inc, 0.2), _close(g.entropy_thold, 2.4),
        _close(g.logprob_thold, -1.0), _close(g.no_speech_thold, 0.6),
        g.greedy.best_of == 5, g.beam_search.beam_size == -1, b.beam_search.beam_size == 5,
        _close(g.grammar_penalty, 100.0), not g.vad, _close(g.vad_params.threshold, 0.5),
        g.vad_params.min_speech_duration_ms == 250, g.vad_params.min_silence_duration_ms == 100,
        g.vad_params.speech_pad_ms == 30, _close(g.vad_params.samples_overlap, 0.1),
    ]
    if not all(checks):
        bad = [i for i, ok in enumerate(checks) if not ok]
        raise RuntimeError(f"whisper.cpp 런타임과 구조체 배치가 맞지 않습니다 (검사 {bad}).")


def load_library(status: StatusFn = None):
    global _lib, _dll_dir_handle
    with _lib_lock:
        if _lib is not None:
            return _lib
        d = ensure_runtime(status)
        _dll_dir_handle = os.add_dll_directory(d)
        for name in RUNTIME_FILES:  # 전체 경로로 먼저 올려서 다른 곳의 같은 이름 DLL 이 끼어들지 않게
            if name != "whisper.dll":
                _keep_alive.append(ctypes.CDLL(os.path.join(d, name)))
        lib = ctypes.CDLL(os.path.join(d, "whisper.dll"))
        _bind(lib)
        lib.whisper_log_set(_log_cb, None)
        _check_layout(lib)
        _lib = lib
        return lib


# ---------------------------------------------------------------- 모델
@dataclass
class Segment:
    start: float
    end: float
    text: str
    no_speech_prob: float
    avg_logprob: float
    compression_ratio: float


@dataclass
class Info:
    language: str
    language_probability: float = 1.0


def _compression_ratio(text: str) -> float:
    b = text.encode("utf-8")
    return len(b) / len(zlib.compress(b)) if b else 0.0


class WhisperCppModel:
    """faster_whisper.WhisperModel 과 비슷하게 쓸 수 있는 whisper.cpp(GPU) 모델."""

    def __init__(self, size: str, gpu_device: int = 0, status: StatusFn = None):
        self.lib = load_library(status)
        path = ensure_model(size, status)
        if status:
            status(f"GPU에 모델({size}) 올리는 중…")
        cp = self.lib.whisper_context_default_params()
        cp.use_gpu = True
        cp.flash_attn = True
        cp.gpu_device = int(gpu_device)
        start = len(_log_lines)
        self.ctx = self.lib.whisper_init_from_file_with_params(path.encode("utf-8"), cp)
        logs = list(_log_lines)[start:]
        if not self.ctx:
            raise RuntimeError("whisper.cpp 모델을 불러오지 못했습니다. " + "".join(logs[-5:]).strip())
        if any("no GPU found" in s for s in logs):
            self.close()
            raise RuntimeError("Vulkan 으로 쓸 수 있는 GPU 를 찾지 못했습니다. 그래픽 드라이버를 최신으로 업데이트해 보세요.")
        self.device_name = self._device_name(logs, gpu_device)
        self.eot = self.lib.whisper_token_eot(self.ctx)
        self.n_threads = min(4, os.cpu_count() or 4)
        self._lock = threading.Lock()

    _gpu_names: dict = {}  # Vulkan 장치 목록은 처음 한 번만 로그에 찍히므로 기억해 둔다

    @classmethod
    def _device_name(cls, logs: List[str], idx: int) -> str:
        for s in logs:
            m = re.search(r"ggml_vulkan:\s*(\d+)\s*=\s*([^|(\n]+)", s)
            if m:
                cls._gpu_names[int(m.group(1))] = m.group(2).strip()
        if idx in cls._gpu_names:
            return cls._gpu_names[idx]
        for s in logs:
            m = re.search(r"using (\S+) backend", s)
            if m:
                return m.group(1)
        return "GPU"

    def close(self) -> None:
        ctx, self.ctx = getattr(self, "ctx", None), None
        if ctx:
            self.lib.whisper_free(ctx)

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    def _params(self, strategy: int) -> FullParams:
        p = self.lib.whisper_full_default_params(strategy)
        p.n_threads = self.n_threads
        p.print_special = p.print_progress = p.print_realtime = p.print_timestamps = False
        p.no_timestamps = False
        p.single_segment = False
        p.suppress_blank = True
        p.suppress_nst = True       # 음악 기호 등 말소리가 아닌 토큰 억제 (faster-whisper 기본과 같음)
        p.temperature = 0.0
        p.temperature_inc = 0.0     # 온도 폴백 없음 (속도 우선, faster-whisper 호출 설정과 같음)
        return p

    def _run(self, audio: np.ndarray, p: FullParams) -> None:
        # 참고: audio_ctx 로 인코더 길이를 줄이면 small 은 빨라지지만 large-v3-turbo 는
        # 한국어가 "A.O." 처럼 망가지는 것을 확인했다. 품질 우선으로 항상 전체(30초 창)를 쓴다.
        p.audio_ctx = 0
        buf = audio.ctypes.data_as(POINTER(c_float))
        rc = self.lib.whisper_full(self.ctx, p, buf, int(len(audio)))
        if rc != 0:
            raise RuntimeError(f"whisper.cpp 인식 실패 (코드 {rc})")

    def detect_language(self, audio: np.ndarray, **_) -> Tuple[str, float, list]:
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        p = self._params(GREEDY)
        lang_b = b"auto"
        p.language = lang_b
        p.detect_language = True
        with self._lock:
            if not self.ctx:
                raise RuntimeError("모델이 닫혔습니다.")
            self._run(audio, p)
            lang = (self.lib.whisper_lang_str(self.lib.whisper_full_lang_id(self.ctx)) or b"").decode()
        return lang, 1.0, []

    def transcribe(self, audio: np.ndarray, language: Optional[str] = None, task: str = "transcribe",
                   beam_size: int = 5, best_of: int = 1, temperature: float = 0.0,
                   vad_filter: bool = True, vad_parameters: Optional[dict] = None,
                   condition_on_previous_text: bool = False, no_speech_threshold: float = 0.6,
                   log_prob_threshold: float = -1.0, **_) -> Tuple[Iterator[Segment], Info]:
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        ts_map = None
        if vad_filter:  # faster-whisper 와 같은 Silero VAD 로 말소리 구간만 남긴다
            from faster_whisper.vad import SpeechTimestampsMap, VadOptions, get_speech_timestamps
            chunks = get_speech_timestamps(audio, VadOptions(**(vad_parameters or {})))
            if not chunks:
                return iter([]), Info(language or "")
            audio = np.ascontiguousarray(np.concatenate([audio[c["start"]:c["end"]] for c in chunks]),
                                         dtype=np.float32)
            ts_map = SpeechTimestampsMap(chunks, SR)
        if len(audio) < int(SR * 0.15):
            return iter([]), Info(language or "")

        strategy = BEAM_SEARCH if beam_size > 1 else GREEDY
        p = self._params(strategy)
        lang_b = (language or "auto").encode()
        p.language = lang_b
        p.translate = task == "translate"
        p.no_context = not condition_on_previous_text
        p.temperature = float(temperature)
        p.logprob_thold = float(log_prob_threshold)
        p.no_speech_thold = float(no_speech_threshold)
        if strategy == BEAM_SEARCH:
            p.beam_search.beam_size = int(beam_size)
        else:
            p.greedy.best_of = max(1, int(best_of))

        lib, segs = self.lib, []
        with self._lock:
            if not self.ctx:
                raise RuntimeError("모델이 닫혔습니다.")
            self._run(audio, p)
            ctx = self.ctx
            lang = language or (lib.whisper_lang_str(lib.whisper_full_lang_id(ctx)) or b"").decode()
            for i in range(lib.whisper_full_n_segments(ctx)):
                t0 = lib.whisper_full_get_segment_t0(ctx, i) / 100.0  # 10ms 단위
                t1 = lib.whisper_full_get_segment_t1(ctx, i) / 100.0
                text = (lib.whisper_full_get_segment_text(ctx, i) or b"").decode("utf-8", "replace")
                logps = []
                for j in range(lib.whisper_full_n_tokens(ctx, i)):
                    if lib.whisper_full_get_token_id(ctx, i, j) >= self.eot:
                        continue  # 특수/타임스탬프 토큰 제외
                    logps.append(math.log(max(lib.whisper_full_get_token_p(ctx, i, j), 1e-10)))
                if ts_map is not None:
                    t0 = ts_map.get_original_time(t0)
                    t1 = ts_map.get_original_time(t1, is_end=True)
                segs.append(Segment(
                    start=t0, end=t1, text=text,
                    no_speech_prob=float(lib.whisper_full_get_segment_no_speech_prob(ctx, i)),
                    avg_logprob=(sum(logps) / len(logps)) if logps else -10.0,
                    compression_ratio=_compression_ratio(text),
                ))
        return iter(segs), Info(lang)


# ---------------------------------------------------------------- 그래픽카드 이름 (설정 화면 안내용)
def detected_gpus() -> List[str]:
    """Windows 레지스트리에서 그래픽카드 이름을 읽는다 (DLL 을 불러오지 않음)."""
    names: List[str] = []
    try:
        import winreg
        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as k:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                if not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(k, sub) as sk:
                        desc = winreg.QueryValueEx(sk, "DriverDesc")[0]
                        if desc and desc not in names and "Basic" not in desc:
                            names.append(desc)
                except OSError:
                    pass
    except Exception:
        pass
    return names
