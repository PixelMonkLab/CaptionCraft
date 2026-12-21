"""High-level generation pipeline shared by the GUI and the command line."""
from __future__ import annotations

import os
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
    model: str = "small"
    language: str = ""
    task: str = "transcribe"          # or "translate" (to English)
    device: str = "auto"
    script: str = ""
    lines_as_cues: bool = False
    vad: bool = True
    hindi_style: str = HINDI_NATIVE


@dataclass
class GenerateResult:
    cues: List[Cue]
    words: List[Word]
    language: str
    duration: float


def generate(video: str, opts: GenerateOptions, seg: SegmentSettings,
             progress: Callable[[float, str], None] = lambda p, s: None,
             cancel: Callable[[], bool] = lambda: False) -> GenerateResult:
    info = probe(video)
    duration = info.duration
    from .hinglish import (MIXED_PROMPT, english_in_hindi, hinglish_text, words_english_in_hindi,
                           words_to_hinglish)
    hindi_style = opts.hindi_style if opts.language in ("", "hi") else HINDI_NATIVE
    language = "hi" if hindi_style != HINDI_NATIVE else opts.language
    script = opts.script
    if hindi_style == HINDI_HINGLISH and script.strip():
        script = hinglish_text(script)
    elif hindi_style == HINDI_MIXED and script.strip():
        script = english_in_hindi(script)

    if opts.mode == MODE_EVEN:
        if not opts.script.strip():
            raise ValueError("Paste or load your script first.")
        cues = even_timing_cues(script, duration, seg, opts.lines_as_cues)
        progress(1.0, "Done")
        return GenerateResult(cues, [w for c in cues for w in c.words], language, duration)

    if not info.has_audio:
        raise ValueError("This file has no audio track. Use 'Script - even timing' mode instead.")
    if opts.mode == MODE_ALIGN and not opts.script.strip():
        raise ValueError("Paste or load your script first.")

    progress(0.0, "Extracting audio...")
    wav = extract_audio(video, cancel=cancel)
    try:
        from .transcriber import transcribe
        prompt = None
        if opts.mode == MODE_ALIGN:
            prompt = " ".join(opts.script.split())[:400]   # bias recognition toward the script's words
        elif hindi_style != HINDI_NATIVE:
            prompt = MIXED_PROMPT                          # keep English words in English letters
        res = transcribe(wav, opts.model, language, opts.task if opts.mode == MODE_AUTO else "transcribe",
                         opts.device, prompt, opts.vad, progress=progress, cancel=cancel)
    finally:
        try:
            os.remove(wav)
        except OSError:
            pass
    duration = res.duration or duration

    if opts.mode == MODE_ALIGN:
        progress(1.0, "Aligning script to speech...")
        cues, words = script_to_cues(script, res.words, duration, seg, opts.lines_as_cues)
    else:
        words = res.words
        if hindi_style == HINDI_HINGLISH and (res.language or language) == "hi":
            words = words_to_hinglish(words)
        elif hindi_style == HINDI_MIXED and (res.language or language) == "hi":
            words = words_english_in_hindi(words)
        from . import wordfixes
        words = wordfixes.fix_words(words)
        cues = segment_words(words, seg)
    _clamp(cues, duration)
    from . import wordfixes
    pairs = wordfixes.load()
    if pairs:
        wordfixes.fix_cues(cues, pairs)
        words = wordfixes.fix_words(words, pairs)
    progress(1.0, f"Done - {len(cues)} subtitles")
    return GenerateResult(cues, words, res.language, duration)


def _clamp(cues: List[Cue], duration: float) -> None:
    if duration <= 0:
        return
    for c in cues:
        c.end = min(c.end, duration)
        c.start = min(c.start, max(0.0, c.end - 0.05))
