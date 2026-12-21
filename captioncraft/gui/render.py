"""Paint a styled subtitle exactly the way the ASS export / burn-in will look."""
from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen

from ..models import REFERENCE_HEIGHT, Cue, SubtitleStyle


def _qc(hex_color: str, opacity: float = 1.0) -> QColor:
    c = QColor(hex_color)
    c.setAlphaF(max(0.0, min(1.0, opacity)))
    return c


def make_font(style: SubtitleStyle, scale: float) -> QFont:
    f = QFont(style.font_family)
    f.setPixelSize(max(1, int(round(style.font_size * scale))))
    f.setBold(style.bold)
    f.setItalic(style.italic)
    f.setUnderline(style.underline)
    if style.letter_spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, style.letter_spacing * scale)
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def _line_segments(cue: Cue, style: SubtitleStyle, t: float) -> List[List[Tuple[str, bool]]]:
    """Each line -> list of (text, highlighted)."""
    up = (lambda s: s.upper()) if style.uppercase else (lambda s: s)
    lines = cue.text.split("\n")
    if style.karaoke and cue.words_match_text():
        out, wi = [], 0
        for line in lines:
            n = len(line.split())
            segs = []
            for k in range(n):
                if wi >= len(cue.words):
                    break
                w = cue.words[wi]
                segs.append(((" " if k else "") + up(w.clean), w.start <= t))
                wi += 1
            out.append(segs)
        return out
    return [[(up(l), False)] for l in lines]


def paint_subtitle(p: QPainter, frame: QRectF, cue: Cue, style: SubtitleStyle, t: float) -> Optional[QRectF]:
    """Draw cue inside the video frame rect. Returns the bounding rect of the text block."""
    if not cue.text.strip():
        return None
    scale = frame.height() / REFERENCE_HEIGHT
    font = make_font(style, scale)
    fm = QFontMetricsF(font)
    lines = _line_segments(cue, style, t)
    lh = fm.height()
    widths = [sum(fm.horizontalAdvance(s) for s, _ in segs) for segs in lines]
    block_h = lh * len(lines)

    a = style.alignment
    col, row = (a - 1) % 3, (a - 1) // 3
    ml, mr, mv = style.margin_l * scale, style.margin_r * scale, style.margin_v * scale
    if row == 0:
        top = frame.bottom() - mv - block_h
    elif row == 2:
        top = frame.top() + mv
    else:
        top = frame.center().y() - block_h / 2

    normal = QPainterPath()
    hi = QPainterPath()
    line_rects = []
    for i, segs in enumerate(lines):
        w = widths[i]
        if col == 0:
            x = frame.left() + ml
        elif col == 2:
            x = frame.right() - mr - w
        else:
            x = (frame.left() + ml + frame.right() - mr) / 2 - w / 2
        y = top + i * lh
        base = y + fm.ascent()
        cx = x
        for text, h in segs:
            (hi if h else normal).addText(QPointF(cx, base), font, text)
            cx += fm.horizontalAdvance(text)
        line_rects.append(QRectF(x, y, w, lh))

    normal.setFillRule(Qt.WindingFill)
    hi.setFillRule(Qt.WindingFill)
    full = QPainterPath(normal)
    full.addPath(hi)
    full.setFillRule(Qt.WindingFill)
    p.save()
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.TextAntialiasing, True)

    if style.background_enabled:
        pad = style.background_padding * scale
        bg = _qc(style.background_color, style.background_opacity)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        box = QPainterPath()
        for r in line_rects:
            box.addRect(r.adjusted(-pad, -pad * 0.4, pad, pad * 0.4))
        p.drawPath(box.simplified())
    else:
        if style.shadow_offset > 0 and style.shadow_opacity > 0:
            off = style.shadow_offset * scale
            sh = full.translated(off, off)
            sc = _qc(style.shadow_color, style.shadow_opacity)
            if style.outline_width > 0:
                p.strokePath(sh, QPen(sc, style.outline_width * 2 * scale, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.fillPath(sh, sc)
        if style.outline_width > 0:
            pen = QPen(_qc(style.outline_color, 1.0), style.outline_width * 2 * scale,
                       Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.strokePath(full, pen)

    p.fillPath(normal, _qc(style.primary_color, style.text_opacity))
    if not hi.isEmpty():
        p.fillPath(hi, _qc(style.highlight_color, style.text_opacity))
    p.restore()

    r = line_rects[0]
    for lr in line_rects[1:]:
        r = r.united(lr)
    return r
