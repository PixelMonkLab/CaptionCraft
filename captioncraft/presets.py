"""Built-in style presets and user-saved presets."""
from __future__ import annotations

import json
from typing import Dict

from .models import SegmentSettings, SubtitleStyle
from .paths import user_presets_file


def builtin_styles() -> Dict[str, SubtitleStyle]:
    """Built-in templates. The first one is the default."""
    S = SubtitleStyle
    items = [
        S(name="★ CaptionCraft Standard"),
        S(name="Classic outline", font_size=54, outline_width=3.0, shadow_opacity=0.6),
        S(name="YouTube box", font_size=48, bold=False, outline_width=0, shadow_offset=0,
          background_enabled=True, background_color="#000000", background_opacity=0.75,
          background_padding=8, margin_v=60),
        S(name="Netflix", font_size=52, bold=False, outline_width=2.0, shadow_offset=2.5,
          shadow_opacity=0.8, margin_v=80),
        S(name="Reels bold karaoke", font_family="Arial Black", font_size=84, uppercase=True,
          outline_width=6, shadow_offset=4, shadow_opacity=0.9, alignment=5, margin_v=0,
          karaoke=True, highlight_color="#FFE600", animation="pop"),
        S(name="Hormozi pop", font_family="Arial Black", font_size=80, uppercase=True,
          outline_width=7, shadow_offset=0, alignment=5, margin_v=0, karaoke=True,
          highlight_color="#39FF14", hide_punctuation=True, animation="pop"),
        S(name="MrBeast bold", font_family="Arial Black", font_size=88, uppercase=True,
          outline_width=8, shadow_offset=5, shadow_opacity=1.0, alignment=5, margin_v=0,
          hide_punctuation=True, animation="pop"),
        S(name="Red word highlight", font_family="Arial Black", font_size=76, uppercase=True,
          outline_width=6, shadow_offset=3, alignment=5, margin_v=0, karaoke=True,
          highlight_color="#FF3B30", hide_punctuation=True, animation="fadepop"),
        S(name="Neon glow", font_family="Trebuchet MS", font_size=66, outline_color="#00E5FF",
          outline_width=4, shadow_color="#00E5FF", shadow_opacity=0.55, shadow_offset=3,
          alignment=2, margin_v=90, animation="fade"),
        S(name="Gaming purple", font_family="Arial Black", font_size=72, uppercase=True,
          outline_color="#6D28D9", outline_width=6, shadow_offset=4, alignment=5, margin_v=0,
          karaoke=True, highlight_color="#22D3EE", animation="pop"),
        S(name="Kids comic", font_family="Comic Sans MS", font_size=66, primary_color="#FFE14D",
          outline_color="#5B2A86", outline_width=5, shadow_offset=3, animation="pop"),
        S(name="Minimal clean", font_family="Helvetica", font_size=46, bold=False, outline_width=0,
          shadow_offset=1.5, shadow_opacity=0.75, animation="fade"),
        S(name="Black on white", font_size=46, primary_color="#111111", outline_width=0,
          shadow_offset=0, background_enabled=True, background_color="#FFFFFF",
          background_opacity=0.94, background_padding=12),
        S(name="Soft pastel box", font_family="Verdana", font_size=44, primary_color="#2B2B2B",
          outline_width=0, shadow_offset=0, background_enabled=True, background_color="#FCE7F3",
          background_opacity=0.95, background_padding=14, animation="fade"),
        S(name="News lower-third", font_size=46, outline_width=0, shadow_offset=0,
          background_enabled=True, background_color="#C8102E", background_opacity=1.0,
          background_padding=14, alignment=1, margin_v=90, margin_l=90),
        S(name="Podcast lower-third", font_family="Verdana", font_size=46, outline_width=0,
          shadow_offset=0, background_enabled=True, background_color="#1E1E1E",
          background_opacity=0.85, background_padding=14, alignment=1, margin_v=90, margin_l=90),
        S(name="Documentary serif", font_family="Georgia", font_size=52, bold=False, italic=True,
          outline_width=1.5, shadow_offset=2, shadow_opacity=0.8, animation="fade"),
        S(name="Cinema yellow", font_family="Tahoma", font_size=50, primary_color="#FFE14D",
          outline_width=2.5, shadow_offset=2, margin_v=60),
        S(name="Top caption", font_family="Helvetica", font_size=44, bold=False,
          outline_width=1.5, shadow_offset=1, alignment=8, margin_v=50),
        S(name="Lowercase aesthetic", font_family="Helvetica", font_size=56, bold=False,
          lowercase=True, hide_punctuation=True, outline_width=0, shadow_offset=2,
          shadow_opacity=0.6, alignment=5, margin_v=0, animation="fade"),
    ]
    return {st.name: st for st in items}


def segment_presets() -> Dict[str, SegmentSettings]:
    return {
        "★ CaptionCraft Standard (1 line, natural phrases)": SegmentSettings(),
        "Standard (2 lines, 42 chars)": SegmentSettings(max_chars_per_line=42, max_lines=2, max_duration=6.0,
                                                        min_duration=0.8, min_gap=0.06, pause_split=0.7,
                                                        extend_to_fill=0.4),
        "Single line (TV/web)": SegmentSettings(max_chars_per_line=48, max_lines=1, max_duration=5.0,
                                                min_duration=0.8, pause_split=0.7),
        "Reels: 1 word at a time": SegmentSettings(max_chars_per_line=20, max_lines=1, words_per_cue=1,
                                                    min_duration=0.25, max_duration=2.0, extend_to_fill=0.15),
        "Reels: 3 words": SegmentSettings(max_chars_per_line=22, max_lines=1, words_per_cue=3,
                                          min_duration=0.4, max_duration=3.0, extend_to_fill=0.2),
        "Reels: short phrases": SegmentSettings(max_chars_per_line=24, max_lines=2, max_duration=3.0,
                                                min_duration=0.5, extend_to_fill=0.2, pause_split=0.5),
        "Netflix (42 chars, 7s)": SegmentSettings(max_chars_per_line=42, max_lines=2, max_duration=7.0,
                                                  min_duration=0.83, min_gap=0.083, pause_split=0.7),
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
