"""Your own spelling fixes, applied automatically after every generation.

Stored per user (word_fixes.json in the app data folder) so they survive updates.
"""
from __future__ import annotations

import json
import re
from typing import List, Tuple

from .models import Cue, Word
from .paths import app_data_dir


def _file():
    return app_data_dir() / "word_fixes.json"


def load() -> List[Tuple[str, str]]:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
        return [(a, b) for a, b in data if a.strip()]
    except Exception:
        return []


def save(pairs: List[Tuple[str, str]]) -> None:
    _file().write_text(json.dumps([[a, b] for a, b in pairs if a.strip()], ensure_ascii=False, indent=1),
                       encoding="utf-8")


def _pattern(src: str):
    return re.compile(r"(?<![\w\u0900-\u097F])" + re.escape(src) + r"(?![\w\u0900-\u097F])", re.IGNORECASE)


def _keep_case(found: str, repl: str) -> str:
    if found[:1].isupper() and repl[:1].islower():
        return repl[:1].upper() + repl[1:]
    return repl


def fix_text(text: str, pairs=None) -> str:
    for src, dst in (pairs if pairs is not None else load()):
        text = _pattern(src).sub(lambda m: _keep_case(m.group(0), dst), text)
    return text


def fix_words(words: List[Word], pairs=None) -> List[Word]:
    """Single-word fixes on timed words (keeps word timing for karaoke)."""
    pairs = pairs if pairs is not None else load()
    single = [(a, b) for a, b in pairs if " " not in a.strip()]
    if not single:
        return words
    out = []
    for w in words:
        lead = w.text[:len(w.text) - len(w.text.lstrip())]
        out.append(Word(lead + fix_text(w.text.lstrip(), single), w.start, w.end, w.prob))
    return out


def fix_cues(cues: List[Cue], pairs=None) -> int:
    """Apply all fixes to cue text (and words). Returns number of cues changed."""
    pairs = pairs if pairs is not None else load()
    n = 0
    for c in cues:
        new = fix_text(c.text, pairs)
        if new != c.text:
            n += 1
            c.text = new
            c.words = fix_words(c.words, pairs)
            if not c.words_match_text():
                c.words = []
    return n
