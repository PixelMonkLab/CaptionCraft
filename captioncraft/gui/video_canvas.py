"""Video preview with a live, draggable subtitle overlay, plus a waveform timeline."""
from __future__ import annotations

from typing import Callable, List, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..models import REFERENCE_HEIGHT, Cue, SubtitleStyle, cue_at, ref_scale
from .render import paint_subtitle

SAMPLE = Cue(0, 1e9, "This is how your subtitles\nwill look on the video")


class VideoCanvas(QWidget):
    """Displays frames from a QVideoSink and draws subtitles on top."""
    styleDragged = Signal()          # style margins changed by dragging
    filesDropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 180)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.image: Optional[QImage] = None
        self.video_size = (1920, 1080)
        self.cues: List[Cue] = []
        self.style = SubtitleStyle()
        self.time = 0.0
        self.show_sample = True
        self._sub_rect: Optional[QRectF] = None
        self._drag_start: Optional[QPointF] = None
        self._drag_margin = 0.0
        self._drag_row = 0

    # ---------------------------------------------------------------- data
    def on_frame(self, frame):
        if not frame.isValid():
            return
        img = frame.toImage()
        if not img.isNull():
            self.image = img
            self.update()

    def set_video_size(self, w: int, h: int):
        if w > 0 and h > 0:
            self.video_size = (w, h)
            self.update()

    def clear_video(self):
        self.image = None
        self.update()

    def set_time(self, t: float):
        self.time = t
        self.update()

    # ---------------------------------------------------------------- geometry
    def frame_rect(self) -> QRectF:
        if self.image is not None and not self.image.isNull():
            w, h = self.image.width(), self.image.height()
        else:
            w, h = self.video_size
        avail = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        s = min(avail.width() / w, avail.height() / h)
        fw, fh = w * s, h * s
        return QRectF(avail.center().x() - fw / 2, avail.center().y() - fh / 2, fw, fh)

    # ---------------------------------------------------------------- painting
    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0d0e12"))
        fr = self.frame_rect()
        if self.image is not None:
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            p.drawImage(fr, self.image)
        else:
            from PySide6.QtGui import QLinearGradient
            g = QLinearGradient(fr.topLeft(), fr.bottomRight())
            g.setColorAt(0, QColor("#221d3d"))
            g.setColorAt(1, QColor("#15161c"))
            p.fillRect(fr, g)
            zone = fr.adjusted(fr.width() * 0.18, fr.height() * 0.14, -fr.width() * 0.18, -fr.height() * 0.42)
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setPen(QPen(QColor(124, 92, 255, 200), 2, Qt.DashLine))
            p.setBrush(QColor(124, 92, 255, 22))
            p.drawRoundedRect(zone, 16, 16)
            f = QFont()
            f.setPointSizeF(max(10.0, zone.height() * 0.16))
            p.setFont(f)
            p.setPen(QColor("#d7d2ff"))
            p.drawText(zone.adjusted(0, 0, 0, -zone.height() * 0.45), Qt.AlignHCenter | Qt.AlignBottom, "🎬")
            f.setPointSizeF(max(10.0, zone.height() * 0.085))
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor("#ffffff"))
            p.drawText(zone.adjusted(0, zone.height() * 0.55, 0, 0), Qt.AlignHCenter | Qt.AlignTop,
                       "Drop your video here")
            f.setBold(False)
            f.setPointSizeF(max(8.0, zone.height() * 0.055))
            p.setFont(f)
            p.setPen(QColor("#9a9cab"))
            p.drawText(zone.adjusted(0, zone.height() * 0.72, 0, 0), Qt.AlignHCenter | Qt.AlignTop,
                       "MP4 · MOV · MKV · or click 📂 Open video")
        idx = cue_at(self.cues, self.time)
        cue = self.cues[idx] if idx is not None else (SAMPLE if (self.show_sample and not self.cues) else None)
        self._sub_rect = paint_subtitle(p, fr, cue, self.style, self.time) if cue else None
        if self._sub_rect is not None and (self.underMouse() or self._drag_start is not None):
            p.setPen(QPen(QColor(124, 92, 255, 160), 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(self._sub_rect.adjusted(-6, -4, 6, 4))
        p.end()

    # ---------------------------------------------------------------- drag to reposition
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self._sub_rect and \
                self._sub_rect.adjusted(-10, -10, 10, 10).contains(e.position()):
            self._drag_start = e.position()
            self._drag_row = (self.style.alignment - 1) // 3
            self._drag_margin = self.style.margin_v
            self.setCursor(Qt.ClosedHandCursor)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_start is not None:
            fr = self.frame_rect()
            scale = ref_scale(fr.width(), fr.height())
            max_v = fr.height() / scale
            dy = (e.position().y() - self._drag_start.y()) / scale
            st = self.style
            if self._drag_row == 1:
                # middle row: convert to top/bottom anchoring
                col = (st.alignment - 1) % 3
                center_y = e.position().y()
                if center_y > fr.center().y():
                    st.alignment = col + 1
                    st.margin_v = max(0.0, (fr.bottom() - center_y) / scale - st.font_size / 2)
                else:
                    st.alignment = col + 7
                    st.margin_v = max(0.0, (center_y - fr.top()) / scale - st.font_size / 2)
                self._drag_row = (st.alignment - 1) // 3
                self._drag_margin = st.margin_v
                self._drag_start = e.position()
            elif self._drag_row == 0:
                st.margin_v = max(0.0, min(max_v, self._drag_margin - dy))
            else:
                st.margin_v = max(0.0, min(max_v, self._drag_margin + dy))
            self.update()
            self.styleDragged.emit()
        elif self._sub_rect and self._sub_rect.adjusted(-10, -10, 10, 10).contains(e.position()):
            self.setCursor(Qt.OpenHandCursor)
            self.setToolTip("Drag to move subtitles up/down")
        else:
            self.unsetCursor()
        self.update()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag_start is not None:
            self._drag_start = None
            self.unsetCursor()
            self.update()
        super().mouseReleaseEvent(e)

    def leaveEvent(self, e):
        self.update()

    # ---------------------------------------------------------------- drag & drop files
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if files:
            self.filesDropped.emit(files)


class Timeline(QWidget):
    """Waveform + subtitle blocks. Click to seek, drag block edges to retime,
    Ctrl+wheel to zoom, wheel to scroll."""
    seekRequested = Signal(float)
    cueTimingEdited = Signal(int)       # index of edited cue (after drag finished)
    aboutToEdit = Signal()
    cueClicked = Signal(int)

    EDGE = 6

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(90)
        self.setMouseTracking(True)
        self.duration = 0.0
        self.time = 0.0
        self.cues: List[Cue] = []
        self.peaks: List[float] = []      # one value per 10 ms
        self.px_per_sec = 0.0             # 0 = fit to width
        self.offset = 0.0                 # seconds at left edge
        self.selected = -1
        self._drag = None                 # (idx, 'start'|'end'|'move', t0, orig_start, orig_end)

    def set_data(self, cues, duration):
        self.cues = cues
        self.duration = max(duration, cues[-1].end if cues else 0)
        self.update()

    def set_time(self, t):
        self.time = t
        pps = self._pps()
        if self.px_per_sec and (t < self.offset or t > self.offset + self.width() / pps):
            self.offset = max(0.0, t - 0.1 * self.width() / pps)
        self.update()

    def _pps(self):
        if self.px_per_sec:
            return self.px_per_sec
        return self.width() / self.duration if self.duration > 0 else 50

    def x_of(self, t):
        return (t - (self.offset if self.px_per_sec else 0)) * self._pps()

    def t_of(self, x):
        return x / self._pps() + (self.offset if self.px_per_sec else 0)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#121318"))
        h = self.height()
        pps = self._pps()
        t0, t1 = self.t_of(0), self.t_of(self.width())
        # time ruler
        p.setPen(QColor("#3a3c46"))
        step = next((s for s in (0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600) if s * pps >= 70), 1200)
        f = p.font()
        f.setPointSize(8)
        p.setFont(f)
        t = (int(t0 / step)) * step
        while t <= t1:
            x = self.x_of(t)
            p.setPen(QColor("#2a2c35"))
            p.drawLine(int(x), 14, int(x), h)
            p.setPen(QColor("#7d7f8a"))
            m, s = divmod(t, 60)
            p.drawText(int(x) + 3, 11, f"{int(m)}:{s:04.1f}" if step < 1 else f"{int(m)}:{int(s):02d}")
            t += step
        # waveform
        if self.peaks:
            mid = 16 + (h - 16) / 2
            amp = (h - 22) / 2
            p.setPen(QColor("#3d5a80"))
            for x in range(self.width()):
                a = int(self.t_of(x) * 100)
                b = int(self.t_of(x + 1) * 100)
                if a >= len(self.peaks) or b < 0:
                    continue
                seg = self.peaks[max(0, a):max(a + 1, min(len(self.peaks), b))]
                v = max(seg) if seg else 0
                p.drawLine(x, int(mid - v * amp), x, int(mid + v * amp))
        # cues
        for i, c in enumerate(self.cues):
            if c.end < t0 or c.start > t1:
                continue
            x0, x1 = self.x_of(c.start), self.x_of(c.end)
            r = QRectF(x0, 22, max(2, x1 - x0), h - 30)
            sel = i == self.selected
            p.setPen(QPen(QColor("#b9a8ff" if sel else "#7C5CFF"), 1.5 if sel else 1))
            p.setBrush(QColor(124, 92, 255, 120 if sel else 70))
            p.drawRoundedRect(r, 3, 3)
            if r.width() > 30:
                p.setPen(QColor("#ffffff"))
                p.drawText(r.adjusted(4, 2, -4, -2), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, c.plain)
        # playhead
        x = self.x_of(self.time)
        p.setPen(QPen(QColor("#ff4d6d"), 2))
        p.drawLine(int(x), 0, int(x), h)
        p.end()

    def _hit(self, x):
        for i, c in enumerate(self.cues):
            x0, x1 = self.x_of(c.start), self.x_of(c.end)
            if abs(x - x0) <= self.EDGE:
                return i, "start"
            if abs(x - x1) <= self.EDGE:
                return i, "end"
            if x0 < x < x1:
                return i, "move"
        return -1, None

    def mousePressEvent(self, e):
        x = e.position().x()
        if e.button() != Qt.LeftButton:
            return
        i, kind = self._hit(x)
        if kind in ("start", "end") or (kind == "move" and e.modifiers() & Qt.AltModifier):
            self.aboutToEdit.emit()
            c = self.cues[i]
            self._drag = (i, kind, self.t_of(x), c.start, c.end)
            self.selected = i
            self.cueClicked.emit(i)
        else:
            if kind == "move":
                self.selected = i
                self.cueClicked.emit(i)
            self.seekRequested.emit(max(0.0, self.t_of(x)))
            self._drag = ("seek",)
        self.update()

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if self._drag and self._drag[0] == "seek":
            self.seekRequested.emit(max(0.0, self.t_of(x)))
            return
        if self._drag:
            i, kind, t_start, os_, oe = self._drag
            c = self.cues[i]
            dt = self.t_of(x) - t_start
            prev_end = self.cues[i - 1].end if i > 0 else 0.0
            next_start = self.cues[i + 1].start if i + 1 < len(self.cues) else 1e9
            if kind == "start":
                c.start = min(max(prev_end, os_ + dt), c.end - 0.05)
            elif kind == "end":
                c.end = max(min(next_start, oe + dt), c.start + 0.05)
            else:
                d = min(max(dt, prev_end - os_), next_start - oe)
                c.start, c.end = os_ + d, oe + d
            self.update()
            return
        _, kind = self._hit(x)
        self.setCursor(Qt.SizeHorCursor if kind in ("start", "end") else Qt.ArrowCursor)

    def mouseReleaseEvent(self, e):
        if self._drag and self._drag[0] != "seek":
            self.cueTimingEdited.emit(self._drag[0])
        self._drag = None

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if e.modifiers() & Qt.ControlModifier:
            mouse_t = self.t_of(e.position().x())
            pps = self._pps() * (1.25 if d > 0 else 0.8)
            fit = self.width() / self.duration if self.duration else 50
            if pps <= fit:
                self.px_per_sec = 0
                self.offset = 0
            else:
                self.px_per_sec = min(pps, 2000)
                self.offset = max(0.0, mouse_t - e.position().x() / self.px_per_sec)
        elif self.px_per_sec:
            self.offset = max(0.0, self.offset - d / self.px_per_sec)
        self.update()
