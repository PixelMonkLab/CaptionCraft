"""Subtitle file export and import.

Export: SRT, WebVTT, ASS (full styling + karaoke), SSA, SBV (YouTube),
TTML/DFXP, LRC, plain TXT, JSON (with word timings), CSV.
Import: SRT, VTT, ASS/SSA, SBV, JSON.
"""
from __future__ import annotations

import csv
import html
import io
import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Callable, Dict, List

from .models import REFERENCE_HEIGHT, Cue, SubtitleStyle, Word, display_text, play_res

# ---------------------------------------------------------------- time helpers

def _split(t: float):
    t = max(0.0, t)
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return h, m, s, ms


def ts_srt(t: float) -> str:
    h, m, s, ms = _split(t)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def ts_vtt(t: float) -> str:
    h, m, s, ms = _split(t)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def ts_ass(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def ts_sbv(t: float) -> str:
    h, m, s, ms = _split(t)
    return f"{h:d}:{m:02d}:{s:02d}.{ms:03d}"


def ts_lrc(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{m:02d}:{s:02d}.{cs:02d}"


def parse_time(s: str) -> float:
    """Parse 'HH:MM:SS,mmm', 'H:MM:SS.cc', 'MM:SS.mmm', '12.5' ..."""
    s = s.strip().replace(",", ".")
    if not s:
        raise ValueError("empty time")
    parts = s.split(":")
    sec = 0.0
    for p in parts:
        sec = sec * 60 + float(p)
    return sec


def _txt(text: str, style: SubtitleStyle | None) -> str:
    return display_text(text, style) if style else text


# ---------------------------------------------------------------- exporters

def export_srt(cues: List[Cue], style: SubtitleStyle | None = None, styled: bool = False) -> str:
    out = []
    for i, c in enumerate(cues, 1):
        text = _txt(c.text, style)
        if styled and style:
            if style.bold:
                text = f"<b>{text}</b>"
            if style.italic:
                text = f"<i>{text}</i>"
            if style.primary_color.upper() != "#FFFFFF":
                text = f'<font color="{style.primary_color}">{text}</font>'
            if style.alignment != 2:
                text = "{\\an%d}" % style.alignment + text
        out.append(f"{i}\n{ts_srt(c.start)} --> {ts_srt(c.end)}\n{text}\n")
    return "\n".join(out)


def export_vtt(cues: List[Cue], style: SubtitleStyle | None = None, styled: bool = True,
               width: int = 1920, height: int = 1080) -> str:
    lines = ["WEBVTT", ""]
    settings = ""
    if style and styled:
        a = style.alignment
        rgba_bg = _css_rgba(style.background_color, style.background_opacity) \
            if style.background_enabled else "transparent"
        css = [f"color: {style.primary_color};",
               f"font-family: '{style.font_family}', sans-serif;",
               f"background-color: {rgba_bg};"]
        if style.bold:
            css.append("font-weight: bold;")
        if style.italic:
            css.append("font-style: italic;")
        if style.outline_width > 0:
            css.append(f"text-shadow: 0 0 {max(1, style.outline_width):.0f}px {style.outline_color}, "
                       f"0 0 {max(1, style.outline_width):.0f}px {style.outline_color};")
        lines += ["STYLE", "::cue {", *("  " + c for c in css), "}", ""]
        row = (a - 1) // 3        # 0 bottom, 1 middle, 2 top
        col = (a - 1) % 3         # 0 left, 1 center, 2 right
        ph = play_res(width, height)[1]
        vpos = {0: 100 - style.margin_v / ph * 100, 1: 50, 2: style.margin_v / ph * 100}[row]
        valign = {0: "end", 1: "center", 2: "start"}[row]
        halign = {0: "left", 1: "center", 2: "right"}[col]
        settings = f" line:{vpos:.0f}%,{valign} align:{halign}"
        if col == 0:
            settings += " position:5%,line-left"
        elif col == 2:
            settings += " position:95%,line-right"
    for i, c in enumerate(cues, 1):
        lines.append(str(i))
        lines.append(f"{ts_vtt(c.start)} --> {ts_vtt(c.end)}{settings}")
        lines.append(html.escape(_txt(c.text, style), quote=False))
        lines.append("")
    return "\n".join(lines)


def _css_rgba(hex_color: str, alpha: float) -> str:
    r, g, b = _rgb(hex_color)
    return f"rgba({r},{g},{b},{alpha:.2f})"


def _rgb(hex_color: str):
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def ass_color(hex_color: str, opacity: float = 1.0) -> str:
    r, g, b = _rgb(hex_color)
    a = int(round((1.0 - max(0.0, min(1.0, opacity))) * 255))
    return f"&H{a:02X}{b:02X}{g:02X}{r:02X}"


def export_ass(cues: List[Cue], style: SubtitleStyle, width: int = 1920, height: int = 1080,
               ssa: bool = False) -> str:
    """Advanced SubStation Alpha with full styling. Sizes use a 1080p reference
    canvas (PlayResY=1080) so they scale to any video resolution."""
    st = style
    play_x, play_y = play_res(width, height)
    if st.karaoke:
        primary = ass_color(st.highlight_color, st.text_opacity)
        secondary = ass_color(st.primary_color, st.text_opacity)
    else:
        primary = ass_color(st.primary_color, st.text_opacity)
        secondary = ass_color(st.highlight_color, st.text_opacity)
    if st.background_enabled:
        border_style = 3
        outline_col = ass_color(st.background_color, st.background_opacity)
        outline = st.background_padding
        back_col = ass_color(st.shadow_color, st.shadow_opacity)
    else:
        border_style = 1
        outline_col = ass_color(st.outline_color, 1.0)
        outline = st.outline_width
        back_col = ass_color(st.shadow_color, st.shadow_opacity)
    b = -1 if st.bold else 0
    it = -1 if st.italic else 0
    un = -1 if st.underline else 0
    out = io.StringIO()
    out.write("[Script Info]\n; Generated by CaptionCraft\n")
    out.write(f"ScriptType: {'v4.00' if ssa else 'v4.00+'}\n")
    out.write(f"PlayResX: {play_x}\nPlayResY: {play_y}\n")
    out.write("WrapStyle: 0\nScaledBorderAndShadow: yes\nYCbCr Matrix: TV.709\n\n")
    if ssa:
        out.write("[V4 Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
                  "TertiaryColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, "
                  "MarginL, MarginR, MarginV, AlphaLevel, Encoding\n")
        ssa_align = {1: 1, 2: 2, 3: 3, 7: 5, 8: 6, 9: 7, 4: 9, 5: 10, 6: 11}[st.alignment]
        out.write(f"Style: Default,{st.font_family},{st.font_size:.0f},{primary},{secondary},"
                  f"{outline_col},{back_col},{b},{it},{border_style},{outline:.1f},{st.shadow_offset:.1f},"
                  f"{ssa_align},{st.margin_l:.0f},{st.margin_r:.0f},{st.margin_v:.0f},0,1\n\n")
        out.write("[Events]\nFormat: Marked, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    else:
        out.write("[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
                  "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, "
                  "Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n")
        out.write(f"Style: Default,{st.font_family},{st.font_size:.0f},{primary},{secondary},{outline_col},"
                  f"{back_col},{b},{it},{un},0,100,100,{st.letter_spacing:.1f},0,{border_style},"
                  f"{outline:.1f},{st.shadow_offset:.1f},{st.alignment},{st.margin_l:.0f},"
                  f"{st.margin_r:.0f},{st.margin_v:.0f},1\n\n")
        out.write("[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    avail = play_x - st.margin_l - st.margin_r
    for c in cues:
        text = _ass_text(c, st)
        text = _anim_tag(st, _fit_tag(c, st, avail)) + text
        lead = "Marked=0" if ssa else "0"
        out.write(f"Dialogue: {lead},{ts_ass(c.start)},{ts_ass(c.end)},Default,,0,0,0,,{text}\n")
    return out.getvalue()


def _anim_tag(st: SubtitleStyle, fit: str) -> str:
    """Entrance animation + fit-to-frame scaling as ASS override tags."""
    pct = 100
    if fit:
        m = re.search(r"fscx(\d+)", fit)
        pct = int(m.group(1)) if m else 100
    a = st.animation
    tags = ""
    if a in ("fade", "fadepop"):
        tags += "\\fad(150,100)"
    if a in ("pop", "fadepop"):
        s0, s1 = int(pct * 0.72), int(pct * 1.06)
        tags += "\\fscx%d\\fscy%d\\t(0,110,\\fscx%d\\fscy%d)\\t(110,190,\\fscx%d\\fscy%d)" % (
            s0, s0, s1, s1, pct, pct)
        return "{" + tags + "}"
    if tags:
        return "{" + tags + "}" + fit
    return fit


def _fit_tag(c: Cue, st: SubtitleStyle, avail: float) -> str:
    """Shrink a cue whose longest single word could not fit the frame width
    (libass wraps between words, but cannot break a word)."""
    words = display_text(c.plain, st).split() or [""]
    longest = max(len(w) for w in words)
    est = longest * st.font_size * (0.62 if st.bold else 0.56) + 2 * st.outline_width
    if st.uppercase:
        est *= 1.12
    if avail > 0 and est > avail:
        pct = max(30, int(100 * avail / est))
        return "{\\fscx%d\\fscy%d}" % (pct, pct)
    return ""


def _ass_escape(s: str) -> str:
    return s.replace("\\", "\u29F5").replace("{", "(").replace("}", ")")


def _ass_text(c: Cue, st: SubtitleStyle) -> str:
    if st.karaoke and c.words_match_text():
        line_counts = [len(l.split()) for l in c.text.split("\n")]
        pieces = []
        gap = int(round((c.words[0].start - c.start) * 100))
        if gap > 0:
            pieces.append("{\\k%d}" % gap)
        breaks, acc = set(), 0
        for n in line_counts[:-1]:
            acc += n
            breaks.add(acc)
        for i, w in enumerate(c.words):
            nxt = c.words[i + 1].start if i + 1 < len(c.words) else c.end
            dur = max(1, int(round((nxt - w.start) * 100)))
            word = _txt(w.clean, st)
            if not word:
                continue
            sep = "\\N" if i in breaks else (" " if i > 0 and w.text[:1] == " " else "")
            pieces.append(f"{sep}{{\\k{dur}}}{_ass_escape(word)}")
        return "".join(pieces)
    return _ass_escape(_txt(c.text, st)).replace("\n", "\\N")


def export_sbv(cues: List[Cue], style: SubtitleStyle | None = None) -> str:
    return "\n".join(f"{ts_sbv(c.start)},{ts_sbv(c.end)}\n{_txt(c.text, style)}\n" for c in cues)


def export_ttml(cues: List[Cue], style: SubtitleStyle | None = None, lang: str = "en") -> str:
    st = style or SubtitleStyle()
    a = st.alignment
    display_align = {0: "after", 1: "center", 2: "before"}[(a - 1) // 3]
    text_align = {0: "left", 1: "center", 2: "right"}[(a - 1) % 3]
    bg = _css_rgba(st.background_color, st.background_opacity) if st.background_enabled else "transparent"
    body = []
    for c in cues:
        t = "<br/>".join(html.escape(l) for l in _txt(c.text, st).split("\n"))
        body.append(f'      <p begin="{ts_vtt(c.start)}" end="{ts_vtt(c.end)}">{t}</p>')
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<tt xmlns="http://www.w3.org/ns/ttml" xmlns:tts="http://www.w3.org/ns/ttml#styling" xml:lang="{lang or 'en'}">
  <head>
    <styling>
      <style xml:id="s1" tts:fontFamily="{html.escape(st.font_family)}" tts:fontSize="{st.font_size / REFERENCE_HEIGHT * 100 * 1.6:.0f}%"
             tts:color="{st.primary_color}" tts:backgroundColor="{bg}" tts:textAlign="{text_align}"
             tts:fontWeight="{'bold' if st.bold else 'normal'}" tts:fontStyle="{'italic' if st.italic else 'normal'}"
             tts:textOutline="{st.outline_color} {st.outline_width / 10:.1f}px"/>
    </styling>
    <layout>
      <region xml:id="r1" tts:origin="5% 5%" tts:extent="90% 90%" tts:displayAlign="{display_align}"/>
    </layout>
  </head>
  <body style="s1" region="r1">
    <div>
{chr(10).join(body)}
    </div>
  </body>
</tt>
'''


def export_lrc(cues: List[Cue], style: SubtitleStyle | None = None) -> str:
    lines = ["[re:CaptionCraft]"]
    for i, c in enumerate(cues):
        lines.append(f"[{ts_lrc(c.start)}]{_txt(c.plain, style)}")
        nxt = cues[i + 1].start if i + 1 < len(cues) else None
        if nxt is None or nxt - c.end > 1.0:
            lines.append(f"[{ts_lrc(c.end)}]")
    return "\n".join(lines) + "\n"


def export_txt(cues: List[Cue], style: SubtitleStyle | None = None) -> str:
    return "\n".join(_txt(c.plain, style) for c in cues) + "\n"


def export_txt_timed(cues: List[Cue], style: SubtitleStyle | None = None) -> str:
    return "\n".join(f"[{ts_vtt(c.start)} - {ts_vtt(c.end)}] {_txt(c.plain, style)}" for c in cues) + "\n"


def export_json(cues: List[Cue], style: SubtitleStyle | None = None) -> str:
    data = {"cues": [{"index": i + 1, "start": round(c.start, 3), "end": round(c.end, 3),
                      "text": c.text,
                      "words": [{"text": w.clean, "start": round(w.start, 3), "end": round(w.end, 3)}
                                for w in c.words]}
                     for i, c in enumerate(cues)]}
    if style:
        data["style"] = asdict(style)
    return json.dumps(data, ensure_ascii=False, indent=2)


def export_csv(cues: List[Cue], style: SubtitleStyle | None = None) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["index", "start", "end", "duration", "text"])
    for i, c in enumerate(cues, 1):
        w.writerow([i, ts_srt(c.start), ts_srt(c.end), f"{c.duration:.3f}", c.plain])
    return buf.getvalue()


# name -> (extension, description)
FORMATS: Dict[str, tuple] = {
    "SRT": (".srt", "SubRip - works everywhere (YouTube, Premiere, VLC, CapCut)"),
    "VTT": (".vtt", "WebVTT - web players / HTML5 video, keeps position & colours"),
    "ASS": (".ass", "Advanced SubStation - full styling, karaoke, best for burn-in"),
    "SSA": (".ssa", "SubStation Alpha v4 (older players)"),
    "SBV": (".sbv", "YouTube SBV"),
    "TTML": (".ttml", "TTML / DFXP - Netflix, Amazon, broadcast"),
    "LRC": (".lrc", "LRC lyrics"),
    "TXT": (".txt", "Plain transcript"),
    "TXT (timed)": (".timed.txt", "Transcript with timestamps"),
    "JSON": (".json", "JSON with word-level timings"),
    "CSV": (".csv", "Spreadsheet"),
}


def render(fmt: str, cues: List[Cue], style: SubtitleStyle, width=1920, height=1080,
           srt_styled=False, lang="en") -> str:
    if fmt == "SRT":
        return export_srt(cues, style, srt_styled)
    if fmt == "VTT":
        return export_vtt(cues, style, True, width, height)
    if fmt == "ASS":
        return export_ass(cues, style, width, height)
    if fmt == "SSA":
        return export_ass(cues, style, width, height, ssa=True)
    if fmt == "SBV":
        return export_sbv(cues, style)
    if fmt == "TTML":
        return export_ttml(cues, style, lang)
    if fmt == "LRC":
        return export_lrc(cues, style)
    if fmt == "TXT":
        return export_txt(cues, style)
    if fmt == "TXT (timed)":
        return export_txt_timed(cues, style)
    if fmt == "JSON":
        return export_json(cues, style)
    if fmt == "CSV":
        return export_csv(cues, style)
    raise ValueError(f"Unknown format {fmt}")


def write(fmt: str, path: str | Path, cues, style, width=1920, height=1080, srt_styled=False,
          lang="en", bom=False) -> Path:
    path = Path(path)
    text = render(fmt, cues, style, width, height, srt_styled, lang)
    path.write_text(text, encoding="utf-8-sig" if bom else "utf-8", newline="\n")
    return path


# ---------------------------------------------------------------- importers

_TIME_LINE = re.compile(
    r"(\d+:)?\d{1,2}:\d{2}[.,]\d{1,3}\s*-->\s*(\d+:)?\d{1,2}:\d{2}[.,]\d{1,3}")
_TAGS = re.compile(r"<[^>]+>|\{\\[^}]*\}")


def import_file(path: str | Path) -> List[Cue]:
    p = Path(path)
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    ext = p.suffix.lower()
    if ext in (".ass", ".ssa"):
        return _import_ass(text)
    if ext == ".sbv":
        return _import_sbv(text)
    if ext == ".json":
        d = json.loads(text)
        return [Cue(c["start"], c["end"], c["text"],
                    [Word((" " if i else "") + w["text"], w["start"], w["end"])
                     for i, w in enumerate(c.get("words", []))]) for c in d.get("cues", [])]
    return _import_srt_vtt(text)


def _import_srt_vtt(text: str) -> List[Cue]:
    cues = []
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n"))
    for b in blocks:
        lines = [l for l in b.split("\n")]
        for i, l in enumerate(lines):
            m = _TIME_LINE.search(l)
            if m:
                a, z = [x.strip().split(" ")[0] for x in m.group(0).split("-->")]
                body = "\n".join(_TAGS.sub("", t).strip() for t in lines[i + 1:] if t.strip())
                body = html.unescape(body)
                if body:
                    cues.append(Cue(parse_time(a), parse_time(z), body))
                break
    cues.sort(key=lambda c: c.start)
    return cues


def _import_sbv(text: str) -> List[Cue]:
    cues = []
    for b in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        lines = b.strip().split("\n")
        if len(lines) >= 2 and "," in lines[0]:
            a, z = lines[0].split(",", 1)
            try:
                cues.append(Cue(parse_time(a), parse_time(z), "\n".join(lines[1:])))
            except ValueError:
                pass
    return cues


def _import_ass(text: str) -> List[Cue]:
    cues = []
    fmt = None
    for line in text.splitlines():
        if line.startswith("Format:") and fmt is None and "Text" in line and "Start" in line:
            fmt = [f.strip() for f in line[7:].split(",")]
        elif line.startswith("Dialogue:"):
            fields_ = fmt or ["Layer", "Start", "End", "Style", "Name", "MarginL",
                              "MarginR", "MarginV", "Effect", "Text"]
            parts = line[9:].split(",", len(fields_) - 1)
            d = dict(zip(fields_, (p.strip() for p in parts)))
            body = _TAGS.sub("", d.get("Text", "")).replace("\\N", "\n").replace("\\n", "\n")
            if body.strip():
                cues.append(Cue(parse_time(d["Start"]), parse_time(d["End"]), body.strip()))
        elif line.strip().startswith("[") and "Events" in line:
            fmt = None
    cues.sort(key=lambda c: c.start)
    return cues
