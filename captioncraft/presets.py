"""Built-in style presets and user-saved presets."""
from __future__ import annotations

import json
from typing import Dict

from .models import SegmentSettings, SubtitleStyle
from .paths import user_presets_file


def builtin_styles() -> Dict[str, SubtitleStyle]:
    s = {}
    s["Classic (white + outline)"] = SubtitleStyle(name="Classic (white + outline)")
    s["YouTube (box)"] = SubtitleStyle(
        name="YouTube (box)", font_family="Arial", font_size=48, bold=False,
        outline_width=0, shadow_offset=0, background_enabled=True,
        background_color="#000000", background_opacity=0.75, background_padding=8, margin_v=60)
    s["Netflix style"] = SubtitleStyle(
        name="Netflix style", font_family="Arial", font_size=52, bold=False,
        outline_width=2.0, shadow_offset=2.5, shadow_opacity=0.8, margin_v=80)
    s["Reels / Shorts (bold karaoke)"] = SubtitleStyle(
        name="Reels / Shorts (bold karaoke)", font_family="Arial Black", font_size=84, bold=True,
        uppercase=True, outline_width=6, shadow_offset=4, shadow_opacity=0.9,
        alignment=5, margin_v=0, karaoke=True, highlight_color="#FFE600")
    s["Podcast lower-third"] = SubtitleStyle(
        name="Podcast lower-third", font_family="Verdana", font_size=46, bold=True,
        outline_width=0, shadow_offset=0, background_enabled=True, background_color="#1E1E1E",
        background_opacity=0.85, background_padding=14, alignment=1, margin_v=90, margin_l=90)
    s["Top caption (minimal)"] = SubtitleStyle(
        name="Top caption (minimal)", font_family="Helvetica", font_size=44, bold=False,
        outline_width=1.5, shadow_offset=1, alignment=8, margin_v=50)
    s["Cinema yellow"] = SubtitleStyle(
        name="Cinema yellow", font_family="Tahoma", font_size=50, bold=True,
        primary_color="#FFE14D", outline_width=2.5, shadow_offset=2, margin_v=60)
    return s


def segment_presets() -> Dict[str, SegmentSettings]:
    return {
        "Standard (2 lines, 42 chars)": SegmentSettings(),
        "Single line (TV/web)": SegmentSettings(max_chars_per_line=48, max_lines=1, max_duration=5.0),
        "Reels: 1 word at a time": SegmentSettings(max_chars_per_line=20, max_lines=1, words_per_cue=1,
                                                    min_duration=0.25, max_duration=2.0, extend_to_fill=0.15),
        "Reels: 3 words": SegmentSettings(max_chars_per_line=22, max_lines=1, words_per_cue=3,
                                          min_duration=0.4, max_duration=3.0, extend_to_fill=0.2),
        "Reels: short phrases": SegmentSettings(max_chars_per_line=24, max_lines=2, max_duration=3.0,
                                                min_duration=0.5, extend_to_fill=0.2),
        "Netflix (42 chars, 7s)": SegmentSettings(max_chars_per_line=42, max_lines=2, max_duration=7.0,
                                                  min_duration=0.83, min_gap=0.083),
    }


def load_user_styles() -> Dict[str, SubtitleStyle]:
    f = user_presets_file()
    if not f.exists():
        return {}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        return {k: SubtitleStyle.from_dict(v) for k, v in data.items()}
    except Exception:
        return {}


def save_user_style(style: SubtitleStyle) -> None:
    from dataclasses import asdict
    f = user_presets_file()
    data = {}
    if f.exists():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data[style.name] = asdict(style)
    f.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def delete_user_style(name: str) -> None:
    f = user_presets_file()
    if not f.exists():
        return
    data = json.loads(f.read_text(encoding="utf-8"))
    data.pop(name, None)
    f.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
