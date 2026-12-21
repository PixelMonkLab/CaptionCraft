"""Editable subtitle list."""
from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QPlainTextEdit, QStyledItemDelegate,
                               QTableWidget, QTableWidgetItem)

from ..formats import parse_time, ts_srt
from ..models import Cue

COL_N, COL_START, COL_END, COL_DUR, COL_CPS, COL_TEXT = range(6)


class _TextDelegate(QStyledItemDelegate):
    """Multi-line editor: Enter = new line, click elsewhere/Tab = save."""

    def createEditor(self, parent, option, index):
        if index.column() != COL_TEXT:
            return super().createEditor(parent, option, index)
        e = QPlainTextEdit(parent)
        e.setTabChangesFocus(True)
        return e

    def setEditorData(self, editor, index):
        if isinstance(editor, QPlainTextEdit):
            editor.setPlainText(index.data(Qt.EditRole) or "")
        else:
            super().setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        if isinstance(editor, QPlainTextEdit):
            model.setData(index, editor.toPlainText(), Qt.EditRole)
        else:
            super().setModelData(editor, model, index)

    def updateEditorGeometry(self, editor, option, index):
        r = option.rect
        if isinstance(editor, QPlainTextEdit):
            r.setHeight(max(r.height(), 70))
        editor.setGeometry(r)


class CueTable(QTableWidget):
    cueActivated = Signal(int)       # double-click -> seek
    cueEdited = Signal(int)
    aboutToEdit = Signal()

    def __init__(self, parent=None):
        super().__init__(0, 6, parent)
        self.cues: List[Cue] = []
        self._filling = False
        self.setHorizontalHeaderLabels(["#", "Start", "End", "Dur", "CPS", "Text"])
        h = self.horizontalHeader()
        for c in (COL_N, COL_START, COL_END, COL_DUR, COL_CPS):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(COL_TEXT, QHeaderView.Stretch)
        self.verticalHeader().setVisible(False)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setAlternatingRowColors(True)
        self.setWordWrap(True)
        self.setItemDelegate(_TextDelegate(self))
        self.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed |
                             QAbstractItemView.AnyKeyPressed)
        self.itemChanged.connect(self._on_item_changed)
        self.cellDoubleClicked.connect(lambda r, c: self.cueActivated.emit(r) if c in (COL_N, COL_DUR, COL_CPS) else None)
        self.setToolTip("Double-click Start/End/Text to edit. Double-click # to jump the video there.")
        self._current = -1

    def set_cues(self, cues: List[Cue]):
        self.cues = cues
        self._filling = True
        self.setRowCount(len(cues))
        for i, c in enumerate(cues):
            self._fill_row(i, c)
        self._filling = False
        self.resizeRowsToContents()

    def _fill_row(self, i, c: Cue):
        def item(text, editable=False, align=Qt.AlignCenter):
            it = QTableWidgetItem(text)
            flags = Qt.ItemIsSelectable | Qt.ItemIsEnabled
            if editable:
                flags |= Qt.ItemIsEditable
            it.setFlags(flags)
            it.setTextAlignment(align | Qt.AlignVCenter)
            return it
        was = self._filling
        self._filling = True
        self.setItem(i, COL_N, item(str(i + 1)))
        self.setItem(i, COL_START, item(ts_srt(c.start), True))
        self.setItem(i, COL_END, item(ts_srt(c.end), True))
        self.setItem(i, COL_DUR, item(f"{c.duration:.2f}"))
        cps = c.cps()
        ci = item(f"{cps:.0f}")
        if cps > 21:
            ci.setForeground(QColor("#ff6b6b"))
            ci.setToolTip("Reading speed is high (>21 chars/sec). Consider a longer duration or less text.")
        self.setItem(i, COL_CPS, ci)
        self.setItem(i, COL_TEXT, item(c.text, True, Qt.AlignLeft))
        if c.end <= c.start or (i > 0 and c.start < self.cues[i - 1].end - 0.001):
            for col in (COL_START, COL_END):
                self.item(i, col).setBackground(QColor(120, 30, 40))
        self._filling = was

    def refresh_row(self, i):
        if 0 <= i < len(self.cues):
            self._fill_row(i, self.cues[i])

    def _on_item_changed(self, it: QTableWidgetItem):
        if self._filling:
            return
        r, col = it.row(), it.column()
        if r >= len(self.cues):
            return
        c = self.cues[r]
        self.aboutToEdit.emit()
        try:
            if col == COL_START:
                c.start = parse_time(it.text())
            elif col == COL_END:
                c.end = parse_time(it.text())
            elif col == COL_TEXT:
                c.text = it.text().strip()
                if not c.words_match_text():
                    c.words = []
        except ValueError:
            pass
        self._fill_row(r, c)
        self.resizeRowToContents(r)
        self.cueEdited.emit(r)

    def highlight(self, idx):
        if idx == self._current:
            return
        self._current = idx
        if idx is not None and idx >= 0 and self.state() != QAbstractItemView.EditingState:
            self.selectRow(idx)
            self.scrollToItem(self.item(idx, COL_TEXT), QAbstractItemView.EnsureVisible)

    def selected_rows(self):
        return sorted({i.row() for i in self.selectedIndexes()})
