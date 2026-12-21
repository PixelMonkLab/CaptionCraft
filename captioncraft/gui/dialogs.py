"""Small dialogs: word fixes editor."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from .. import wordfixes


class WordFixesDialog(QDialog):
    """Edit the personal spelling list that is applied after every generation."""

    def __init__(self, parent=None, apply_now=None):
        super().__init__(parent)
        self.setWindowTitle("My word fixes")
        self.resize(560, 480)
        self.apply_now = apply_now
        v = QVBoxLayout(self)
        info = QLabel("Words here are fixed automatically every time you generate subtitles.\n"
                      "Example:  accha → achchha,   you tube → YouTube,   ठीक है → theek hai")
        info.setStyleSheet("color:#9a9cab")
        info.setWordWrap(True)
        v.addWidget(info)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["When it says...", "Write it as..."])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        v.addWidget(self.table, 1)
        for a, b in wordfixes.load():
            self._add(a, b)
        if self.table.rowCount() == 0:
            self._add("", "")
        h = QHBoxLayout()
        add = QPushButton("+ Add row")
        add.clicked.connect(lambda: self._add("", ""))
        rem = QPushButton("Remove selected")
        rem.clicked.connect(self._remove)
        h.addWidget(add)
        h.addWidget(rem)
        h.addStretch()
        if apply_now:
            ap = QPushButton("Save && apply to current subtitles")
            ap.setObjectName("primary")
            ap.clicked.connect(self._save_apply)
            h.addWidget(ap)
        v.addLayout(h)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save_close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _add(self, a, b):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(a))
        self.table.setItem(r, 1, QTableWidgetItem(b))
        if not a:
            self.table.editItem(self.table.item(r, 0))

    def _remove(self):
        for r in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(r)

    def pairs(self):
        out = []
        for r in range(self.table.rowCount()):
            a = (self.table.item(r, 0).text() if self.table.item(r, 0) else "").strip()
            b = (self.table.item(r, 1).text() if self.table.item(r, 1) else "").strip()
            if a:
                out.append((a, b))
        return out

    def _save_close(self):
        wordfixes.save(self.pairs())
        self.accept()

    def _save_apply(self):
        wordfixes.save(self.pairs())
        if self.apply_now:
            self.apply_now(self.pairs())
        self.accept()
