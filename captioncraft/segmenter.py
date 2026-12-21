"""Turn a stream of timed words into well-formed subtitle cues.

Rules follow common broadcast guidelines: limited characters per line, limited
lines, a maximum on-screen time, break at sentence ends and pauses, balanced
line breaks, minimum duration and minimum gap between cues.
"""
from __future__ import annotations

from typing import List, Sequence

from .models import Cue, SegmentSettings, Word

SENTENCE_END = tuple(".?!。？！।॥…")
CLAUSE_END = tuple(",;:，、—–")
# Words a line should preferably not END with (break before them instead).
WEAK_LINE_END = {"a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "at", "for",
                 "with", "is", "are", "was", "my", "your", "his", "her", "our", "their",
                 "और", "का", "की", "के", "में", "से", "को", "पर", "है", "तो"}


def join_words(words: Sequence[Word]) -> str:
    """Join words keeping the original spacing (works for space-less scripts too)."""
    text = "".join(w.text for w in words).strip()
    return " ".join(text.split(" ")) if text else ""


def _len(words: Sequence[Word]) -> int:
    return len(join_words(words))


def segment_words(words: List[Word], s: SegmentSettings) -> List[Cue]:
    words = [w for w in words if w.clean]
    if not words:
        return []

    groups: List[List[Word]] = []
    if s.words_per_cue and s.words_per_cue > 0:
        groups = _chunk_fixed(words, s)
    else:
        groups = _chunk_smart(words, s)

    cues = []
    for g in groups:
        text = wrap_lines(g, s.max_chars_per_line, s.max_lines)
        cues.append(Cue(start=g[0].start, end=g[-1].end, text=text, words=list(g)))
    fix_timing(cues, s)
    return cues


def _chunk_fixed(words: List[Word], s: SegmentSettings) -> List[List[Word]]:
    out, cur = [], []
    for i, w in enumerate(words):
        if cur:
            gap = w.start - cur[-1].end
            if (len(cur) >= s.words_per_cue or gap > s.pause_split
                    or (s.split_on_punctuation and cur[-1].clean.endswith(SENTENCE_END))
                    or _len(cur + [w]) > s.max_chars_per_line * s.max_lines):
                out.append(cur)
                cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def _chunk_smart(words: List[Word], s: SegmentSettings) -> List[List[Word]]:
    max_chars = s.max_chars_per_line * s.max_lines
    out, cur = [], []
    for w in words:
        if cur:
            gap = w.start - cur[-1].end
            too_long = _len(cur + [w]) > max_chars
            too_slow = (w.end - cur[0].start) > s.max_duration
            pause = gap > s.pause_split
            if too_long or too_slow or pause:
                # Prefer to cut at the last clause punctuation inside cur, if any,
                # so the remainder flows into the next cue naturally.
                if (too_long or too_slow) and s.split_on_punctuation:
                    cut = _last_punct_index(cur)
                    if cut is not None and cut >= len(cur) // 2 and cut < len(cur) - 1:
                        out.append(cur[:cut + 1])
                        cur = cur[cut + 1:]
                        # re-check after the cut
                        if _len(cur + [w]) > max_chars or (w.end - cur[0].start) > s.max_duration:
                            out.append(cur)
                            cur = []
                        cur.append(w)
                        continue
                out.append(cur)
                cur = []
        cur.append(w)
        if s.split_on_punctuation and w.clean.endswith(SENTENCE_END):
            # end the cue at a sentence end unless it is very short
            if _len(cur) >= max(8, max_chars * 0.25):
                out.append(cur)
                cur = []
    if cur:
        # avoid a tiny orphan cue at the very end
        if out and len(cur) <= 1 and _len(out[-1] + cur) <= max_chars and \
                (cur[-1].end - out[-1][0].start) <= s.max_duration and \
                cur[0].start - out[-1][-1].end < s.pause_split:
            out[-1].extend(cur)
        else:
            out.append(cur)
    return out


def _last_punct_index(words: List[Word]):
    for i in range(len(words) - 1, -1, -1):
        if words[i].clean.endswith(CLAUSE_END + SENTENCE_END):
            return i
    return None


def wrap_lines(words: Sequence[Word], max_chars: int, max_lines: int) -> str:
    """Split a cue into up to max_lines balanced lines."""
    text = join_words(words)
    if len(text) <= max_chars or max_lines <= 1 or len(words) < 2:
        return text
    tokens = [w.clean for w in words]
    # Languages without spaces (Chinese/Japanese): split by characters.
    if " " not in text:
        n = min(max_lines, -(-len(text) // max_chars))
        size = -(-len(text) // n)
        return "\n".join(text[i:i + size] for i in range(0, len(text), size))
    n_lines = min(max_lines, max(2, -(-len(text) // max_chars)))
    if n_lines == 2:
        best, best_score = None, None
        for i in range(1, len(tokens)):
            a = " ".join(tokens[:i])
            b = " ".join(tokens[i:])
            over = max(0, len(a) - max_chars) + max(0, len(b) - max_chars)
            score = over * 100 + abs(len(a) - len(b))
            if tokens[i - 1].endswith(CLAUSE_END + SENTENCE_END):
                score -= 12
            if tokens[i - 1].lower().strip(",.") in WEAK_LINE_END:
                score += 10
            # bottom-heavy (pyramid) shape reads slightly better
            if len(a) > len(b):
                score += 2
            if best_score is None or score < best_score:
                best, best_score = i, score
        return " ".join(tokens[:best]) + "\n" + " ".join(tokens[best:])
    # 3+ lines: greedy wrap at an even target width
    target = -(-len(text) // n_lines)
    lines, cur = [], ""
    for t in tokens:
        cand = (cur + " " + t).strip()
        if len(cand) > max(target, 1) and cur and len(lines) < n_lines - 1:
            lines.append(cur)
            cur = t
        else:
            cur = cand
    lines.append(cur)
    return "\n".join(lines)


def fix_timing(cues: List[Cue], s: SegmentSettings) -> None:
    """Enforce min duration / min gap and let text linger a little after speech."""
    for i, c in enumerate(cues):
        nxt = cues[i + 1].start if i + 1 < len(cues) else None
        limit = (nxt - s.min_gap) if nxt is not None else c.end + 10
        target_end = max(c.end + s.extend_to_fill, c.start + s.min_duration)
        c.end = max(c.end, min(target_end, limit))
        if nxt is not None and c.end > nxt - s.min_gap:
            c.end = max(c.start + 0.05, nxt - s.min_gap)
        if c.end <= c.start:
            c.end = c.start + 0.05


def resegment_cue_texts(cues: List[Cue], s: SegmentSettings) -> None:
    """Re-wrap existing cue text without changing timing."""
    for c in cues:
        toks = c.plain.split(" ")
        ws = [Word((" " if i else "") + t, c.start, c.end) for i, t in enumerate(toks)]
        c.text = wrap_lines(ws, s.max_chars_per_line, s.max_lines)
