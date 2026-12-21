"""Data model: words, cues, styles, segmentation settings and the project file."""
from __future__ import annotations

import copy
import json
import re
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import List, Optional

# All style sizes (font size, outline, margins...) are expressed in pixels of a
# reference frame whose SHORT side is 1080 px (1920x1080 for horizontal video,
# 1080x1920 for vertical Reels/Shorts). They scale automatically to any video
# size and orientation, so a style looks the same on 720p, 1080p, 4K or 9:16.
REFERENCE_HEIGHT = 1080


def ref_scale(width: float, height: float) -> float:
    """Pixels per style unit for a frame of this size."""
    return min(width, height) / REFERENCE_HEIGHT if width and height else 1.0


def play_res(width: int, height: int):
    """ASS canvas size: short side = 1080, same aspect ratio as the video."""
    if not width or not height:
        return 1920, 1080
    s = REFERENCE_HEIGHT / min(width, height)
    return int(round(width * s)), int(round(height * s))


def orientation(width: int, height: int) -> str:
    if not width or not height:
        return "horizontal"
    r = width / height
    return "vertical" if r < 0.85 else "square" if r <= 1.18 else "horizontal"


@dataclass
class Word:
    text: str          # may carry a leading space (as Whisper produces)
    start: float
    end: float
    prob: float = 1.0

    @property
    def clean(self) -> str:
        return self.text.strip()


@dataclass
class Cue:
    start: float
    end: float
    text: str                                   # lines separated by "\n"
    words: List[Word] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    @property
    def plain(self) -> str:
        return " ".join(self.text.split())

    def cps(self) -> float:
        """Characters per second (reading speed)."""
        d = self.duration
        return len(self.plain.replace(" ", "")) / d if d > 0 else 0.0

    def words_match_text(self) -> bool:
        if not self.words:
            return False
        joined = "".join(w.text for w in self.words)
        return "".join(joined.split()) == "".join(self.text.split())


@dataclass
class SubtitleStyle:
    name: str = "★ CaptionCraft Standard"
    font_family: str = "Arial"
    font_size: float = 52.0
    bold: bool = True
    italic: bool = False
    underline: bool = False
    uppercase: bool = False
    primary_color: str = "#FFFFFF"
    text_opacity: float = 1.0
    outline_color: str = "#000000"
    outline_width: float = 2.5
    shadow_color: str = "#000000"
    shadow_opacity: float = 0.55
    shadow_offset: float = 2.0
    background_enabled: bool = False
    background_color: str = "#000000"
    background_opacity: float = 0.6
    background_padding: float = 10.0
    alignment: int = 2            # numpad layout: 7 8 9 / 4 5 6 / 1 2 3
    margin_v: float = 70.0
    margin_l: float = 40.0
    margin_r: float = 40.0
    letter_spacing: float = 0.0
    karaoke: bool = False         # highlight each word as it is spoken
    highlight_color: str = "#FFD400"
    lowercase: bool = False
    hide_punctuation: bool = False   # "Doston, aaj..." -> "Doston aaj..." (popular for Reels)
    animation: str = "none"          # none | fade | pop | fadepop

    def copy(self) -> "SubtitleStyle":
        return copy.deepcopy(self)

    @classmethod
    def from_dict(cls, d: dict) -> "SubtitleStyle":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})


@dataclass
class SegmentSettings:
    # Defaults = "CaptionCraft Standard": one line, phrase-based, like a hand-made
    # broadcast SRT (benchmark: PKL-013-EP01_CC.srt).
    max_chars_per_line: int = 44
    max_lines: int = 1
    max_duration: float = 3.5
    min_duration: float = 0.6
    min_gap: float = 0.08
    pause_split: float = 0.4      # a silence longer than this starts a new cue
    split_on_punctuation: bool = True
    words_per_cue: int = 0        # 0 = automatic; 1-5 = short "reels" style chunks
    extend_to_fill: float = 0.5   # keep subtitle on screen up to this long after speech

    @classmethod
    def from_dict(cls, d: dict) -> "SegmentSettings":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})


@dataclass
class Project:
    video_path: str = ""
    language: str = ""
    cues: List[Cue] = field(default_factory=list)
    words: List[Word] = field(default_factory=list)    # raw timed words (for re-segmenting)
    style: SubtitleStyle = field(default_factory=SubtitleStyle)
    segment: SegmentSettings = field(default_factory=SegmentSettings)
    script_text: str = ""
    video_width: int = 1920
    video_height: int = 1080
    duration: float = 0.0

    # ---------- persistence ----------
    def to_dict(self) -> dict:
        return asdict(self)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Project":
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        p = cls()
        p.video_path = d.get("video_path", "")
        p.language = d.get("language", "")
        p.script_text = d.get("script_text", "")
        p.video_width = int(d.get("video_width", 1920))
        p.video_height = int(d.get("video_height", 1080))
        p.duration = float(d.get("duration", 0.0))
        p.words = [Word(**w) for w in d.get("words", [])]
        p.cues = [Cue(c["start"], c["end"], c["text"], [Word(**w) for w in c.get("words", [])])
                  for c in d.get("cues", [])]
        p.style = SubtitleStyle.from_dict(d.get("style", {}))
        p.segment = SegmentSettings.from_dict(d.get("segment", {}))
        return p


_PUNCT_RE = re.compile(r"[.,!?;:।॥…\"“”‘’()]|(?<!\w)'|'(?!\w)")   # [Speaker] labels keep their brackets


def display_text(text: str, style: "SubtitleStyle") -> str:
    """Text as it should appear on screen for this style (case, punctuation)."""
    if style is None:
        return text
    if style.hide_punctuation:
        text = "\n".join(" ".join(_PUNCT_RE.sub("", l).split()) for l in text.split("\n"))
    if style.uppercase:
        text = text.upper()
    elif style.lowercase:
        text = text.lower()
    return text


def cue_at(cues: List[Cue], t: float) -> Optional[int]:
    """Index of the cue visible at time t (binary search; cues sorted by start)."""
    lo, hi = 0, len(cues) - 1
    best = None
    while lo <= hi:
        mid = (lo + hi) // 2
        if cues[mid].start <= t:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if best is not None and cues[best].start <= t < cues[best].end:
        return best
    return None
