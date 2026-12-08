"""항상 위에 떠 있는 반투명 자막 창."""
from __future__ import annotations

import ctypes
import html
from ctypes import wintypes
from dataclasses import dataclass
from typing import List, Optional

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath
from PySide6.QtWidgets import (QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
                               QSizeGrip, QToolButton, QVBoxLayout, QWidget)

from .config import Config

user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE = 0x08000000
WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000

user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]

# 전역 단축키: id -> (수정키, 가상키, 설명)
HOTKEYS = {
    1: (MOD_CONTROL | MOD_ALT, ord("S"), "Ctrl+Alt+S  시작/정지"),
    2: (MOD_CONTROL | MOD_ALT, ord("L"), "Ctrl+Alt+L  자막 잠금/해제"),
    3: (MOD_CONTROL | MOD_ALT, ord("H"), "Ctrl+Alt+H  자막 숨기기/보이기"),
}


@dataclass
class Line:
    seg_id: int
    original: str
    translation: Optional[str] = None  # None = 번역 대기 중


class OverlayWindow(QWidget):
    toggleRunRequested = Signal()
    settingsRequested = Signal()
    historyRequested = Signal()
    lockToggled = Signal(bool)
    hideRequested = Signal()
    hotkeyPressed = Signal(int)
    geometryChanged = Signal()

    def __init__(self, cfg: Config):
        super().__init__(None)
        self.cfg = cfg
        self.lines: List[Line] = []
        self.partial_original = ""
        self.partial_translation = ""
        self.status_text = ""
        self.error_text = ""
        self.running = False
        self._drag_offset: Optional[QPoint] = None
        self._hover = False

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMinimumSize(300, 70)
        self.setMouseTracking(True)

        # --- 자막 영역 (아래쪽에 붙여 배치: 넘치면 오래된 윗줄부터 가려짐)
        self.label = QLabel(self)
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.RichText)
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents)
        shadow = QGraphicsDropShadowEffect(self.label)
        shadow.setBlurRadius(8)
        shadow.setOffset(1, 1)
        shadow.setColor(QColor(0, 0, 0, 230))
        self.label.setGraphicsEffect(shadow)

        # --- 마우스를 올리면 보이는 도구 막대
        self.toolbar = QWidget(self)
        tb = QHBoxLayout(self.toolbar)
        tb.setContentsMargins(4, 4, 4, 4)
        tb.setSpacing(2)
        self.btn_run = self._tool("▶", "시작/정지 (Ctrl+Alt+S)", self.toggleRunRequested.emit)
        self._tool("📜", "자막 기록", self.historyRequested.emit, tb_layout=tb)
        self._tool("⚙", "설정", self.settingsRequested.emit, tb_layout=tb)
        self._tool("🔒", "잠금: 클릭이 자막 창을 통과 (Ctrl+Alt+L 로 해제)",
                   lambda: self.set_locked(True), tb_layout=tb)
        self._tool("—", "숨기기 (Ctrl+Alt+H)", self.hideRequested.emit, tb_layout=tb)
        tb.insertWidget(0, self.btn_run)
        self.toolbar.setStyleSheet(
            "QWidget{background:rgba(30,30,30,200);border-radius:6px;}"
            "QToolButton{color:white;border:none;padding:3px 7px;font-size:14px;background:transparent;}"
            "QToolButton:hover{background:rgba(255,255,255,40);border-radius:4px;}")
        self.toolbar.hide()

        self.grip = QSizeGrip(self)
        self.grip.setStyleSheet("background:transparent;")
        self.grip.resize(16, 16)
        self.grip.hide()

        self._restore_geometry()
        self.apply_style()

    # ------------------------------------------------------------------ setup
    def _tool(self, text, tip, slot, tb_layout=None):
        b = QToolButton(self.toolbar)
        b.setText(text)
        b.setToolTip(tip)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(slot)
        if tb_layout is not None:
            tb_layout.addWidget(b)
        return b

    def _restore_geometry(self) -> None:
        g = self.cfg.overlay_geometry
        screen = QGuiApplication.primaryScreen().availableGeometry()
        if g and len(g) == 4:
            rect = QRect(*g)
            if any(s.availableGeometry().intersects(rect) for s in QGuiApplication.screens()):
                self.setGeometry(rect)
                return
        w = int(screen.width() * 0.6)
        h = 150
        self.setGeometry(screen.x() + (screen.width() - w) // 2,
                         screen.y() + screen.height() - h - 60, w, h)

    def showEvent(self, e):
        super().showEvent(e)
        self._register_hotkeys()
        self.set_locked(self.cfg.locked, emit=False)

    # -------------------------------------------------------------- hotkeys
    def _register_hotkeys(self) -> None:
        if getattr(self, "_hotkeys_done", False):
            return
        hwnd = int(self.winId())
        self.hotkey_failures = []
        for hid, (mods, vk, desc) in HOTKEYS.items():
            if not user32.RegisterHotKey(hwnd, hid, mods | MOD_NOREPEAT, vk):
                self.hotkey_failures.append(desc)
        self._hotkeys_done = True

    def unregister_hotkeys(self) -> None:
        hwnd = int(self.winId())
        for hid in HOTKEYS:
            user32.UnregisterHotKey(hwnd, hid)

    def nativeEvent(self, eventType, message):
        try:
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                self.hotkeyPressed.emit(int(msg.wParam))
                return True, 0
        except Exception:
            pass
        return super().nativeEvent(eventType, message)

    # ------------------------------------------------------------- lock
    def set_locked(self, locked: bool, emit: bool = True) -> None:
        """잠그면 마우스 클릭이 자막 창을 통과한다(게임/영상 조작 방해 X)."""
        self.cfg.locked = locked
        hwnd = int(self.winId())
        style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        style |= WS_EX_LAYERED | WS_EX_NOACTIVATE
        if locked:
            style |= WS_EX_TRANSPARENT
        else:
            style &= ~WS_EX_TRANSPARENT
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style)
        if locked:
            self._set_hover(False)
        self.update()
        if emit:
            self.lockToggled.emit(locked)

    # ------------------------------------------------------------- style
    def apply_style(self) -> None:
        self.label.setAlignment((Qt.AlignHCenter if self.cfg.align == "center" else Qt.AlignLeft)
                                | Qt.AlignBottom)
        self.label.setFont(QFont(self.cfg.font_family, self.cfg.font_size))
        self.render_text()
        self.update()

    def set_running(self, running: bool) -> None:
        self.running = running
        self.btn_run.setText("■" if running else "▶")
        self.render_text()

    # ------------------------------------------------------------- content
    def upsert_final(self, seg_id: int, original: str) -> None:
        """확정 문장 추가 또는 (정확한 인식 결과로) 교체. 번호 순서를 유지한다."""
        for ln in self.lines:
            if ln.seg_id == seg_id:
                ln.original = original  # 번역은 새 번역이 올 때까지 이전 것을 유지
                self.render_text()
                return
        i = len(self.lines)
        while i > 0 and self.lines[i - 1].seg_id > seg_id:
            i -= 1
        self.lines.insert(i, Line(seg_id, original))
        self.lines = self.lines[-20:]
        self.partial_original = ""
        self.partial_translation = ""
        self.render_text()

    def remove_line(self, seg_id: int) -> None:
        self.lines = [ln for ln in self.lines if ln.seg_id != seg_id]
        self.render_text()

    def set_translation(self, seg_id: int, text: str) -> None:
        for ln in reversed(self.lines):
            if ln.seg_id == seg_id:
                ln.translation = text
                break
        self.render_text()

    def set_partial(self, original: str) -> None:
        self.partial_original = original
        if not original:
            self.partial_translation = ""
        self.render_text()

    def set_partial_translation(self, text: str) -> None:
        if self.partial_original:
            self.partial_translation = text
            self.render_text()

    def set_status(self, text: str) -> None:
        self.status_text = text
        self.render_text()

    def set_error(self, text: str) -> None:
        self.error_text = text
        self.render_text()

    def clear(self) -> None:
        self.lines.clear()
        self.partial_original = self.partial_translation = ""
        self.render_text()

    def render_text(self) -> None:
        c = self.cfg
        size = c.font_size
        osize = max(8, int(size * c.original_font_ratio))
        mode = c.display_mode
        show_tr = mode in ("both", "translation") and c.translator != "none"
        show_or = mode in ("both", "original") or c.translator == "none"

        def esc(t):
            return html.escape(t)

        blocks = []
        n = max(1, c.max_lines)
        visible = self.lines[-n:] if not self.partial_original else self.lines[-(n - 1):] if n > 1 else []
        for ln in visible:
            parts = []
            if show_or:
                parts.append(f'<span style="color:{c.original_color};font-size:{osize}pt">{esc(ln.original)}</span>')
            if show_tr:
                tr = ln.translation
                if tr is None:
                    tr_html = f'<span style="color:{c.original_color};font-size:{size}pt">…</span>'
                elif tr:
                    tr_html = f'<span style="color:{c.text_color};font-size:{size}pt">{esc(tr)}</span>'
                else:
                    tr_html = ""
                if tr_html:
                    parts.append(tr_html)
            blocks.append("<br>".join(parts))
        if self.partial_original:
            parts = []
            if show_or or not (show_tr and self.partial_translation):
                parts.append(f'<span style="color:{c.partial_color};font-size:{osize if show_tr else size}pt">'
                             f'{esc(self.partial_original)}</span>')
            if show_tr and self.partial_translation:
                parts.append(f'<span style="color:{c.partial_color};font-size:{size}pt">'
                             f'{esc(self.partial_translation)}</span>')
            blocks.append("<br>".join(parts))

        n_old = len(blocks) - (1 if self.partial_original else 0)  # 지울 수 있는 확정 문장 수
        head, tail = [], []
        if not blocks:
            if self.status_text:
                blocks.append(f'<span style="color:#FFD479;font-size:{osize}pt">{esc(self.status_text)}</span>')
            elif not self.running:
                blocks.append(f'<span style="color:#BBBBBB;font-size:{osize}pt">'
                              f'▶ 버튼(또는 Ctrl+Alt+S)을 눌러 자막을 시작하세요</span>')
            else:
                blocks.append(f'<span style="color:#888888;font-size:{osize}pt">듣는 중…</span>')
        elif self.status_text:
            head.append(f'<span style="color:#FFD479;font-size:{max(8, osize - 2)}pt">{esc(self.status_text)}</span>')
        if self.error_text:
            tail.append(f'<span style="color:#FF7B7B;font-size:{max(8, osize - 2)}pt">{esc(self.error_text)}</span>')

        # 창 높이에 안 들어가면 오래된 문장부터 통째로 뺀다
        avail = self.height() - 20
        while True:
            self.label.setText('<div style="line-height:120%">' + "<br>".join(head + blocks + tail) + "</div>")
            if n_old <= 0 or self._label_height() <= avail:
                break
            blocks.pop(0)
            n_old -= 1
        self._layout_label()

    def _label_height(self) -> int:
        w = max(50, self.width() - 36)
        h = self.label.heightForWidth(w)
        return h if h > 0 else self.label.sizeHint().height()

    def _layout_label(self) -> None:
        mx, my = 18, 10
        h = self._label_height()
        self.label.setGeometry(mx, self.height() - my - h, max(50, self.width() - 2 * mx), h)

    # ------------------------------------------------------------- paint/layout
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        col = QColor(self.cfg.bg_color)
        alpha = int(255 * max(0, min(100, self.cfg.bg_opacity)) / 100)
        if self._hover and not self.cfg.locked:
            alpha = max(alpha, 90)
        col.setAlpha(max(alpha, 1))  # 완전 투명(0)이면 클릭이 잡히지 않으므로 최소 1
        path = QPainterPath()
        path.addRoundedRect(self.rect().adjusted(0, 0, -1, -1), 10, 10)
        p.fillPath(path, col)
        if self._hover and not self.cfg.locked:
            p.setPen(QColor(255, 255, 255, 90))
            p.drawPath(path)

    def resizeEvent(self, e):
        self.render_text()
        self.toolbar.adjustSize()
        self.toolbar.move(self.width() - self.toolbar.width() - 6, 6)
        self.grip.move(self.width() - self.grip.width(), self.height() - self.grip.height())
        super().resizeEvent(e)
        self.geometryChanged.emit()

    def moveEvent(self, e):
        super().moveEvent(e)
        self.geometryChanged.emit()

    # ------------------------------------------------------------- mouse
    def _set_hover(self, on: bool) -> None:
        self._hover = on
        self.toolbar.setVisible(on)
        self.grip.setVisible(on)
        if on:
            self.toolbar.raise_()
            self.grip.raise_()
        self.update()

    def enterEvent(self, e):
        if not self.cfg.locked:
            self._set_hover(True)

    def leaveEvent(self, e):
        if self._drag_offset is None:
            self._set_hover(False)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_offset = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.SizeAllCursor)

    def mouseMoveEvent(self, e):
        if self._drag_offset is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, e):
        self._drag_offset = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, e):
        self.settingsRequested.emit()
