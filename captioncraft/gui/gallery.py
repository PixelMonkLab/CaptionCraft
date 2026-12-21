"""Template gallery: a grid of cards, each showing a live preview of a style."""
from __future__ import annotations

from typing import Dict, Optional

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QIcon, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QListView, QListWidget, QListWidgetItem

from ..models import Cue, SubtitleStyle, Word
from .render import paint_subtitle

THUMB_W, THUMB_H = 176, 99
_SAMPLE_WORDS = ["Doston,", "aaj", "hum", "subtitles", "banayenge"]


def _sample_cue() -> Cue:
    ws, t = [], 0.0
    for i, w in enumerate(_SAMPLE_WORDS):
        ws.append(Word((" " if i else "") + w, t, t + 0.3))
        t += 0.35
    return Cue(0.0, 10.0, "Doston, aaj hum\nsubtitles banayenge", ws)


def _default_background(w: int, h: int) -> QImage:
    """A soft, photo-like backdrop so outlines, shadows and boxes are visible."""
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor("#3b2f63"))
    g.setColorAt(0.55, QColor("#b8577a"))
    g.setColorAt(1, QColor("#f2a65a"))
    p.fillRect(0, 0, w, h, g)
    r = QRadialGradient(w * 0.75, h * 0.3, h * 0.6)
    r.setColorAt(0, QColor(255, 255, 255, 90))
    r.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillRect(0, 0, w, h, r)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(20, 18, 35, 170))
    path = QPainterPath()
    path.moveTo(0, h)
    for i in range(0, w + 20, 20):
        path.lineTo(i, h * (0.72 + 0.08 * ((i * 37) % 7) / 7))
    path.lineTo(w, h)
    p.drawPath(path)
    p.end()
    return img


def _thumb_style(st: SubtitleStyle) -> SubtitleStyle:
    """Exaggerate sizes so the style is readable at thumbnail size."""
    t = st.copy()
    k = min(2.7, 150.0 / max(1.0, st.font_size))
    t.font_size *= k
    t.outline_width *= k * 0.8
    t.shadow_offset *= k * 0.8
    t.background_padding *= k
    t.margin_v *= 0.5
    t.margin_l *= 0.6
    t.margin_r *= 0.6
    t.animation = "none"
    return t


def render_thumb(st: SubtitleStyle, bg: Optional[QImage], dpr: float = 2.0) -> QPixmap:
    W, H = int(THUMB_W * dpr), int(THUMB_H * dpr)
    img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    if bg is not None and not bg.isNull():
        # cover-crop the video frame into the card
        s = max(W / bg.width(), H / bg.height())
        sw, sh = bg.width() * s, bg.height() * s
        p.drawImage(QRectF((W - sw) / 2, (H - sh) / 2, sw, sh), bg)
        p.fillRect(0, 0, W, H, QColor(0, 0, 0, 40))
    else:
        p.drawImage(0, 0, _default_background(W, H))
    paint_subtitle(p, QRectF(0, 0, W, H), _sample_cue(), _thumb_style(st), 0.75)
    p.end()
    pm = QPixmap.fromImage(img)
    pm.setDevicePixelRatio(dpr)
    return pm


class StyleGallery(QListWidget):
    """Cards with live previews. Emits the chosen template name."""
    picked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListView.IconMode)
        self.setIconSize(QSize(THUMB_W, THUMB_H))
        self.setGridSize(QSize(THUMB_W + 14, THUMB_H + 32))
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setWrapping(True)
        self.setSpacing(4)
        self.setUniformItemSizes(True)
        self.setWordWrap(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMinimumHeight(THUMB_H * 2 + 80)
        self.setMinimumWidth(2 * (THUMB_W + 14) + 24)
        self.setStyleSheet("""
            QListWidget { background: transparent; border: none; }
            QListWidget::item { color: #c9c9d3; border-radius: 10px; padding: 6px; margin: 2px; }
            QListWidget::item:hover { background: #262833; }
            QListWidget::item:selected { background: #2f2a55; color: white; border: 2px solid #7C5CFF; }
        """)
        self._styles: Dict[str, SubtitleStyle] = {}
        self._bg: Optional[QImage] = None
        self.itemClicked.connect(lambda it: self.picked.emit(it.data(Qt.UserRole)))

    def set_styles(self, styles: Dict[str, SubtitleStyle], select: Optional[str] = None):
        self._styles = dict(styles)
        self.clear()
        dpr = max(1.0, self.devicePixelRatioF())
        for name, st in self._styles.items():
            it = QListWidgetItem(QIcon(render_thumb(st, self._bg, dpr)), name)
            it.setData(Qt.UserRole, name)
            it.setToolTip(name)
            it.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            it.setSizeHint(QSize(THUMB_W + 12, THUMB_H + 30))
            self.addItem(it)
        if select:
            self.select_name(select)

    def set_background(self, img: Optional[QImage]):
        self._bg = img.copy() if img is not None else None
        cur = self.currentItem().data(Qt.UserRole) if self.currentItem() else None
        self.set_styles(self._styles, cur)

    def select_name(self, name: str):
        for i in range(self.count()):
            if self.item(i).data(Qt.UserRole) == name:
                self.setCurrentRow(i)
                self.scrollToItem(self.item(i))
                return
        self.clearSelection()
