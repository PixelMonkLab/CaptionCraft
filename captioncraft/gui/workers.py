"""Background threads so the UI never freezes."""
from __future__ import annotations

import array
import subprocess
import traceback

from PySide6.QtCore import QThread, Signal

from ..media import _NO_WINDOW, burn_subtitles, ffmpeg_exe
from ..pipeline import GenerateOptions, generate


class GenerateWorker(QThread):
    progress = Signal(float, str)
    done = Signal(object)          # GenerateResult
    failed = Signal(str)

    def __init__(self, video, opts: GenerateOptions, seg, parent=None):
        super().__init__(parent)
        self.video, self.opts, self.seg = video, opts, seg
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            res = generate(self.video, self.opts, self.seg,
                           progress=lambda p, s: self.progress.emit(p, s),
                           cancel=lambda: self._cancel)
            self.done.emit(res)
        except InterruptedError:
            self.failed.emit("Cancelled.")
        except ImportError as e:
            self.failed.emit(f"Missing component: {e}\n\nRun:  pip install -r requirements.txt")
        except Exception as e:
            self.failed.emit(f"{e}\n\n{traceback.format_exc(limit=3)}")


class BurnWorker(QThread):
    progress = Signal(float)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, video, ass_text, out, crf, preset, fonts_dir, duration, parent=None):
        super().__init__(parent)
        self.args = (video, ass_text, out, crf, preset, fonts_dir, duration)
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        v, a, o, crf, pr, fd, d = self.args
        try:
            burn_subtitles(v, a, o, crf, pr, fd, d, progress=self.progress.emit, cancel=lambda: self._cancel)
            self.done.emit(o)
        except InterruptedError:
            self.failed.emit("Cancelled.")
        except Exception as e:
            self.failed.emit(str(e))


class WaveformWorker(QThread):
    """Peak envelope, one value per 10 ms, normalised to 0..1."""
    done = Signal(list)

    def __init__(self, video, parent=None):
        super().__init__(parent)
        self.video = video

    def run(self):
        try:
            rate = 4000
            cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-i", self.video, "-vn",
                   "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"]
            raw = subprocess.run(cmd, capture_output=True, creationflags=_NO_WINDOW).stdout
            samples = array.array("h")
            samples.frombytes(raw[: len(raw) // 2 * 2])
            n = rate // 100
            peaks = []
            for i in range(0, len(samples), n):
                chunk = samples[i:i + n]
                peaks.append(max(max(chunk), -min(chunk)) if chunk else 0)
            top = max(peaks) if peaks else 1
            top = top or 1
            self.done.emit([min(1.0, (v / top) ** 0.7) for v in peaks])
        except Exception:
            self.done.emit([])


class UpdateCheckWorker(QThread):
    result = Signal(bool, str, str)     # available, latest, error

    def run(self):
        from .. import updater
        try:
            avail, latest = updater.check()
            self.result.emit(avail, latest, "")
        except Exception as e:
            self.result.emit(False, "", str(e))


class UpdateApplyWorker(QThread):
    status = Signal(str)
    done = Signal()
    failed = Signal(str)

    def run(self):
        from .. import updater
        try:
            updater.apply_update(self.status.emit)
            self.done.emit()
        except Exception as e:
            self.failed.emit(str(e))
