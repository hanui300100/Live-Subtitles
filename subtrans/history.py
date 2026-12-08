"""자막 기록 보관 + 기록 창 (TXT / SRT 저장)."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import List, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout,
                               QHeaderView, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)


@dataclass
class Entry:
    seg_id: int
    start: float      # 세션 시작 기준 초
    end: float
    wall: float       # time.time()
    original: str
    translation: Optional[str] = None
    lang: str = ""


class History:
    def __init__(self):
        self.entries: List[Entry] = []
        self.t0 = time.time()

    def reset_clock(self):
        if not self.entries:
            self.t0 = time.time()

    def add(self, seg_id: int, text: str, duration: float, lang: str) -> Entry:
        now = time.time()
        end = now - self.t0
        e = Entry(seg_id, max(0.0, end - duration), end, now, text, None, lang)
        i = len(self.entries)
        while i > 0 and self.entries[i - 1].seg_id > seg_id:  # 문장 번호 순서 유지
            i -= 1
        self.entries.insert(i, e)
        return e

    def get(self, seg_id: int) -> Optional[Entry]:
        for e in reversed(self.entries):
            if e.seg_id == seg_id:
                return e
        return None

    def remove(self, seg_id: int) -> None:
        self.entries = [e for e in self.entries if e.seg_id != seg_id]

    def set_translation(self, seg_id: int, text: str) -> Optional[Entry]:
        e = self.get(seg_id)
        if e is not None:
            e.translation = text
        return e

    def clear(self):
        self.entries.clear()
        self.t0 = time.time()

    @staticmethod
    def _srt_time(t: float) -> str:
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3600_000)
        m, ms = divmod(ms, 60_000)
        s, ms = divmod(ms, 1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"

    def to_srt(self, mode: str = "both") -> str:
        out = []
        for i, e in enumerate(self.entries, 1):
            lines = []
            if mode in ("both", "original") or not e.translation:
                lines.append(e.original)
            if mode in ("both", "translation") and e.translation:
                lines.append(e.translation)
            out.append(f"{i}\n{self._srt_time(e.start)} --> {self._srt_time(e.end)}\n" + "\n".join(lines) + "\n")
        return "\n".join(out)

    def to_txt(self) -> str:
        out = []
        for e in self.entries:
            ts = time.strftime("%H:%M:%S", time.localtime(e.wall))
            out.append(f"[{ts}] {e.original}")
            if e.translation:
                out.append(f"           → {e.translation}")
        return "\n".join(out) + "\n"


class HistoryWindow(QWidget):
    def __init__(self, history: History):
        super().__init__(None, Qt.Window)
        self.history = history
        self.setWindowTitle("자막 기록")
        self.resize(760, 480)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["시간", "원문", "번역"])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)  # ResizeToContents 는 시간이 "02:34…"로 잘림
        self.table.setColumnWidth(0, self.table.fontMetrics().horizontalAdvance("00:00:00") + 28)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)

        btns = QHBoxLayout()
        for text, slot in (("복사", self._copy), ("TXT 저장", self._save_txt),
                           ("SRT 저장", self._save_srt), ("기록 지우기", self._clear)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            btns.addWidget(b)
        btns.addStretch(1)

        lay = QVBoxLayout(self)
        lay.addWidget(self.table)
        lay.addLayout(btns)
        self._refresh_timer = QTimer(self, singleShot=True, interval=300)
        self._refresh_timer.timeout.connect(self.refresh)
        self.refresh()

    def refresh(self):
        es = self.history.entries
        self.table.setRowCount(len(es))
        for r, e in enumerate(es):
            self._set_row(r, e)
        self.table.resizeRowsToContents()
        self.table.scrollToBottom()

    def _set_row(self, r: int, e: Entry):
        ts = time.strftime("%H:%M:%S", time.localtime(e.wall))
        for c, v in enumerate((ts, e.original, e.translation or "")):
            self.table.setItem(r, c, QTableWidgetItem(v))

    def on_changed(self):
        """기록이 바뀌면 잠시 모았다가 한 번에 다시 그린다."""
        if self.isVisible() and not self._refresh_timer.isActive():
            self._refresh_timer.start()

    def showEvent(self, ev):
        self.refresh()
        super().showEvent(ev)

    def _copy(self):
        QApplication.clipboard().setText(self.history.to_txt())

    def _save(self, ext: str, content: str):
        name = time.strftime(f"자막_%Y%m%d_%H%M%S.{ext}")
        path, _ = QFileDialog.getSaveFileName(self, "저장", name, f"*.{ext}")
        if path:
            with open(path, "w", encoding="utf-8-sig") as f:
                f.write(content)

    def _save_txt(self):
        self._save("txt", self.history.to_txt())

    def _save_srt(self):
        self._save("srt", self.history.to_srt())

    def _clear(self):
        if QMessageBox.question(self, "기록 지우기", "자막 기록을 모두 지울까요?") == QMessageBox.Yes:
            self.history.clear()
            self.refresh()
