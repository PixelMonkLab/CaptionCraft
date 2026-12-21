"""Speech-to-text with word timestamps using faster-whisper (runs fully offline
after the model is downloaded once)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional

from .models import Word
from .paths import models_dir

MODELS = [
    ("tiny", "Tiny - fastest, lowest accuracy (~75 MB)"),
    ("base", "Base - fast (~145 MB)"),
    ("small", "Small - good balance (~480 MB)"),
    ("medium", "Medium - accurate, slower (~1.5 GB)"),
    ("large-v3-turbo", "Large v3 Turbo - near-best accuracy, fast (~1.6 GB)"),
    ("large-v3", "Large v3 - best accuracy, slowest (~3 GB)"),
    ("distil-large-v3", "Distil Large v3 - English only, fast"),
]

LANGUAGES = [
    ("", "Auto-detect"), ("en", "English"), ("hi", "Hindi"), ("ur", "Urdu"), ("bn", "Bengali"),
    ("ta", "Tamil"), ("te", "Telugu"), ("mr", "Marathi"), ("gu", "Gujarati"), ("kn", "Kannada"),
    ("ml", "Malayalam"), ("pa", "Punjabi"), ("ne", "Nepali"), ("es", "Spanish"), ("fr", "French"),
    ("de", "German"), ("it", "Italian"), ("pt", "Portuguese"), ("ru", "Russian"), ("ar", "Arabic"),
    ("tr", "Turkish"), ("fa", "Persian"), ("id", "Indonesian"), ("ms", "Malay"), ("th", "Thai"),
    ("vi", "Vietnamese"), ("zh", "Chinese"), ("ja", "Japanese"), ("ko", "Korean"), ("nl", "Dutch"),
    ("pl", "Polish"), ("uk", "Ukrainian"), ("sv", "Swedish"), ("el", "Greek"), ("he", "Hebrew"),
]


@dataclass
class TranscribeResult:
    words: List[Word]
    language: str
    language_probability: float
    duration: float


def detect_device(pref: str = "auto"):
    """Pick (device, compute_type). Uses an NVIDIA GPU when available."""
    if pref == "cpu":
        return "cpu", "int8"
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except Exception:
        pass
    if pref == "cuda":
        raise RuntimeError("No CUDA GPU found. Choose CPU.")
    return "cpu", "int8"


_model_cache = {}


def load_wav(path: str):
    """Read our 16 kHz mono 16-bit WAV into float32 samples.

    We pass samples (not a file path) to faster-whisper so it never calls PyAV,
    whose newer versions break faster-whisper's audio loader
    ("open() got an unexpected keyword argument 'metadata_errors'")."""
    import wave
    import numpy as np
    with wave.open(path, "rb") as w:
        if w.getsampwidth() != 2 or w.getframerate() != 16000:
            raise ValueError("unexpected wav format")
        data = w.readframes(w.getnframes())
        ch = w.getnchannels()
    audio = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        audio = audio.reshape(-1, ch).mean(axis=1)
    return audio


def load_model(name: str, device_pref: str = "auto", status: Callable[[str], None] = print):
    from faster_whisper import WhisperModel
    device, compute = detect_device(device_pref)
    key = (name, device, compute)
    if key in _model_cache:
        return _model_cache[key]
    status(f"Loading model '{name}' on {device.upper()} (first run downloads it)...")
    try:
        m = WhisperModel(name, device=device, compute_type=compute, download_root=str(models_dir()))
    except Exception:
        if device == "cuda":   # CUDA libs missing -> fall back to CPU
            status("GPU failed, falling back to CPU...")
            device, compute = "cpu", "int8"
            m = WhisperModel(name, device=device, compute_type=compute, download_root=str(models_dir()))
        else:
            raise
    _model_cache.clear()
    _model_cache[(name, device, compute)] = m
    return m


def transcribe(audio_path: str, model_name: str = "small", language: str = "",
               task: str = "transcribe", device: str = "auto", initial_prompt: Optional[str] = None,
               vad: bool = True, beam_size: int = 5,
               progress: Callable[[float, str], None] = lambda p, s: None,
               cancel: Callable[[], bool] = lambda: False) -> TranscribeResult:
    model = load_model(model_name, device, lambda s: progress(0.0, s))
    progress(0.0, "Analysing audio...")
    try:
        audio = load_wav(audio_path)
    except Exception:
        audio = audio_path            # fall back to faster-whisper's own decoder
    segments, info = model.transcribe(
        audio, language=language or None, task=task, word_timestamps=True,
        vad_filter=vad, vad_parameters={"min_silence_duration_ms": 400},
        beam_size=beam_size, initial_prompt=initial_prompt or None,
        condition_on_previous_text=False)
    words: List[Word] = []
    duration = float(info.duration or 0.0)
    for seg in segments:
        if cancel():
            raise InterruptedError("Cancelled")
        if seg.words:
            for w in seg.words:
                words.append(Word(w.word, float(w.start), float(w.end), float(w.probability)))
        elif seg.text.strip():
            # no word timing: spread across the segment
            toks = seg.text.split()
            dur = (seg.end - seg.start) / max(1, len(toks))
            for i, t in enumerate(toks):
                words.append(Word(" " + t, seg.start + i * dur, seg.start + (i + 1) * dur))
        frac = min(1.0, seg.end / duration) if duration else 0.0
        progress(frac, f"Transcribing... {seg.end:6.1f}s / {duration:.1f}s   {seg.text.strip()[:60]}")
    if words:
        words[0].text = words[0].text.lstrip()
    return TranscribeResult(words, info.language, float(info.language_probability), duration)
