"""High-level generation pipeline shared by the GUI and the command line."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Callable, List, Optional

from .aligner import even_timing_cues, script_to_cues
from .media import extract_audio, probe
from .models import Cue, SegmentSettings, Word
from .segmenter import segment_words

MODE_AUTO = "auto"          # transcribe audio -> subtitles
MODE_ALIGN = "align"        # use my script, timing from audio
MODE_EVEN = "even"          # use my script, spread evenly (no audio analysis)

HINDI_NATIVE = "native"     # Devanagari, as Whisper writes it
HINDI_MIXED = "mixed"       # Devanagari, but English words kept in English letters
HINDI_HINGLISH = "hinglish" # Hindi in English letters (Hinglish)


@dataclass
class GenerateOptions:
    mode: str = MODE_AUTO
    model: str = "large-v3-turbo"
    language: str = "hi"
    task: str = "transcribe"          # or "translate" (to English)
    device: str = "auto"
    script: str = ""
    lines_as_cues: bool = False
    vad: bool = True
    hindi_style: str = HINDI_HINGLISH
    hotwords: str = ""                # names / brands / special words to listen for
    recover_gaps: bool = True         # re-listen to parts with sound but no words


@dataclass
class GenerateResult:
    cues: List[Cue]
    words: List[Word]
    language: str
    duration: float
    warning: str = ""


def _too_fast(cues: List[Cue], limit: float = 30.0) -> List[Cue]:
    return [c for c in cues if c.duration > 0 and len(c.plain.replace(" ", "")) / c.duration > limit]


_LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z0-9'+.-]*[A-Za-z0-9]|[A-Za-z]")


def script_hotwords(script: str, limit: int = 30) -> List[str]:
    """Names, brands and English words in a script - given to the speech engine as hints.
    (We never give the script itself as a prompt: Whisper then skips the start of the audio.)"""
    seen, out = set(), []
    for m in _LATIN_WORD.finditer(script):
        w = m.group(0).strip(".-'")
        k = w.lower()
        if len(w) < 2 or k in seen:
            continue
        seen.add(k)
        out.append(w)
    # longest / most specific first
    out.sort(key=lambda w: (-(w[:1].isupper()), -len(w)))
    return out[:limit]


def _hotword_string(*parts: str) -> str:
    words, seen = [], set()
    for p in parts:
        for w in re.split(r"[,;\n]+|\s{2,}", p or ""):
            w = w.strip()
            if w and w.lower() not in seen:
                seen.add(w.lower())
                words.append(w)
    return " ".join(words)[:300]


def generate(video: str, opts: GenerateOptions, seg: SegmentSettings,
             progress: Callable[[float, str], None] = lambda p, s: None,
             cancel: Callable[[], bool] = lambda: False) -> GenerateResult:
    info = probe(video)
    duration = info.duration
    from . import wordfixes
    from .hinglish import (MIXED_PROMPT, english_in_hindi, hinglish_text, words_english_in_hindi,
                           words_to_hinglish)
    hindi_style = opts.hindi_style if opts.language in ("", "hi", "ur") else HINDI_NATIVE
    language = "hi" if opts.language == "ur" and hindi_style != HINDI_NATIVE else opts.language

    from .hinglish import has_devanagari

    def styled_script(lang_is_hindi: bool) -> str:
        sc = opts.script
        if not lang_is_hindi or not has_devanagari(sc):
            return sc                     # already in Latin letters: use it exactly as written
        if hindi_style == HINDI_HINGLISH:
            return hinglish_text(sc)
        if hindi_style == HINDI_MIXED:
            return english_in_hindi(sc)
        return sc

    if opts.mode in (MODE_ALIGN, MODE_EVEN) and not opts.script.strip():
        raise ValueError("Paste or load your script first.")

    if opts.mode == MODE_EVEN:
        act = None
        if info.has_audio:
            progress(0.0, "Reading audio...")
            try:
                from .transcriber import load_wav, speech_activity
                wav = extract_audio(video, cancel=cancel)
                try:
                    act = speech_activity(load_wav(wav))
                finally:
                    _rm(wav)
            except InterruptedError:
                raise
            except Exception:
                act = None
        script = styled_script(language in ("hi", ""))
        cues, _ = script_to_cues(script, [], duration, seg, opts.lines_as_cues, act)
        wordfixes.fix_cues(cues)
        progress(1.0, f"Done - {len(cues)} subtitles")
        return GenerateResult(cues, [w for c in cues for w in c.words], language or "hi", duration)

    if not info.has_audio:
        raise ValueError("This file has no audio track. Use 'I have the script: no audio analysis' instead.")

    progress(0.0, "Extracting audio...")
    wav = extract_audio(video, cancel=cancel)
    try:
        from .transcriber import transcribe
        hot = opts.hotwords
        if opts.mode == MODE_ALIGN:
            hot = _hotword_string(opts.hotwords, ", ".join(script_hotwords(opts.script)))
        res = transcribe(wav, opts.model, language,
                         opts.task if opts.mode == MODE_AUTO else "transcribe",
                         opts.device, None, opts.vad, progress=progress, cancel=cancel,
                         hotwords=_hotword_string(hot) or None,
                         prefer_hindi=hindi_style != HINDI_NATIVE,
                         hindi_prompt=MIXED_PROMPT if hindi_style != HINDI_NATIVE else None,
                         recover=opts.recover_gaps)
    finally:
        _rm(wav)
    duration = res.duration or duration
    is_hindi = (res.language or language) in ("hi", "ur")

    if opts.mode == MODE_ALIGN:
        progress(1.0, "Matching your script to the speech...")
        cues, words = script_to_cues(styled_script(is_hindi), res.words, duration, seg,
                                     opts.lines_as_cues, res.activity)
    else:
        words = res.words
        if is_hindi and hindi_style == HINDI_HINGLISH:
            words = words_to_hinglish(words)
        elif is_hindi and hindi_style == HINDI_MIXED:
            words = words_english_in_hindi(words)
        cues = segment_words(words, seg)
    _clamp(cues, duration)
    pairs = wordfixes.load()
    if pairs:
        wordfixes.fix_cues(cues, pairs)
        words = wordfixes.fix_words(words, pairs)
    warning = ""
    if opts.mode == MODE_ALIGN:
        fast = _too_fast(cues)
        if fast and len(fast) >= 3:
            tail = [c for c in fast if c.start >= duration - 3]
            if len(tail) >= 2:
                warning = (f"The last {len(tail)} lines of your script were not heard in this video - "
                           "they are squeezed into the final seconds. Is this the right script for this video?")
            else:
                warning = (f"{len(fast)} subtitles are very fast (red CPS). Part of your script may not be "
                           f"spoken in the video, starting around {fast[0].start:.0f}s.")
    progress(1.0, f"Done - {len(cues)} subtitles")
    return GenerateResult(cues, words, "hi" if is_hindi else (res.language or language), duration, warning)


def _rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _clamp(cues: List[Cue], duration: float) -> None:
    if duration <= 0:
        return
    for c in cues:
        c.end = min(c.end, duration)
        c.start = min(c.start, max(0.0, c.end - 0.05))
