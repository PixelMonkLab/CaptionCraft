"""Paint a styled subtitle exactly the way the ASS export / burn-in will look."""
from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen

from ..models import Cue, SubtitleStyle, display_text, ref_scale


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
    up = lambda s: display_text(s, style)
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
                txt = up(w.clean)
                if txt:
                    segs.append(((" " if segs else "") + txt, w.start <= t))
                wi += 1
            out.append(segs)
        return out
    out = []
    for l in lines:
        toks = up(l).split(" ")
        out.append([((" " if k else "") + t, False) for k, t in enumerate(toks) if t or k == 0])
    return out


def _wrap(lines, fm: QFontMetricsF, avail: float):
    """Word-wrap each line so nothing is wider than `avail` (same as libass smart wrap)."""
    out = []
    for segs in lines:
        cur, w = [], 0.0
        for text, h in segs:
            tw = fm.horizontalAdvance(text)
            if cur and w + tw > avail:
                out.append(cur)
                text = text.lstrip()
                tw = fm.horizontalAdvance(text)
                cur, w = [], 0.0
            cur.append((text, h))
            w += tw
        out.append(cur)
    return out


def paint_subtitle(p: QPainter, frame: QRectF, cue: Cue, style: SubtitleStyle, t: float) -> Optional[QRectF]:
    """Draw cue inside the video frame rect. Returns the bounding rect of the text block."""
    if not cue.text.strip():
        return None
    scale = ref_scale(frame.width(), frame.height())
    avail = frame.width() - (style.margin_l + style.margin_r) * scale
    font = make_font(style, scale)
    fm = QFontMetricsF(font)
    segs = _line_segments(cue, style, t)
    # a single word wider than the frame: shrink the font so it still fits
    widest = max((fm.horizontalAdvance(s.strip()) for line in segs for s, _ in line), default=0)
    if avail > 0 and widest + 2 * style.outline_width * scale > avail:
        f = avail / (widest + 2 * style.outline_width * scale)
        font.setPixelSize(max(1, int(font.pixelSize() * f)))
        fm = QFontMetricsF(font)
    lines = _wrap(segs, fm, max(1.0, avail))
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
    # keep the whole block inside the frame vertically
    top = max(frame.top(), min(top, frame.bottom() - block_h))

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
    # entrance / exit animation (same timing as the ASS export)
    anim = style.animation or "none"
    opacity, zoom = 1.0, 1.0
    if anim in ("fade", "fadepop") and cue.end - cue.start > 0.3:
        opacity = max(0.0, min(1.0, (t - cue.start) / 0.15, (cue.end - t) / 0.10))
    if anim in ("pop", "fadepop"):
        dt = t - cue.start
        if 0 <= dt < 0.11:
            zoom = 0.72 + (1.06 - 0.72) * dt / 0.11
        elif 0.11 <= dt < 0.19:
            zoom = 1.06 - 0.06 * (dt - 0.11) / 0.08
    full = QPainterPath(normal)
    full.addPath(hi)
    full.setFillRule(Qt.WindingFill)
    p.save()
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.TextAntialiasing, True)
    if opacity < 1.0:
        p.setOpacity(opacity)
    if zoom != 1.0:
        r0 = line_rects[0]
        for lr in line_rects[1:]:
            r0 = r0.united(lr)
        a_x = r0.left() if col == 0 else r0.right() if col == 2 else r0.center().x()
        a_y = r0.bottom() if row == 0 else r0.top() if row == 2 else r0.center().y()
        p.translate(a_x, a_y)
        p.scale(zoom, zoom)
        p.translate(-a_x, -a_y)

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
