"""Speech-to-text with word timestamps using faster-whisper (runs fully offline
after the model is downloaded once)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

from .models import Word
from .paths import models_dir

MODELS = [
    ("large-v3-turbo", "Large v3 Turbo  ★ best for Hindi (1.6 GB)"),
    ("large-v3", "Large v3  · most accurate, slow (3 GB)"),
    ("medium", "Medium  · good (1.5 GB)"),
    ("small", "Small  · fast, weak Hindi (480 MB)"),
    ("base", "Base  · draft quality (145 MB)"),
    ("tiny", "Tiny  · quickest draft (75 MB)"),
    ("distil-large-v3", "Distil Large v3  · English only"),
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
    activity: object = None        # numpy bool array, 20 ms frames (sound present)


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


SR = 16000
HOP = 0.02            # activity frame = 20 ms

# Phrases Whisper invents on music/silence - never accept them from the recovery pass
_HALLUCINATIONS = ("thank you for watching", "thanks for watching", "subscribe", "please like",
                   "subtitles by", "amara.org", "सब्सक्राइब", "धन्यवाद", "शुक्रिया", "like and share")


def speech_activity(audio, hop: float = HOP):
    """Per-frame 'there is sound here' flags (energy above the recording's noise floor)."""
    import numpy as np
    n = int(len(audio) / (SR * hop))
    if n <= 0:
        return np.zeros(0, dtype=bool)
    fr = audio[: n * int(SR * hop)].reshape(n, int(SR * hop))
    rms = np.sqrt((fr.astype(np.float32) ** 2).mean(axis=1) + 1e-12)
    floor = float(np.percentile(rms, 10))
    loud = float(np.percentile(rms, 95))
    thr = max(floor * 2.2, loud * 0.06, 0.004)
    act = rms > thr
    # close tiny holes (between syllables) and drop isolated clicks
    k = 6
    padded = np.convolve(act.astype(np.int8), np.ones(k, dtype=np.int8), mode="same") > 0
    return padded


def _decode(model, audio, offset: float, kw: dict, cancel, progress=None, total=0.0, prefix=""):
    offset = float(offset)
    segments, info = model.transcribe(audio, **kw)
    out = []
    for seg in segments:
        if cancel():
            raise InterruptedError("Cancelled")
        seg_words = []
        if seg.words:
            for w in seg.words:
                seg_words.append(Word(w.word, float(w.start) + offset, float(w.end) + offset,
                                      float(w.probability)))
        elif seg.text.strip():
            toks = seg.text.split()
            dur = (seg.end - seg.start) / max(1, len(toks))
            for i, t in enumerate(toks):
                seg_words.append(Word(" " + t, seg.start + offset + i * dur, seg.start + offset + (i + 1) * dur, 0.5))
        out.append((seg, seg_words))
        if progress and total:
            progress(min(1.0, (seg.end + offset) / total),
                     f"{prefix}{seg.end + offset:6.1f}s / {total:.1f}s   {seg.text.strip()[:60]}")
    return out, info


def find_gaps(words: List[Word], duration: float, act, hop: float = HOP,
              min_gap: float = 1.0, min_active: float = 0.3):
    """Stretches with sound but no recognised words."""
    import numpy as np
    edges = [0.0]
    for w in words:
        edges += [w.start, w.end]
    edges.append(duration)
    gaps = []
    for k in range(0, len(edges), 2):
        a, b = edges[k], edges[k + 1]
        if b - a < min_gap or act is None or len(act) == 0:
            continue
        fa, fb = int(a / hop), min(len(act), int(b / hop))
        if fb <= fa:
            continue
        seg = act[fa:fb]
        if float(np.mean(seg)) >= min_active:
            # trim silent edges
            idx = np.nonzero(seg)[0]
            gaps.append((float(a + idx[0] * hop), float(a + (idx[-1] + 1) * hop)))
    return gaps


def recover_gaps(model, audio, words: List[Word], duration: float, act, kw: dict,
                 progress, cancel) -> Tuple[List[Word], int]:
    """Re-listen to stretches that have sound but no words (with the silence filter off)."""
    gaps = find_gaps(words, duration, act)
    if not gaps:
        return words, 0
    kw2 = dict(kw)
    kw2["vad_filter"] = False
    kw2.pop("vad_parameters", None)
    kw2["no_speech_threshold"] = 0.6
    added = []
    for gi, (a, b) in enumerate(gaps):
        if cancel():
            raise InterruptedError("Cancelled")
        progress(min(1.0, b / duration) if duration else 1.0,
                 f"Double-checking a part with no subtitles ({a:.1f}s - {b:.1f}s)  {gi + 1}/{len(gaps)}")
        lo, hi = max(0.0, a - 0.3), min(duration, b + 0.3)
        clip = audio[int(lo * SR): int(hi * SR)]
        if len(clip) < SR * 0.4:
            continue
        try:
            results, _ = _decode(model, clip, lo, kw2, cancel)
        except InterruptedError:
            raise
        except Exception:
            continue
        for seg, ws in results:
            text = seg.text.strip().lower()
            if not ws or not text:
                continue
            if any(h in text for h in _HALLUCINATIONS):
                continue
            if getattr(seg, "no_speech_prob", 0) > 0.7 or getattr(seg, "avg_logprob", 0) < -1.4:
                continue
            if getattr(seg, "compression_ratio", 1) > 2.6:        # repetitive = hallucination
                continue
            mean_p = sum(w.prob for w in ws) / len(ws)
            if mean_p < 0.4:
                continue
            for w in ws:
                mid = (w.start + w.end) / 2
                if a - 0.15 <= mid <= b + 0.15 and w.prob >= 0.2:
                    added.append(w)
    if not added:
        return words, 0
    merged = sorted(words + added, key=lambda w: w.start)
    # remove overlaps / duplicates created at the gap borders
    clean: List[Word] = []
    for w in merged:
        if clean and w.start < clean[-1].end - 0.02:
            if w.clean.lower() == clean[-1].clean.lower():
                continue
            w = Word(w.text, clean[-1].end, max(w.end, clean[-1].end + 0.05), w.prob)
        clean.append(w)
    return clean, len(added)


def transcribe(audio_path: str, model_name: str = "large-v3-turbo", language: str = "",
               task: str = "transcribe", device: str = "auto", initial_prompt: Optional[str] = None,
               vad: bool = True, beam_size: int = 5,
               progress: Callable[[float, str], None] = lambda p, s: None,
               cancel: Callable[[], bool] = lambda: False,
               hotwords: Optional[str] = None, prefer_hindi: bool = False,
               hindi_prompt: Optional[str] = None, recover: bool = True) -> TranscribeResult:
    """Speech -> timed words.

    prefer_hindi: with language auto-detect, Hindi spoken audio that Whisper labels as
    Urdu is treated as Hindi, and `hindi_prompt` is used only if the audio is Hindi.
    recover: re-listen to stretches with sound but no words (fixes skipped parts).
    """
    model = load_model(model_name, device, lambda s: progress(0.0, s))
    progress(0.0, "Analysing audio...")
    audio = load_wav(audio_path)
    duration = len(audio) / SR
    act = speech_activity(audio)

    lang = language or ""
    if not lang:
        progress(0.0, "Detecting language...")
        try:
            det, _p, _all = model.detect_language(audio, language_detection_segments=4)
        except Exception:
            det = ""
        lang = det or ""
        if prefer_hindi and lang in ("hi", "ur"):
            lang = "hi"
    prompt = initial_prompt
    if hindi_prompt and lang == "hi" and not prompt:
        prompt = hindi_prompt

    kw = dict(language=lang or None, task=task, word_timestamps=True, beam_size=beam_size,
              initial_prompt=prompt or None, condition_on_previous_text=False,
              no_speech_threshold=0.75, log_prob_threshold=-1.2,
              hotwords=hotwords or None)
    if vad:
        kw["vad_filter"] = True
        kw["vad_parameters"] = {"threshold": 0.3, "min_silence_duration_ms": 700, "speech_pad_ms": 400}
    results, info = _decode(model, audio, 0.0, kw, cancel, progress, duration, "Transcribing... ")
    words = [w for _seg, ws in results for w in ws]
    if recover:
        words, n_added = recover_gaps(model, audio, words, duration, act, kw, progress, cancel)
        if n_added:
            progress(1.0, f"Recovered {n_added} words from parts the first pass skipped")
    if words:
        words[0].text = words[0].text.lstrip()
    res = TranscribeResult(words, info.language if not lang else lang,
                           float(getattr(info, "language_probability", 1.0)), duration)
    res.activity = act
    return res
