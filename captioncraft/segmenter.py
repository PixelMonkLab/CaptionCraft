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
                 "और", "का", "की", "के", "में", "से", "को", "पर", "है", "तो",
                 # Hinglish determiners / modifiers that belong with the next word
                 "sabse", "bahut", "ek", "is", "us", "isi", "usi", "apna", "apni", "apne", "mera", "meri",
                 "mere", "har", "koi", "kuch", "kisi", "itna", "itni", "aisa", "aisi", "aise", "yeh", "woh",
                 "this", "that", "these", "those", "very", "my", "our", "some", "every", "each"}
VERB_END = {"hai", "hain", "tha", "thi", "the", "hoga", "hogi", "honge", "ho", "hoon", "gaya", "gayi",
            "gaye", "karo", "kijiye", "dijiye", "dekhiye", "chahiye", "is", "are", "was", "were",
            "है", "हैं", "था", "थी", "थे"}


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


CONJ = {"aur", "toh", "to", "ki", "par", "pe", "jo", "ya", "lekin", "kyonki", "kyunki", "jaise", "phir",
        "agar", "jab", "tab", "magar", "balki", "yaani", "matlab", "ya", "na",
        "and", "but", "or", "so", "because", "which", "that", "when", "if", "then", "while",
        "और", "तो", "कि", "पर", "जो", "या", "लेकिन", "क्योंकि", "जैसे", "फिर", "अगर", "जब"}
NO_START = {"hai", "hain", "tha", "thi", "the", "hoga", "hogi", "honge", "ho", "hoon", "raha", "rahe",
            "rahi", "sakte", "sakta", "sakti", "ke", "ki", "ka", "ko", "se", "mein", "ne", "wala", "wali",
            "wale", "diya", "liya", "gaya", "gayi", "gaye", "dena", "lena", "jaana", "chahiye",
            "है", "हैं", "था", "थी", "थे", "के", "की", "का", "को", "से", "में", "ने", "रहा", "रहे", "रही",
            "'s", "n't"}


def _clean(w: Word) -> str:
    return w.clean.lower().strip(".,!?;:\"'()[]…-।")


def _chunk_smart(words: List[Word], s: SegmentSettings) -> List[List[Word]]:
    """Phrase-aware splitting: split into sentences, then choose the best set of
    break points inside each sentence (dynamic programming over a naturalness cost)."""
    max_chars = s.max_chars_per_line * s.max_lines
    sentences, cur = [], []
    for w in words:
        if cur and (w.start - cur[-1].end) > s.pause_split:
            sentences.append(cur)
            cur = []
        cur.append(w)
        if s.split_on_punctuation and w.clean.rstrip('"\'”’').endswith(SENTENCE_END) \
                and not w.clean.endswith("...") and not _inside_quote(cur):
            # a very short sentence ("Mazaa aaya?") joins the next one
            if _len(cur) >= 14:
                sentences.append(cur)
                cur = []
    if cur:
        sentences.append(cur)

    out: List[List[Word]] = []
    for sent in sentences:
        out.extend(_dp_split(sent, s, max_chars))
    # merge a tiny orphan into its neighbour when everything still fits
    merged: List[List[Word]] = []
    for g in out:
        if merged and _len(g) < 8 and len(g) <= 2 and _len(merged[-1] + g) <= max_chars and \
                (g[-1].end - merged[-1][0].start) <= s.max_duration and \
                g[0].start - merged[-1][-1].end < 0.3 and \
                not merged[-1][-1].clean.endswith(SENTENCE_END):
            merged[-1] = merged[-1] + g
        else:
            merged.append(g)
    return merged


TARGET_FILL = 0.66
LONG_PENALTY = 0.0


def _inside_quote(ws: List[Word]) -> bool:
    return sum(w.text.count('"') + w.text.count("“") + w.text.count("”") for w in ws) % 2 == 1


def _dp_split(ws: List[Word], s: SegmentSettings, max_chars: int) -> List[List[Word]]:
    n = len(ws)
    if n == 0:
        return []
    target = max(8.0, TARGET_FILL * max_chars)
    INF = float("inf")
    best = [INF] * (n + 1)
    back = [0] * (n + 1)
    best[0] = 0.0
    for j in range(1, n + 1):
        for i in range(j - 1, -1, -1):
            seg = ws[i:j]
            chars = _len(seg)
            dur = seg[-1].end - seg[0].start
            if (chars > max_chars or dur > s.max_duration) and j - i > 1:
                break                       # longer segments only get worse
            cost = 1.0
            if chars < target:
                cost += ((target - chars) / target) ** 2 * 2.5
            else:
                cost += ((chars - target) / target) ** 2 * LONG_PENALTY
            if j < n:                       # quality of the break after ws[j-1]
                last, nxt = ws[j - 1], ws[j]
                lc, nc = _clean(last), _clean(nxt)
                if last.clean.endswith(CLAUSE_END + (":",)):
                    cost -= 1.6
                elif last.clean.endswith(("...", "…")):
                    cost -= 1.2
                if nc in CONJ:
                    cost -= 0.7
                if lc in WEAK_LINE_END or lc in CONJ:
                    cost += 1.4
                if nc in NO_START:
                    cost += 2.0
                if lc in VERB_END and not last.clean.endswith(CLAUSE_END):
                    cost -= 0.6                 # clause ends on its verb
                if _inside_quote(ws[:j]):
                    cost += 1.5                 # don't break inside "quotes"
                gap = nxt.start - last.end
                if gap > 0.25:
                    cost -= min(1.5, gap * 2)
            if best[i] + cost < best[j]:
                best[j] = best[i] + cost
                back[j] = i
    groups, j = [], n
    while j > 0:
        i = back[j]
        groups.append(ws[i:j])
        j = i
    return groups[::-1]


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
