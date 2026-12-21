"""FFmpeg helpers: probe, audio extraction and burning subtitles into video.

FFmpeg is taken from the system PATH if installed, otherwise the copy bundled
with the `imageio-ffmpeg` Python package is used, so nothing extra is needed.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .paths import temp_dir

_NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0


def ffmpeg_exe() -> str:
    env = os.environ.get("CAPTIONCRAFT_FFMPEG")
    if env and Path(env).exists():
        return env
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:  # pragma: no cover
        raise RuntimeError("FFmpeg not found. Install ffmpeg or `pip install imageio-ffmpeg`.") from e


@dataclass
class MediaInfo:
    duration: float = 0.0
    width: int = 1920
    height: int = 1080
    fps: float = 25.0
    has_audio: bool = True
    has_video: bool = True


def probe(path: str) -> MediaInfo:
    """Read duration / size from `ffmpeg -i` output (no ffprobe needed)."""
    proc = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", path], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
    err = proc.stderr
    info = MediaInfo(has_audio=" Audio:" in err, has_video=" Video:" in err)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    if m:
        info.duration = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
    if m:
        info.width, info.height = int(m.group(1)), int(m.group(2))
        rot = re.search(r"rotate\s*:\s*(-?\d+)|rotation of (-?\d+)", err)
        if rot:
            deg = abs(int(rot.group(1) or rot.group(2))) % 180
            if deg == 90:
                info.width, info.height = info.height, info.width
    m = re.search(r"(\d+(?:\.\d+)?) fps", err)
    if m:
        info.fps = float(m.group(1))
    return info


def extract_audio(video: str, out_wav: Optional[str] = None, cancel: Callable[[], bool] = lambda: False) -> str:
    """Extract 16 kHz mono WAV (what speech models expect)."""
    if out_wav is None:
        fd, out_wav = tempfile.mkstemp(suffix=".wav", dir=temp_dir())
        os.close(fd)
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-i", video,
           "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", out_wav]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            creationflags=_NO_WINDOW)
    while proc.poll() is None:
        if cancel():
            proc.kill()
            raise InterruptedError("Cancelled")
        try:
            proc.wait(timeout=0.2)
        except subprocess.TimeoutExpired:
            pass
    if proc.returncode != 0:
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
        raise RuntimeError(f"Audio extraction failed:\n{err[-800:]}")
    return out_wav


def burn_subtitles(video: str, ass_text: str, out_path: str, crf: int = 18, preset: str = "medium",
                   fonts_dir: Optional[str] = None, duration: float = 0.0,
                   progress: Callable[[float], None] = lambda p: None,
                   cancel: Callable[[], bool] = lambda: False) -> str:
    """Hard-code (burn) subtitles into a new video using libass via ffmpeg."""
    work = Path(tempfile.mkdtemp(prefix="burn_", dir=temp_dir()))
    sub = work / "subs.ass"
    sub.write_text(ass_text, encoding="utf-8")
    vf = "subtitles=subs.ass"           # relative path avoids Windows drive-letter escaping issues
    if fonts_dir:
        fd = Path(fonts_dir)
        link = work / "fonts"
        try:
            shutil.copytree(fd, link)
            vf += ":fontsdir=fonts"
        except Exception:
            pass
    cmd = [ffmpeg_exe(), "-hide_banner", "-y", "-i", os.path.abspath(video), "-vf", vf,
           "-c:v", "libx264", "-crf", str(crf), "-preset", preset, "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", os.path.abspath(out_path)]
    if duration <= 0:
        duration = probe(video).duration
    proc = subprocess.Popen(cmd, cwd=str(work), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            creationflags=_NO_WINDOW, text=True, encoding="utf-8", errors="replace",
                            bufsize=1)
    tail = []
    buf = ""
    while True:
        if cancel():
            proc.kill()
            raise InterruptedError("Cancelled")
        ch = proc.stderr.read(1)
        if not ch:
            break
        if ch in "\r\n":
            line = buf
            buf = ""
            if line:
                tail.append(line)
                tail[:] = tail[-30:]
                m = re.search(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", line)
                if m and duration > 0:
                    t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                    progress(min(1.0, t / duration))
        else:
            buf += ch
    proc.wait()
    shutil.rmtree(work, ignore_errors=True)
    if proc.returncode != 0:
        raise RuntimeError("FFmpeg failed:\n" + "\n".join(tail[-12:]))
    progress(1.0)
    return out_path
