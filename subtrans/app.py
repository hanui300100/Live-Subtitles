"""프로그램 본체: 오디오 → 음성 인식 → 번역 → 자막 창 연결, 트레이 메뉴."""
from __future__ import annotations

import ctypes
import queue
import sys
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import audio
from .config import APP_NAME, Config
from .history import History, HistoryWindow
from .overlay import HOTKEYS, OverlayWindow
from .settings_ui import SettingsDialog
from .transcriber import Transcriber
from .translator import TranslatorWorker

RESTART_KEYS = ("source", "device_name", "model_size", "stt_device", "gpu_index", "fast_preview")


def make_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#2D7FF9"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 8, 60, 48, 10, 10)
    p.setPen(QColor("white"))
    f = QFont("Malgun Gothic", 22, QFont.Bold)
    p.setFont(f)
    p.drawText(pm.rect().adjusted(0, 2, 0, 0), Qt.AlignCenter, "자")
    p.end()
    return QIcon(pm)


class Bridge(QObject):
    """작업 스레드 → UI 스레드 전달용 시그널 (gen 으로 이전 세션의 늦은 결과를 무시)."""
    status = Signal(int, str)
    partial = Signal(int, str)
    final = Signal(int, int, str, float, str, bool)
    translated = Signal(int, int, str)
    partialTranslated = Signal(int, str)
    error = Signal(int, str)
    fatal = Signal(int, str)


class SubtitleApp(QObject):
    def __init__(self, qapp: QApplication):
        super().__init__()
        self.qapp = qapp
        self.cfg = Config.load()
        self.icon = make_icon()
        qapp.setWindowIcon(self.icon)

        self.bridge = Bridge()
        self.history = History()
        self.history_win: Optional[HistoryWindow] = None
        self.settings_dlg: Optional[SettingsDialog] = None

        self.capture: Optional[audio.AudioCapture] = None
        self.transcriber: Optional[Transcriber] = None
        self.translator: Optional[TranslatorWorker] = None
        self.running = False
        self.gen = 0

        self.overlay = OverlayWindow(self.cfg)
        self.overlay.toggleRunRequested.connect(self.toggle_run)
        self.overlay.settingsRequested.connect(self.open_settings)
        self.overlay.historyRequested.connect(self.open_history)
        self.overlay.hideRequested.connect(self.toggle_visible)
        self.overlay.lockToggled.connect(self._on_lock_toggled)
        self.overlay.hotkeyPressed.connect(self._on_hotkey)
        self.overlay.geometryChanged.connect(lambda: self._save_timer.start())

        self._save_timer = QTimer(self, singleShot=True, interval=600)
        self._save_timer.timeout.connect(self._save_geometry)
        self._error_timer = QTimer(self, singleShot=True, interval=8000)
        self._error_timer.timeout.connect(lambda: self.overlay.set_error(""))

        b = self.bridge
        b.status.connect(self._on_status)
        b.partial.connect(self._on_partial)
        b.final.connect(self._on_final)
        b.translated.connect(self._on_translated)
        b.partialTranslated.connect(self._on_partial_translated)
        b.error.connect(self._on_error)
        b.fatal.connect(self._on_fatal)

        self._build_tray()
        self.overlay.show()
        failures = getattr(self.overlay, "hotkey_failures", [])
        if failures:
            self.tray.showMessage(APP_NAME, "다른 프로그램이 사용 중이라 등록하지 못한 단축키:\n" + "\n".join(failures),
                                  QSystemTrayIcon.Warning, 6000)
        if self.cfg.autostart:
            QTimer.singleShot(300, self.start)

    # ---------------------------------------------------------------- tray
    def _build_tray(self):
        self.tray = QSystemTrayIcon(self.icon, self)
        self.tray.setToolTip(APP_NAME)
        m = QMenu()
        self.act_run = QAction("자막 시작", m)
        self.act_run.triggered.connect(self.toggle_run)
        self.act_show = QAction("자막 창 숨기기", m)
        self.act_show.triggered.connect(self.toggle_visible)
        self.act_lock = QAction("자막 창 잠금 (클릭 통과)", m, checkable=True)
        self.act_lock.setChecked(self.cfg.locked)
        self.act_lock.triggered.connect(lambda on: self.overlay.set_locked(on))
        act_clear = QAction("화면 자막 지우기", m)
        act_clear.triggered.connect(self.overlay.clear)
        act_hist = QAction("자막 기록…", m)
        act_hist.triggered.connect(self.open_history)
        act_set = QAction("설정…", m)
        act_set.triggered.connect(self.open_settings)
        act_reset = QAction("자막 창 위치 초기화", m)
        act_reset.triggered.connect(self._reset_position)
        act_quit = QAction("종료", m)
        act_quit.triggered.connect(self.quit)
        for a in (self.act_run, None, self.act_show, self.act_lock, act_clear, act_reset, None,
                  act_hist, act_set, None):
            m.addAction(a) if a else m.addSeparator()
        keys = m.addMenu("단축키")
        for _, (_, _, desc) in HOTKEYS.items():
            a = keys.addAction(desc)
            a.setEnabled(False)
        m.addSeparator()
        m.addAction(act_quit)
        self.tray_menu = m
        self.tray.setContextMenu(m)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            if not self.overlay.isVisible():
                self.toggle_visible()
            elif reason == QSystemTrayIcon.DoubleClick:
                self.open_settings()

    # ---------------------------------------------------------------- run
    def toggle_run(self):
        self.stop() if self.running else self.start()

    def start(self):
        if self.running:
            return
        self.gen += 1
        g = self.gen
        b = self.bridge
        self.history.reset_clock()
        self.overlay.set_error("")
        q: "queue.Queue" = queue.Queue()
        self.translator = TranslatorWorker(
            self.cfg,
            on_translated=lambda sid, t: b.translated.emit(g, sid, t),
            on_partial_translated=lambda t: b.partialTranslated.emit(g, t),
            on_error=lambda m: b.error.emit(g, m),
        )
        self.translator.start()
        self.transcriber = Transcriber(
            self.cfg, q,
            on_status=lambda s: b.status.emit(g, s),
            on_partial=lambda t: b.partial.emit(g, t),
            on_final=lambda sid, t, d, l, prov: b.final.emit(g, sid, t, d, l, prov),
            on_error=lambda m: b.fatal.emit(g, m),
        )
        self.transcriber.start()
        try:
            self.capture = audio.AudioCapture(self.cfg.source, self.cfg.device_name, q)
            self.capture.start()
        except Exception as e:
            self._on_fatal(g, f"오디오 장치를 열 수 없습니다: {e}")
            return
        self.running = True
        self.overlay.set_running(True)
        self.act_run.setText("자막 정지")
        self.tray.setToolTip(f"{APP_NAME} — 듣는 중: {self.capture.device_label}")

    def stop(self):
        self.gen += 1  # 이후 도착하는 이전 세션 결과는 무시
        if self.capture:
            self.capture.stop()
            self.capture = None
        if self.transcriber:
            self.transcriber.stop()
            self.transcriber = None
        if self.translator:
            self.translator.stop()
            self.translator = None
        self.running = False
        self.overlay.set_partial("")
        self.overlay.set_status("")
        self.overlay.set_running(False)
        self.act_run.setText("자막 시작")
        self.tray.setToolTip(APP_NAME)

    # ---------------------------------------------------------------- signals
    def _on_status(self, g, s):
        if g != self.gen:
            return
        self.overlay.set_status(s)
        if not s and self.transcriber and self.transcriber.device_label and self.capture:
            self.tray.setToolTip(f"{APP_NAME} — 듣는 중: {self.capture.device_label}\n"
                                 f"음성 인식: {self.cfg.model_size} @ {self.transcriber.device_label}")

    def _on_partial(self, g, text):
        if g != self.gen:
            return
        self.overlay.set_partial(text)
        if text and self.translator and self.transcriber:
            self.translator.submit_partial(text, self.transcriber.detected_lang or self.cfg.source_lang)

    def _on_final(self, g, sid, text, duration, lang, provisional):
        """provisional=True: 빠른 미리보기 결과, False: 정확한 최종 결과(빈 문자열이면 삭제)."""
        if g != self.gen:
            return
        e = self.history.get(sid)
        if e is None:
            if not text:
                return
            self.history.add(sid, text, duration, lang)
        elif not text:
            self.history.remove(sid)
            self.overlay.remove_line(sid)
            self._history_changed()
            return
        elif text == e.original:
            return  # 미리보기와 최종 결과가 같음 → 번역도 이미 진행 중
        else:
            e.original = text
        self.overlay.upsert_final(sid, text)
        if self.cfg.translator != "none" and self.translator:
            self.translator.submit_final(sid, text, lang)
        self._history_changed()

    def _on_translated(self, g, sid, text):
        self.history.set_translation(sid, text)
        self.overlay.set_translation(sid, text)
        self._history_changed()

    def _history_changed(self):
        if self.history_win:
            self.history_win.on_changed()

    def _on_partial_translated(self, g, text):
        if g == self.gen:
            self.overlay.set_partial_translation(text)

    def _on_error(self, g, msg):
        if g == self.gen:
            self.overlay.set_error(msg)
            self._error_timer.start()

    def _on_fatal(self, g, msg):
        if g != self.gen:
            return
        self.stop()
        self.overlay.set_error(msg)
        self.tray.showMessage(APP_NAME, msg, QSystemTrayIcon.Critical, 8000)

    def _on_hotkey(self, hid):
        if hid == 1:
            self.toggle_run()
        elif hid == 2:
            self.overlay.set_locked(not self.cfg.locked)
        elif hid == 3:
            self.toggle_visible()

    def _on_lock_toggled(self, locked):
        self.act_lock.setChecked(locked)
        self.cfg.save()
        if locked:
            self.tray.showMessage(APP_NAME, "자막 창이 잠겼습니다. 클릭이 창을 통과합니다.\n"
                                  "해제: Ctrl+Alt+L 또는 트레이 아이콘 메뉴", QSystemTrayIcon.Information, 4000)

    # ---------------------------------------------------------------- windows
    def toggle_visible(self):
        if self.overlay.isVisible():
            self.overlay.hide()
            self.act_show.setText("자막 창 보이기")
        else:
            self.overlay.show()
            self.act_show.setText("자막 창 숨기기")

    def open_settings(self):
        if self.settings_dlg and self.settings_dlg.isVisible():
            self.settings_dlg.raise_()
            self.settings_dlg.activateWindow()
            return
        try:
            devices = audio.list_devices()
        except Exception:
            devices = {}
        self.settings_dlg = SettingsDialog(self.cfg, devices)
        self.settings_dlg.applied.connect(self._apply_settings)
        self.settings_dlg.show()
        self.settings_dlg.raise_()
        self.settings_dlg.activateWindow()

    def _apply_settings(self, new: Config):
        need_restart = any(getattr(new, k) != getattr(self.cfg, k) for k in RESTART_KEYS)
        # 작업 스레드들이 같은 cfg 객체를 보므로 값만 바꿔 넣는다(번역 언어 등 즉시 반영)
        geom, locked = self.cfg.overlay_geometry, self.cfg.locked
        for k, v in vars(new).items():
            setattr(self.cfg, k, v)
        self.cfg.overlay_geometry, self.cfg.locked = geom, locked
        self.cfg.save()
        self.overlay.apply_style()
        if need_restart and self.running:
            self.stop()
            QTimer.singleShot(200, self.start)

    def open_history(self):
        if self.history_win is None:
            self.history_win = HistoryWindow(self.history)
            self.history_win.setWindowIcon(self.icon)
        self.history_win.show()
        self.history_win.raise_()
        self.history_win.activateWindow()

    def _reset_position(self):
        self.cfg.overlay_geometry = []
        self.overlay._restore_geometry()
        self.overlay.show()

    def _save_geometry(self):
        g = self.overlay.geometry()
        self.cfg.overlay_geometry = [g.x(), g.y(), g.width(), g.height()]
        self.cfg.save()

    def quit(self):
        self.stop()
        self._save_geometry()
        self.overlay.unregister_hotkeys()
        self.tray.hide()
        self.qapp.quit()


def _single_instance() -> bool:
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW(None, False, "Local\\SubTrans_SingleInstance")
    return kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def _setup_logging() -> None:
    """pythonw 로 실행하면 콘솔이 없으므로 출력/오류를 로그 파일로 남긴다."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    import os
    import traceback
    from .config import DATA_DIR
    os.makedirs(DATA_DIR, exist_ok=True)
    log = open(os.path.join(DATA_DIR, "log.txt"), "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log

    def hook(tp, val, tb):
        traceback.print_exception(tp, val, tb, file=log)
    sys.excepthook = hook


def main() -> int:
    _setup_logging()
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SubTrans.LiveSubtitle")
    except Exception:
        pass
    qapp = QApplication(sys.argv)
    qapp.setApplicationName(APP_NAME)
    qapp.setQuitOnLastWindowClosed(False)
    if not _single_instance():
        QMessageBox.information(None, APP_NAME, "이미 실행 중입니다. 작업 표시줄 트레이 아이콘을 확인하세요.")
        return 0
    app = SubtitleApp(qapp)  # noqa: F841  (참조 유지)
    return qapp.exec()
