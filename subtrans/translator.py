"""번역 엔진들과, 순서를 지키며 백그라운드로 번역하는 작업자."""
from __future__ import annotations

import collections
import threading
from typing import Callable, Deque, Optional, Tuple

import requests

from .config import LANG_EN, Config

_session = requests.Session()
_session.headers["User-Agent"] = "Mozilla/5.0"

_GOOGLE_CODES = {"zh": "zh-CN"}
_DEEPL_TARGET = {"en": "EN-US", "pt": "PT-BR", "zh": "ZH-HANS"}


class TranslateError(Exception):
    pass


def translate_google(text: str, src: str, tgt: str) -> str:
    params = {
        "client": "gtx",
        "sl": "auto" if src in ("", "auto") else _GOOGLE_CODES.get(src, src),
        "tl": _GOOGLE_CODES.get(tgt, tgt),
        "dt": "t",
        "q": text,
    }
    r = _session.get("https://translate.googleapis.com/translate_a/single", params=params, timeout=8)
    if r.status_code != 200:
        raise TranslateError(f"Google HTTP {r.status_code}")
    data = r.json()
    return "".join(part[0] for part in (data[0] or []) if part and part[0]).strip()


def translate_deepl(text: str, src: str, tgt: str, key: str) -> str:
    if not key:
        raise TranslateError("DeepL API 키를 설정에서 입력하세요.")
    host = "api-free.deepl.com" if key.strip().endswith(":fx") else "api.deepl.com"
    data = {"text": text, "target_lang": _DEEPL_TARGET.get(tgt, tgt.upper())}
    if src and src != "auto":
        data["source_lang"] = src.upper()
    r = _session.post(f"https://{host}/v2/translate", data=data,
                      headers={"Authorization": f"DeepL-Auth-Key {key.strip()}"}, timeout=10)
    if r.status_code != 200:
        raise TranslateError(f"DeepL HTTP {r.status_code}: {r.text[:120]}")
    return " ".join(t["text"] for t in r.json().get("translations", [])).strip()


def translate_llm(text: str, src: str, tgt: str, cfg: Config,
                  context: Deque[Tuple[str, str]]) -> str:
    base = cfg.llm_base_url.rstrip("/")
    tgt_name = LANG_EN.get(tgt, tgt)
    system = (
        "You are a professional real-time subtitle translator. "
        f"Translate the user's text into natural, concise {tgt_name} suitable for subtitles. "
        "The text comes from speech recognition and may be incomplete or contain errors; "
        "infer the intended meaning. Output ONLY the translation, with no quotes, notes or explanations."
    )
    messages = [{"role": "system", "content": system}]
    for o, t in context:  # 최근 문맥을 주면 대명사·용어가 일관된다
        messages.append({"role": "user", "content": o})
        messages.append({"role": "assistant", "content": t})
    messages.append({"role": "user", "content": text})
    headers = {"Content-Type": "application/json"}
    if cfg.llm_api_key:
        headers["Authorization"] = f"Bearer {cfg.llm_api_key.strip()}"
    body = {"model": cfg.llm_model, "messages": messages, "temperature": 0.2, "stream": False}
    r = _session.post(f"{base}/chat/completions", json=body, headers=headers, timeout=30)
    if r.status_code != 200:
        raise TranslateError(f"LLM HTTP {r.status_code}: {r.text[:160]}")
    out = r.json()["choices"][0]["message"]["content"] or ""
    return out.strip().strip('"').strip()


def translate(text: str, src: str, cfg: Config,
              context: Optional[Deque[Tuple[str, str]]] = None) -> str:
    tgt = cfg.target_lang
    if not text.strip() or cfg.translator == "none":
        return ""
    if src and src != "auto" and src == tgt:
        return text
    if cfg.translator == "google":
        return translate_google(text, src, tgt)
    if cfg.translator == "deepl":
        return translate_deepl(text, src, tgt, cfg.deepl_key)
    if cfg.translator == "llm":
        return translate_llm(text, src, tgt, cfg, context or collections.deque())
    raise TranslateError(f"알 수 없는 번역 엔진: {cfg.translator}")


class TranslatorWorker(threading.Thread):
    """최종 문장은 순서대로 모두 번역, 부분 문장은 가장 최근 것만 번역."""

    def __init__(self, cfg: Config,
                 on_translated: Callable[[int, str], None],
                 on_partial_translated: Callable[[str], None],
                 on_error: Callable[[str], None]):
        super().__init__(daemon=True, name="Translator")
        self.cfg = cfg
        self.on_translated = on_translated
        self.on_partial_translated = on_partial_translated
        self.on_error = on_error
        self._cond = threading.Condition()
        self._finals: Deque[Tuple[int, str, str]] = collections.deque()
        self._partial: Optional[Tuple[str, str]] = None
        self._halt = False
        # 최근 문장 3개 (문장 번호 → (원문, 번역)). 같은 문장이 교체되면 덮어쓴다.
        self._ctx: "collections.OrderedDict[int, Tuple[str, str]]" = collections.OrderedDict()
        self._last_error = ""

    def _context(self, exclude: int = -1) -> Deque[Tuple[str, str]]:
        return collections.deque(v for k, v in self._ctx.items() if k != exclude)

    def _remember(self, seg_id: int, original: str, translated: str) -> None:
        self._ctx[seg_id] = (original, translated)
        self._ctx.move_to_end(seg_id)
        while len(self._ctx) > 3:
            self._ctx.popitem(last=False)

    def submit_final(self, seg_id: int, text: str, src: str) -> None:
        with self._cond:
            for i, (sid, _, _) in enumerate(self._finals):
                if sid == seg_id:  # 아직 번역 전이면 새 문장으로 바꿔치기
                    self._finals[i] = (seg_id, text, src)
                    break
            else:
                self._finals.append((seg_id, text, src))
            self._partial = None
            self._cond.notify()

    def submit_partial(self, text: str, src: str) -> None:
        if not self.cfg.translate_partial or self.cfg.translator == "none":
            return
        with self._cond:
            self._partial = (text, src)
            self._cond.notify()

    def stop(self) -> None:
        with self._cond:
            self._halt = True
            self._cond.notify()

    def _report(self, msg: str) -> None:
        if msg != self._last_error:  # 같은 오류를 반복해서 띄우지 않음
            self._last_error = msg
            self.on_error(msg)

    def run(self) -> None:
        while True:
            with self._cond:
                while not self._halt and not self._finals and self._partial is None:
                    self._cond.wait()
                if self._halt:
                    return
                if self._finals:
                    job, partial = self._finals.popleft(), None
                else:
                    job, partial = None, self._partial
                    self._partial = None
            try:
                if job is not None:
                    seg_id, text, src = job
                    out = translate(text, src, self.cfg, self._context(exclude=seg_id))
                    if out:
                        self._remember(seg_id, text, out)
                    self.on_translated(seg_id, out)
                elif partial is not None:
                    text, src = partial
                    self.on_partial_translated(translate(text, src, self.cfg, self._context()))
                self._last_error = ""
            except Exception as e:
                if job is not None:
                    self.on_translated(job[0], "")
                self._report(f"번역 오류: {e}")
