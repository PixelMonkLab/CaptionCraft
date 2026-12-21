"""Align a user-supplied script to the audio.

How it works
------------
1. The audio is transcribed with word-level timestamps (Whisper).
2. Script words and recognised words are normalised (case, punctuation,
   Unicode form) and matched with a sequence alignment (difflib).
3. Exactly-matched words take the recognised timing. Words that were
   mis-heard ("replace" blocks) share the time span of what was heard,
   proportionally to their length. Words never heard are interpolated between
   the nearest anchored neighbours.

The result keeps YOUR exact script text (spelling, punctuation, names) while
the timing comes from the actual speech.
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from typing import List, Optional, Tuple

from .models import Cue, SegmentSettings, Word
from .segmenter import fix_timing, segment_words, wrap_lines


def _norm(tok: str) -> str:
    tok = unicodedata.normalize("NFKC", tok).lower()
    tok = "".join(ch for ch in tok if not unicodedata.category(ch).startswith(("P", "S", "Z", "C")))
    if not tok:
        return ""
    # spelling-independent key: lets a Hinglish script match Hindi (Devanagari) speech
    from .hinglish import phonetic_key
    return phonetic_key(tok) or tok


_TIMESTAMP_RE = re.compile(r"^\s*(\[[^\]]*\]|\(\d[\d:.,]*\))\s*")


def tokenize_script(script: str) -> List[Tuple[str, int]]:
    """Return (token, line_index) pairs. Blank lines are skipped."""
    out = []
    line_no = 0
    for raw in script.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            continue
        line = _TIMESTAMP_RE.sub("", line)       # strip "[00:12]" style markers
        toks = line.split()
        if not toks:
            continue
        if len(toks) == 1 and len(line) > 12 and not re.search(r"\s", line):
            # CJK-like line without spaces: one token per character
            toks = list(line)
            out.extend((t, line_no) for t in toks)
        else:
            out.extend((t, line_no) for t in toks)
        line_no += 1
    return out


def align_script_words(script: str, heard: List[Word], duration: float) -> List[Tuple[Word, int]]:
    """Return (timed script word, line_index) for every script token."""
    tokens = tokenize_script(script)
    if not tokens:
        return []
    s_norm = [_norm(t) for t, _ in tokens]
    h_words = [w for w in heard if _norm(w.text)]
    h_norm = [_norm(w.text) for w in h_words]

    starts: List[Optional[float]] = [None] * len(tokens)
    ends: List[Optional[float]] = [None] * len(tokens)

    if h_words:
        sm = difflib.SequenceMatcher(None, s_norm, h_norm, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for k in range(i2 - i1):
                    starts[i1 + k] = h_words[j1 + k].start
                    ends[i1 + k] = h_words[j1 + k].end
            elif tag == "replace":
                t0, t1 = h_words[j1].start, h_words[j2 - 1].end
                lens = [max(1, len(s_norm[i])) for i in range(i1, i2)]
                total = sum(lens)
                t = t0
                for idx, i in enumerate(range(i1, i2)):
                    d = (t1 - t0) * lens[idx] / total
                    starts[i], ends[i] = t, t + d
                    t += d
            # "delete": script words not heard -> interpolated below
            # "insert": heard words not in script -> ignored

    _interpolate(tokens, s_norm, starts, ends, duration)

    out = []
    for i, (tok, line) in enumerate(tokens):
        prefix = "" if i == 0 or _is_cjk(tok) else " "
        out.append((Word(prefix + tok, float(starts[i]), float(ends[i])), line))
    return out


def _is_cjk(tok: str) -> bool:
    return len(tok) == 1 and unicodedata.east_asian_width(tok) in ("W", "F")


def _interpolate(tokens, s_norm, starts, ends, duration):
    n = len(tokens)
    if duration <= 0:
        known = [e for e in ends if e is not None]
        duration = max(known) if known else n * 0.4
    i = 0
    while i < n:
        if starts[i] is not None:
            i += 1
            continue
        j = i
        while j < n and starts[j] is None:
            j += 1
        t0 = ends[i - 1] if i > 0 else 0.0
        t1 = starts[j] if j < n else duration
        if t1 < t0:
            t1 = t0
        lens = [max(1, len(s_norm[k])) for k in range(i, j)]
        total = sum(lens)
        t = t0
        for idx, k in enumerate(range(i, j)):
            d = (t1 - t0) * lens[idx] / total
            starts[k], ends[k] = t, t + d
            t += d
        i = j
    # guarantee monotonic, non-overlapping timing
    for k in range(1, n):
        if starts[k] < ends[k - 1] - 1e-6 and starts[k] < starts[k - 1]:
            starts[k] = ends[k - 1]
        if ends[k] < starts[k]:
            ends[k] = starts[k]


def script_to_cues(script: str, heard: List[Word], duration: float,
                   settings: SegmentSettings, lines_as_cues: bool) -> Tuple[List[Cue], List[Word]]:
    """Align script and build cues. Returns (cues, timed_script_words)."""
    timed = align_script_words(script, heard, duration)
    words = [w for w, _ in timed]
    if not timed:
        return [], []
    if not lines_as_cues:
        return segment_words(words, settings), words

    cues: List[Cue] = []
    cur: List[Word] = []
    cur_line = timed[0][1]
    for w, line in timed:
        if line != cur_line and cur:
            cues.append(_cue_from(cur, settings))
            cur = []
        cur_line = line
        cur.append(w)
    if cur:
        cues.append(_cue_from(cur, settings))
    fix_timing(cues, settings)
    return cues, words


def _cue_from(ws: List[Word], s: SegmentSettings) -> Cue:
    ws = [Word(w.text, w.start, w.end) for w in ws]
    ws[0].text = ws[0].text.lstrip()
    return Cue(ws[0].start, ws[-1].end, wrap_lines(ws, s.max_chars_per_line, s.max_lines), ws)


def even_timing_cues(script: str, duration: float, settings: SegmentSettings,
                     lines_as_cues: bool) -> List[Cue]:
    """No audio analysis: spread the script over the video by text length."""
    cues, _ = script_to_cues(script, [], duration, settings, lines_as_cues)
    return cues
