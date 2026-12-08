"""설정 저장/불러오기 (%USERPROFILE%\\SubTrans\\settings.json)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields

APP_NAME = "실시간 자막 번역기"
# 실행 환경(venv)·Whisper 모델·설정을 한곳에 둔다. OneDrive 동기화 대상이 아닌 사용자 폴더.
DATA_DIR = os.environ.get("SUBTRANS_HOME") or os.path.join(os.path.expanduser("~"), "SubTrans")
MODEL_DIR = os.path.join(DATA_DIR, "models")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
# Hugging Face 다운로드 도구의 캐시·로그(hf-xet 등)도 DATA_DIR 안에 두어, 폴더 하나만 지우면 깨끗이 삭제되게 한다.
# (huggingface_hub 를 import 하기 전에 정해야 하므로 여기서 설정. 사용자가 HF_HOME 을 지정했다면 그대로 둔다)
os.environ.setdefault("HF_HOME", os.path.join(DATA_DIR, "hf"))

# (코드, 표시 이름). 코드는 Whisper 언어 코드 기준.
LANGUAGES = [
    ("auto", "자동 감지"),
    ("en", "영어"),
    ("ko", "한국어"),
    ("ja", "일본어"),
    ("zh", "중국어"),
    ("es", "스페인어"),
    ("fr", "프랑스어"),
    ("de", "독일어"),
    ("ru", "러시아어"),
    ("pt", "포르투갈어"),
    ("it", "이탈리아어"),
    ("vi", "베트남어"),
    ("th", "태국어"),
    ("id", "인도네시아어"),
    ("ar", "아랍어"),
    ("hi", "힌디어"),
    ("tr", "터키어"),
    ("pl", "폴란드어"),
    ("nl", "네덜란드어"),
    ("uk", "우크라이나어"),
]
LANG_NAMES = dict(LANGUAGES)
# LLM 프롬프트에 쓰는 영어 이름
LANG_EN = {
    "en": "English", "ko": "Korean", "ja": "Japanese", "zh": "Simplified Chinese",
    "es": "Spanish", "fr": "French", "de": "German", "ru": "Russian",
    "pt": "Portuguese", "it": "Italian", "vi": "Vietnamese", "th": "Thai",
    "id": "Indonesian", "ar": "Arabic", "hi": "Hindi", "tr": "Turkish",
    "pl": "Polish", "nl": "Dutch", "uk": "Ukrainian",
}

WHISPER_MODELS = ["tiny", "base", "small", "medium", "large-v3-turbo", "large-v3"]

TRANSLATORS = [
    ("google", "Google 번역 (무료, 키 불필요)"),
    ("deepl", "DeepL API"),
    ("llm", "LLM (OpenAI / DeepSeek / Ollama 등)"),
    ("none", "번역 안 함 (원문만)"),
]

LLM_PRESETS = {
    "OpenAI": ("https://api.openai.com/v1", "gpt-4o-mini"),
    "DeepSeek": ("https://api.deepseek.com/v1", "deepseek-chat"),
    "Ollama (로컬)": ("http://localhost:11434/v1", "qwen2.5:7b"),
}

DISPLAY_MODES = [
    ("both", "원문 + 번역"),
    ("translation", "번역만"),
    ("original", "원문만"),
]


@dataclass
class Config:
    # 오디오
    source: str = "loopback"          # loopback(시스템 소리) | mic(마이크)
    device_name: str = ""             # "" = 기본 장치
    # 음성 인식
    model_size: str = "small"
    stt_device: str = "auto"          # auto | cpu | cuda(NVIDIA) | vulkan(AMD/Intel/NVIDIA, whisper.cpp)
    gpu_index: int = 0                # GPU 가 여러 개일 때 사용할 번호
    source_lang: str = "auto"
    fast_preview: bool = True         # CPU 에서 부분 자막은 작은 모델(base)로 빠르게
    partial_interval: float = 0.4     # 부분 결과 갱신 간격(초, 인식 시간과 별도)
    silence_ms: int = 600             # 이 시간 이상 조용하면 문장 확정
    max_segment: float = 12.0         # 한 문장 최대 길이(초)
    vad_threshold: float = 0.006      # 음성 감지 최소 음량(RMS)
    # 번역
    translator: str = "google"
    target_lang: str = "ko"
    translate_partial: bool = True    # 말하는 도중의 문장도 번역(더 실시간)
    deepl_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    # 자막 스타일
    display_mode: str = "both"
    font_family: str = "Malgun Gothic"
    font_size: int = 26
    original_font_ratio: float = 0.7
    text_color: str = "#FFFFFF"
    original_color: str = "#C8C8C8"
    partial_color: str = "#9AD0FF"
    bg_color: str = "#000000"
    bg_opacity: int = 55              # 0~100
    max_lines: int = 2
    align: str = "center"             # left | center
    # 창 상태
    overlay_geometry: list = field(default_factory=lambda: [])
    locked: bool = False
    autostart: bool = False

    @classmethod
    def load(cls) -> "Config":
        cfg = cls()
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            known = {f.name for f in fields(cls)}
            for k, v in data.items():
                if k in known:
                    setattr(cfg, k, v)
        except FileNotFoundError:
            pass
        except Exception as e:  # 손상된 설정 파일은 무시하고 기본값 사용
            print(f"[config] 설정을 읽지 못했습니다: {e}")
        return cfg

    def save(self) -> None:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = SETTINGS_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)
        os.replace(tmp, SETTINGS_PATH)

    def copy(self) -> "Config":
        c = Config()
        for f in fields(self):
            v = getattr(self, f.name)
            setattr(c, f.name, list(v) if isinstance(v, list) else v)
        return c
