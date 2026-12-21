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


def _sim(a: str, b: str, _cache={}) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    la, lb = len(a), len(b)
    if min(la, lb) / max(la, lb) < 0.4:
        return 0.0
    key = (a, b)
    v = _cache.get(key)
    if v is None:
        v = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
        if len(_cache) > 200000:
            _cache.clear()
        _cache[key] = v
    return v


GAP = -0.45


def _nw(a: List[str], b: List[str], i0: int, j0: int):
    """Needleman-Wunsch on a small region. Returns [(i, j)] diagonal pairs (absolute idx)."""
    n, m = len(a), len(b)
    if n == 0 or m == 0:
        return []
    if n * m > 250000:                          # huge unanchored region: split it in two
        hn, hm = n // 2, m // 2
        return _nw(a[:hn], b[:hm], i0, j0) + _nw(a[hn:], b[hm:], i0 + hn, j0 + hm)
    F = [[0.0] * (m + 1) for _ in range(n + 1)]
    T = [[0] * (m + 1) for _ in range(n + 1)]   # 0 diag, 1 up (skip script), 2 left (skip heard)
    for i in range(1, n + 1):
        F[i][0] = F[i - 1][0] + GAP
        T[i][0] = 1
    for j in range(1, m + 1):
        F[0][j] = F[0][j - 1] + GAP
        T[0][j] = 2
    for i in range(1, n + 1):
        ai = a[i - 1]
        Fi, Fp, Ti = F[i], F[i - 1], T[i]
        for j in range(1, m + 1):
            d = Fp[j - 1] + 2.0 * _sim(ai, b[j - 1]) - 1.0
            u = Fp[j] + GAP
            l = Fi[j - 1] + GAP
            if d >= u and d >= l:
                Fi[j], Ti[j] = d, 0
            elif u >= l:
                Fi[j], Ti[j] = u, 1
            else:
                Fi[j], Ti[j] = l, 2
    pairs = []
    i, j = n, m
    while i > 0 and j > 0:
        t = T[i][j]
        if t == 0:
            if _sim(a[i - 1], b[j - 1]) >= 0.34:
                pairs.append((i0 + i - 1, j0 + j - 1))
            i, j = i - 1, j - 1
        elif t == 1:
            i -= 1
        else:
            j -= 1
    return pairs[::-1]


def _match(s_norm: List[str], h_norm: List[str]):
    """Script<->heard word pairs: exact runs of 3+ words are trusted anchors,
    the regions between them are aligned with fuzzy (sound-alike) matching."""
    sm = difflib.SequenceMatcher(None, s_norm, h_norm, autojunk=False)
    blocks = [b for b in sm.get_matching_blocks() if b.size >= 3 or (b.size >= 2 and
              sum(len(s_norm[b.a + k]) for k in range(b.size)) >= 8)]
    pairs = []
    pi = pj = 0
    for blk in blocks + [difflib.Match(len(s_norm), len(h_norm), 0)]:
        if blk.a < pi or blk.b < pj:
            continue
        pairs += _nw(s_norm[pi:blk.a], h_norm[pj:blk.b], pi, pj)
        for k in range(blk.size):
            pairs.append((blk.a + k, blk.b + k))
        pi, pj = blk.a + blk.size, blk.b + blk.size
    return pairs


def align_script_words(script: str, heard: List[Word], duration: float,
                       activity=None, hop: float = 0.02) -> List[Tuple[Word, int]]:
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
        last_end = -1.0
        for i, j in _match(s_norm, h_norm):
            w = h_words[j]
            if w.start < last_end - 0.05:        # keep timing monotonic
                continue
            starts[i], ends[i] = w.start, w.end
            last_end = w.end
        _drop_impossible(tokens, s_norm, starts, ends)

    _interpolate(tokens, s_norm, starts, ends, duration, activity, hop)

    out = []
    for i, (tok, line) in enumerate(tokens):
        prefix = "" if i == 0 or _is_cjk(tok) else " "
        out.append((Word(prefix + tok, float(starts[i]), float(ends[i])), line))
    return out


def _drop_impossible(tokens, s_norm, starts, ends, max_cps: float = 28.0):
    """Remove anchors that would force an impossible reading speed (a wrong match),
    preferring to keep anchors that are part of a run of consecutive matches."""
    def run_len(i):
        k, n = i, 1
        while k - 1 >= 0 and starts[k - 1] is not None:
            k -= 1
            n += 1
        k = i
        while k + 1 < len(starts) and starts[k + 1] is not None:
            k += 1
            n += 1
        return n

    for _ in range(len(tokens)):
        idx = [i for i in range(len(tokens)) if starts[i] is not None]
        bad = None
        for k in range(1, len(idx)):
            a, b = idx[k - 1], idx[k]
            if b == a + 1:
                continue
            chars = sum(max(1, len(s_norm[q])) + 1 for q in range(a + 1, b))
            room = starts[b] - ends[a]
            if chars / max(room, 0.05) > max_cps:
                bad = a if run_len(a) < run_len(b) else b
                break
        if bad is None:
            return
        starts[bad] = ends[bad] = None


def _is_cjk(tok: str) -> bool:
    return len(tok) == 1 and unicodedata.east_asian_width(tok) in ("W", "F")


def _spread(t0: float, t1: float, weights: List[float], activity, hop: float):
    """Place words between t0 and t1 proportionally to their length, using only the
    parts of that stretch that contain sound (so nothing is crammed or put on silence)."""
    total = sum(weights) or 1.0
    span = max(0.0, t1 - t0)
    out = []
    frames = None
    if activity is not None and span > 0.3:
        a, b = int(t0 / hop), min(len(activity), int(t1 / hop))
        if b - a >= 3:
            seg = activity[a:b]
            on = [a + k for k, v in enumerate(seg) if v]
            if len(on) >= max(3, len(weights)):
                frames = on
    if frames is None:
        t = t0
        for w in weights:
            d = span * w / total
            out.append((t, t + d))
            t += d
        return out
    nf = len(frames)
    acc = 0.0
    for w in weights:
        f0 = int(nf * acc / total)
        acc += w
        f1 = max(f0 + 1, int(nf * acc / total))
        f1 = min(f1, nf)
        s = frames[min(f0, nf - 1)] * hop
        e = (frames[f1 - 1] + 1) * hop
        out.append((max(t0, s), min(t1, max(e, s + 0.05))))
    return out


def _interpolate(tokens, s_norm, starts, ends, duration, activity=None, hop=0.02):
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
        weights = [max(1, len(s_norm[k])) + 1 for k in range(i, j)]
        for k, (a, b) in zip(range(i, j), _spread(t0, t1, weights, activity, hop)):
            starts[k], ends[k] = a, b
        i = j
    for k in range(1, n):
        if starts[k] < ends[k - 1] - 1e-6 and starts[k] < starts[k - 1]:
            starts[k] = ends[k - 1]
        if ends[k] < starts[k]:
            ends[k] = starts[k]


def script_to_cues(script: str, heard: List[Word], duration: float,
                   settings: SegmentSettings, lines_as_cues: bool,
                   activity=None) -> Tuple[List[Cue], List[Word]]:
    """Align script and build cues. Returns (cues, timed_script_words)."""
    timed = align_script_words(script, heard, duration, activity)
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
