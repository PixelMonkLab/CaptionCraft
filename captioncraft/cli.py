"""Command-line / batch mode.

Examples
--------
  # auto subtitles, SRT + ASS next to the video
  python main.py --cli video.mp4

  # Hindi, use my script for exact wording, reels style, burn into video
  python main.py --cli video.mp4 --script script.txt --language hi \
        --split "Reels: 3 words" --style "Reels bold karaoke" --burn

  # a whole folder of videos
  python main.py --cli D:/videos/*.mp4 --formats srt,vtt,ass --model large-v3-turbo
"""
from __future__ import annotations

import argparse
import glob
import sys
from pathlib import Path

from . import formats
from .media import burn_subtitles, probe
from .pipeline import MODE_ALIGN, MODE_AUTO, MODE_EVEN, GenerateOptions, generate
from .presets import builtin_styles, load_user_styles, segment_presets
from .transcriber import MODELS


def _bar(p, s):
    n = int(p * 30)
    sys.stdout.write(f"\r[{'#' * n}{'.' * (30 - n)}] {p * 100:5.1f}%  {s[:70]:<70}")
    sys.stdout.flush()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="captioncraft", description="Generate subtitle files from video.")
    ap.add_argument("inputs", nargs="+", help="video/audio files (wildcards allowed)")
    ap.add_argument("--script", help="text file with the exact script (aligns it to the audio)")
    ap.add_argument("--even", action="store_true", help="with --script: spread evenly, no audio analysis")
    ap.add_argument("--lines", action="store_true", help="with --script: each script line = one subtitle")
    ap.add_argument("--model", default="small", choices=[m for m, _ in MODELS])
    ap.add_argument("--language", default="", help="language code, e.g. en, hi, es (default: auto)")
    ap.add_argument("--translate", action="store_true", help="translate speech to English")
    ap.add_argument("--hindi", default="hinglish", choices=["native", "mixed", "hinglish"],
                    help="Hindi text: native script, mixed (English words in English), or hinglish")
    ap.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    ap.add_argument("--formats", default="srt,ass", help="comma list: " + ",".join(formats.FORMATS).lower())
    ap.add_argument("--out", help="output folder (default: next to each video)")
    styles = {**builtin_styles(), **load_user_styles()}
    ap.add_argument("--style", default="★ CaptionCraft Standard", help="style preset: " + " | ".join(styles))
    ap.add_argument("--split", default="★ CaptionCraft Standard (1 line, natural phrases)",
                    help="split preset: " + " | ".join(segment_presets()))
    ap.add_argument("--max-chars", type=int, help="override max characters per line")
    ap.add_argument("--max-lines", type=int, help="override max lines")
    ap.add_argument("--words", type=int, help="override words per subtitle (reels)")
    ap.add_argument("--srt-styled", action="store_true", help="add style tags to SRT")
    ap.add_argument("--burn", action="store_true", help="also render a video with burned-in subtitles")
    ap.add_argument("--crf", type=int, default=18)
    a = ap.parse_args(argv)

    files = []
    for pat in a.inputs:
        files.extend(glob.glob(pat) or [pat])
    style = styles.get(a.style)
    if style is None:
        print(f"Unknown style '{a.style}'")
        return 2
    seg = segment_presets().get(a.split)
    if seg is None:
        print(f"Unknown split preset '{a.split}'")
        return 2
    if a.max_chars:
        seg.max_chars_per_line = a.max_chars
    if a.max_lines:
        seg.max_lines = a.max_lines
    if a.words is not None:
        seg.words_per_cue = a.words
    script = Path(a.script).read_text(encoding="utf-8-sig") if a.script else ""
    mode = MODE_EVEN if (a.even and script) else MODE_ALIGN if script else MODE_AUTO
    fmt_map = {k.lower(): k for k in formats.FORMATS}
    fmts = [fmt_map.get(f.strip().lower()) for f in a.formats.split(",") if f.strip()]
    if None in fmts:
        print("Unknown format in --formats")
        return 2

    rc = 0
    for f in files:
        print(f"\n=== {f}")
        try:
            info = probe(f)
            opts = GenerateOptions(mode=mode, model=a.model, language=a.language,
                                   task="translate" if a.translate else "transcribe",
                                   device=a.device, script=script, lines_as_cues=a.lines,
                                   hindi_style=a.hindi)
            res = generate(f, opts, seg, progress=_bar)
            print()
            out_dir = Path(a.out) if a.out else Path(f).parent
            out_dir.mkdir(parents=True, exist_ok=True)
            base = out_dir / Path(f).stem
            for fm in fmts:
                p = formats.write(fm, base.with_name(base.name + formats.FORMATS[fm][0]), res.cues, style,
                                  info.width, info.height, a.srt_styled, res.language or "en")
                print("  wrote", p)
            if a.burn:
                ass = formats.export_ass(res.cues, style, info.width, info.height)
                out = str(base) + "_subtitled.mp4"
                burn_subtitles(f, ass, out, crf=a.crf, duration=info.duration,
                               progress=lambda p: _bar(p, "burning"))
                print("\n  wrote", out)
        except Exception as e:
            print(f"\n  ERROR: {e}")
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
