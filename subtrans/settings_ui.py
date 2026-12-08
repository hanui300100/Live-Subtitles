"""설정 창."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog,
                               QDialogButtonBox, QDoubleSpinBox, QFontComboBox,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSlider, QSpinBox, QTabWidget,
                               QVBoxLayout, QWidget)

from .config import (DISPLAY_MODES, LANGUAGES, LLM_PRESETS, TRANSLATORS,
                     WHISPER_MODELS, Config)


def _combo(items, current):
    cb = QComboBox()
    for code, name in items:
        cb.addItem(name, code)
    i = cb.findData(current)
    cb.setCurrentIndex(max(0, i))
    return cb


class ColorButton(QPushButton):
    def __init__(self, color: str):
        super().__init__()
        self.color = color
        self.setFixedWidth(80)
        self.clicked.connect(self._pick)
        self._paint()

    def _paint(self):
        c = QColor(self.color)
        fg = "#000" if c.lightness() > 128 else "#fff"
        self.setText(self.color.upper())
        self.setStyleSheet(f"background:{self.color};color:{fg};")

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.color), self, "색상 선택")
        if c.isValid():
            self.color = c.name()
            self._paint()


class SettingsDialog(QDialog):
    applied = Signal(object)  # Config

    def __init__(self, cfg: Config, devices: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("설정")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.resize(520, 520)
        self.cfg = cfg.copy()
        self.devices = devices

        tabs = QTabWidget()
        tabs.addTab(self._audio_tab(), "오디오")
        tabs.addTab(self._stt_tab(), "음성 인식")
        tabs.addTab(self._tr_tab(), "번역")
        tabs.addTab(self._style_tab(), "자막 모양")

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Apply | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("확인")
        bb.button(QDialogButtonBox.Apply).setText("적용")
        bb.button(QDialogButtonBox.Cancel).setText("취소")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.Apply).clicked.connect(self._apply)

        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(bb)

    # ---------------------------------------------------------------- tabs
    def _audio_tab(self):
        w = QWidget()
        f = QFormLayout(w)
        self.source = _combo([("loopback", "시스템 소리 (스피커/헤드폰으로 나오는 소리)"),
                              ("mic", "마이크")], self.cfg.source)
        self.device = QComboBox()
        self.source.currentIndexChanged.connect(self._fill_devices)
        f.addRow("입력 소스", self.source)
        f.addRow("장치", self.device)
        self._fill_devices()
        tip = QLabel("시스템 소리를 선택하면 유튜브·게임·회의 등 PC에서 재생되는 모든 소리에 자막이 붙습니다.\n"
                     "헤드폰을 바꾸면 '기본 장치'가 자동으로 따라갑니다(재시작 필요).")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:gray")
        f.addRow(tip)
        return w

    def _fill_devices(self):
        src = self.source.currentData()
        names = self.devices.get(src, [])
        default = self.devices.get(f"default_{src}", "")
        self.device.clear()
        self.device.addItem(f"기본 장치 ({default})" if default else "기본 장치", "")
        for n in names:
            self.device.addItem(n, n)
        i = self.device.findData(self.cfg.device_name if src == self.cfg.source else "")
        self.device.setCurrentIndex(max(0, i))

    def _stt_tab(self):
        w = QWidget()
        f = QFormLayout(w)
        self.src_lang = _combo(LANGUAGES, self.cfg.source_lang)
        f.addRow("말하는 언어", self.src_lang)
        self.model = QComboBox()
        desc = {"tiny": "가장 빠름 / 정확도 낮음", "base": "빠름", "small": "권장 (CPU)",
                "medium": "정확 / 느림", "large-v3-turbo": "매우 정확 (GPU 권장)",
                "large-v3": "최고 정확도 (GPU 필요)"}
        for m in WHISPER_MODELS:
            self.model.addItem(f"{m}  —  {desc.get(m, '')}", m)
        self.model.setCurrentIndex(max(0, self.model.findData(self.cfg.model_size)))
        f.addRow("Whisper 모델", self.model)
        self.stt_device = _combo([("auto", "자동 (NVIDIA CUDA를 쓸 수 있으면 GPU, 아니면 CPU)"),
                                  ("cpu", "CPU"),
                                  ("vulkan", "AMD / Intel GPU (Vulkan)"),
                                  ("cuda", "NVIDIA GPU (CUDA)")],
                                 self.cfg.stt_device)
        f.addRow("연산 장치", self.stt_device)
        self.gpu_index = QSpinBox()
        self.gpu_index.setRange(0, 7)
        self.gpu_index.setValue(int(self.cfg.gpu_index))
        self.gpu_index.setToolTip("그래픽카드가 여러 개일 때만 바꾸세요. 0 = 첫 번째 GPU")
        f.addRow("GPU 번호", self.gpu_index)
        try:
            from .whispercpp import detected_gpus
            gpus = detected_gpus()
        except Exception:
            gpus = []
        self.gpu_tip = QLabel(
            ("감지된 그래픽카드: " + ", ".join(gpus) + "\n" if gpus else "") +
            "AMD / Intel GPU (Vulkan)를 고르면 처음 한 번 GPU 런타임(약 37MB)과 GPU용 모델을 내려받습니다.\n"
            "GPU 권장: small (가장 빠름) 또는 large-v3-turbo + 빠른 미리보기 (가장 정확).")
        self.gpu_tip.setWordWrap(True)
        self.gpu_tip.setStyleSheet("color:gray")
        f.addRow(self.gpu_tip)
        self.stt_device.currentIndexChanged.connect(self._update_gpu_enabled)
        self.fast_preview = QCheckBox("빠른 미리보기 (인식 중 자막은 작은 모델로, 확정 자막은 위 모델로)")
        self.fast_preview.setToolTip("작은 모델: CPU 는 base, AMD/Intel GPU 는 small")
        self.fast_preview.setChecked(self.cfg.fast_preview)
        f.addRow(self.fast_preview)

        self.partial = QDoubleSpinBox()
        self.partial.setRange(0.0, 5.0)
        self.partial.setSingleStep(0.1)
        self.partial.setSuffix(" 초")
        self.partial.setValue(self.cfg.partial_interval)
        f.addRow("실시간 갱신 주기", self.partial)
        self.silence = QSpinBox()
        self.silence.setRange(200, 3000)
        self.silence.setSingleStep(100)
        self.silence.setSuffix(" ms")
        self.silence.setValue(self.cfg.silence_ms)
        f.addRow("문장 끝 판단 (무음 길이)", self.silence)
        self.maxseg = QDoubleSpinBox()
        self.maxseg.setRange(4.0, 30.0)
        self.maxseg.setSuffix(" 초")
        self.maxseg.setValue(self.cfg.max_segment)
        f.addRow("문장 최대 길이", self.maxseg)
        self.vad = QDoubleSpinBox()
        self.vad.setDecimals(4)
        self.vad.setRange(0.0005, 0.1)
        self.vad.setSingleStep(0.001)
        self.vad.setValue(self.cfg.vad_threshold)
        f.addRow("음성 감지 음량 기준", self.vad)
        tip = QLabel("모델은 처음 사용할 때 자동으로 다운로드됩니다 (small ≈ 470MB).\n"
                     "자막이 늦으면 더 작은 모델이나 긴 갱신 주기를, 부정확하면 더 큰 모델을 선택하세요.")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:gray")
        f.addRow(tip)
        self._update_gpu_enabled()
        return w

    def _update_gpu_enabled(self):
        dev = self.stt_device.currentData()
        self.gpu_index.setEnabled(dev in ("vulkan", "cuda"))
        # 빠른 미리보기(작은 모델 병행)는 CPU 와 AMD/Intel GPU 에서 쓴다 (NVIDIA CUDA 는 충분히 빠름)
        self.fast_preview.setEnabled(dev in ("auto", "cpu", "vulkan"))

    def _tr_tab(self):
        w = QWidget()
        f = QFormLayout(w)
        self.translator = _combo(TRANSLATORS, self.cfg.translator)
        f.addRow("번역 엔진", self.translator)
        self.tgt_lang = _combo([l for l in LANGUAGES if l[0] != "auto"], self.cfg.target_lang)
        f.addRow("번역할 언어", self.tgt_lang)
        self.tr_partial = QCheckBox("말하는 도중의 문장도 번역 (더 빠르지만 API 호출 증가)")
        self.tr_partial.setChecked(self.cfg.translate_partial)
        f.addRow(self.tr_partial)

        self.deepl_key = QLineEdit(self.cfg.deepl_key)
        self.deepl_key.setEchoMode(QLineEdit.Password)
        self.deepl_key.setPlaceholderText("xxxxxxxx-xxxx-...:fx")
        f.addRow("DeepL API 키", self.deepl_key)

        preset_row = QHBoxLayout()
        self.preset = QComboBox()
        self.preset.addItem("프리셋 선택…", None)
        for name in LLM_PRESETS:
            self.preset.addItem(name, name)
        self.preset.currentIndexChanged.connect(self._apply_preset)
        preset_row.addWidget(self.preset)
        pw = QWidget()
        pw.setLayout(preset_row)
        preset_row.setContentsMargins(0, 0, 0, 0)
        f.addRow("LLM 프리셋", pw)
        self.llm_url = QLineEdit(self.cfg.llm_base_url)
        f.addRow("LLM 주소 (OpenAI 호환)", self.llm_url)
        self.llm_key = QLineEdit(self.cfg.llm_api_key)
        self.llm_key.setEchoMode(QLineEdit.Password)
        self.llm_key.setPlaceholderText("sk-… (Ollama는 비워두기)")
        f.addRow("LLM API 키", self.llm_key)
        self.llm_model = QLineEdit(self.cfg.llm_model)
        f.addRow("LLM 모델", self.llm_model)

        tip = QLabel("• Google: 설정 없이 바로 사용 (비공식 무료 엔드포인트)\n"
                     "• DeepL: deepl.com 에서 무료 API 키 발급 (월 50만 자)\n"
                     "• LLM: 문맥을 고려해 가장 자연스러움. Ollama 를 쓰면 완전 오프라인 번역 가능\n"
                     "API 키는 이 PC의 %USERPROFILE%\\SubTrans\\settings.json 에만 저장됩니다.")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:gray")
        f.addRow(tip)
        self.translator.currentIndexChanged.connect(self._update_tr_enabled)
        self._update_tr_enabled()
        return w

    def _apply_preset(self):
        name = self.preset.currentData()
        if name:
            url, model = LLM_PRESETS[name]
            self.llm_url.setText(url)
            self.llm_model.setText(model)

    def _update_tr_enabled(self):
        t = self.translator.currentData()
        self.deepl_key.setEnabled(t == "deepl")
        for wdg in (self.preset, self.llm_url, self.llm_key, self.llm_model):
            wdg.setEnabled(t == "llm")
        self.tr_partial.setEnabled(t != "none")
        self.tgt_lang.setEnabled(t != "none")

    def _style_tab(self):
        w = QWidget()
        f = QFormLayout(w)
        self.display = _combo(DISPLAY_MODES, self.cfg.display_mode)
        f.addRow("표시 방식", self.display)
        self.font = QFontComboBox()
        self.font.setCurrentFont(QFont(self.cfg.font_family))
        f.addRow("글꼴", self.font)
        self.font_size = QSpinBox()
        self.font_size.setRange(10, 80)
        self.font_size.setValue(self.cfg.font_size)
        f.addRow("글자 크기", self.font_size)
        self.lines = QSpinBox()
        self.lines.setRange(1, 6)
        self.lines.setValue(self.cfg.max_lines)
        f.addRow("표시할 줄 수", self.lines)
        self.align = _combo([("center", "가운데"), ("left", "왼쪽")], self.cfg.align)
        f.addRow("정렬", self.align)
        self.c_text = ColorButton(self.cfg.text_color)
        f.addRow("번역 글자색", self.c_text)
        self.c_orig = ColorButton(self.cfg.original_color)
        f.addRow("원문 글자색", self.c_orig)
        self.c_partial = ColorButton(self.cfg.partial_color)
        f.addRow("인식 중 글자색", self.c_partial)
        self.c_bg = ColorButton(self.cfg.bg_color)
        f.addRow("배경색", self.c_bg)
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(0, 100)
        self.opacity.setValue(self.cfg.bg_opacity)
        self.op_label = QLabel(f"{self.cfg.bg_opacity}%")
        self.opacity.valueChanged.connect(lambda v: self.op_label.setText(f"{v}%"))
        row = QHBoxLayout()
        row.addWidget(self.opacity)
        row.addWidget(self.op_label)
        rw = QWidget()
        row.setContentsMargins(0, 0, 0, 0)
        rw.setLayout(row)
        f.addRow("배경 불투명도", rw)
        self.autostart = QCheckBox("프로그램을 켜면 바로 자막 시작")
        self.autostart.setChecked(self.cfg.autostart)
        f.addRow(self.autostart)
        return w

    # ---------------------------------------------------------------- save
    def _collect(self) -> Config:
        c = self.cfg
        c.source = self.source.currentData()
        c.device_name = self.device.currentData() or ""
        c.source_lang = self.src_lang.currentData()
        c.model_size = self.model.currentData()
        c.stt_device = self.stt_device.currentData()
        c.gpu_index = self.gpu_index.value()
        c.fast_preview = self.fast_preview.isChecked()
        c.partial_interval = round(self.partial.value(), 2)
        c.silence_ms = self.silence.value()
        c.max_segment = round(self.maxseg.value(), 1)
        c.vad_threshold = round(self.vad.value(), 4)
        c.translator = self.translator.currentData()
        c.target_lang = self.tgt_lang.currentData()
        c.translate_partial = self.tr_partial.isChecked()
        c.deepl_key = self.deepl_key.text().strip()
        c.llm_base_url = self.llm_url.text().strip()
        c.llm_api_key = self.llm_key.text().strip()
        c.llm_model = self.llm_model.text().strip()
        c.display_mode = self.display.currentData()
        c.font_family = self.font.currentFont().family()
        c.font_size = self.font_size.value()
        c.max_lines = self.lines.value()
        c.align = self.align.currentData()
        c.text_color = self.c_text.color
        c.original_color = self.c_orig.color
        c.partial_color = self.c_partial.color
        c.bg_color = self.c_bg.color
        c.bg_opacity = self.opacity.value()
        c.autostart = self.autostart.isChecked()
        return c.copy()

    def _apply(self):
        self.applied.emit(self._collect())

    def _ok(self):
        self._apply()
        self.accept()
