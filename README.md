<p align="center"><img src="assets/icon.png" width="110"></p>
<h1 align="center">CaptionCraft <sup><img src="https://img.shields.io/badge/BETA-FFB020?style=flat-square" alt="beta"></sup></h1>
<p align="center">Turn any video into perfect subtitles - automatically, or from your own script.</p>

<p align="center">
  <a href="https://github.com/PixelMonkLab/CaptionCraft/releases/latest/download/CaptionCraft-macOS-AppleSilicon.zip"><img src="https://img.shields.io/badge/Download%20for-macOS-000000?style=for-the-badge&logo=apple&logoColor=white" height="46"></a>
  &nbsp;
  <a href="https://github.com/PixelMonkLab/CaptionCraft/releases/latest/download/CaptionCraft-Windows.zip"><img src="https://img.shields.io/badge/Download%20for-Windows-0078D6?style=for-the-badge&logo=windows&logoColor=white" height="46"></a>
</p>
<p align="center"><a href="https://github.com/PixelMonkLab/CaptionCraft/releases/latest">All downloads & release notes</a> · <a href="https://github.com/PixelMonkLab/CaptionCraft/issues/new">Report a problem</a></p>

> **⚠️ Beta:** CaptionCraft is in beta. Most things work, but you may run into bugs. Please [report them](https://github.com/PixelMonkLab/CaptionCraft/issues/new) so they can be fixed.

---

A native desktop app (Windows, macOS, Linux) that turns any video into subtitle files.

* **Auto subtitles:** the app listens to the audio and writes the subtitles itself, with timing for every word. It runs fully offline.
* **Script alignment:** you paste your script and the app matches every word to when it is spoken. The text stays exactly as you wrote it and only the timing comes from the audio.
* **Batch:** subtitle many videos at once, each with its own script (matched by file name) - 🗂 Batch button.
* **Template gallery:** 20 ready-made looks shown as live preview cards on your own video, with *★ CaptionCraft Standard* as the default. You can also save your own.
* **Hinglish done right:** Hindi speech written the way people actually type it (*"Doston, phone scroll karte hue aisi animated reels toh aapne bahut dekhi hongi"*), with English words detected and kept in English.
* **Full styling with a live preview:** font, size, colours, outline, shadow, background box, 9 positions, margins, uppercase, and karaoke word highlight for Reels and Shorts. You can also drag the subtitle up and down on the video.
* **Export to 11 formats:** SRT, VTT, ASS, SSA, SBV, TTML/DFXP, LRC, TXT, timed TXT, JSON (with word timings) and CSV.
* **Burn-in:** renders a new MP4 with the subtitles drawn on the video, using the same styling you see in the preview.

![screenshot](assets/screenshot.png)

---

## 1. Install & run

### Easiest: download the app
Click a **Download** button at the top of this page.
* **macOS:** unzip, drag **CaptionCraft.app** into Applications, then **right-click → Open** the first time (the app isn't signed by Apple).
* **Windows:** unzip, then run **CaptionCraft.exe**. If SmartScreen appears: *More info → Run anyway*.

### Or run from the source code (gets the in-app updates)

You need **Python 3.10 or newer** (https://www.python.org/downloads/). On Windows, tick *"Add Python to PATH"* during install.

| System | How to start |
|---|---|
| **Windows** | Double-click **`run_windows.bat`** |
| **macOS** | Double-click **`CaptionCraft.command`** (first time: right-click → Open) |
| **Linux** | Run `./run_mac_linux.sh` in a terminal |

On the first launch the app creates a private environment and installs everything it needs (PySide6, faster-whisper, FFmpeg). This takes a few minutes. Later launches are instant. **FFmpeg is bundled, so you don't need to install it.**

The first time you generate subtitles, the speech model you chose is downloaded once (for example *Small* is about 480 MB). After that, everything runs offline.

### Make a real `.exe` / `.app` (no Python needed on other PCs)
* Windows: double-click **`build_windows.bat`**. The result is `dist\CaptionCraft\CaptionCraft.exe`. Zip the whole `dist\CaptionCraft` folder to share it.
* macOS / Linux: `./build_mac_linux.sh`. The result goes to `dist/`.

---

### Updating
Click **⟳ Check for updates** at the top right of the app, or use *Help > Check for updates*. CaptionCraft also checks by itself every time it starts. When you run from source, the update installs itself in one click and the app restarts. The downloaded app opens the download page for the new version instead.

### Publishing a new version (for maintainers)
1. Raise `__version__` in `captioncraft/__init__.py` (betas: `1.0.0-beta.2`, `1.0.0-beta.3`...; final: `1.0.0`) and add a section to `CHANGELOG.md`.
2. Push to `main`. Copies run from source will see the update.
3. Tag the release, for example `git tag v1.0.0-beta.2 && git push origin v1.0.0-beta.2` (or create the release on GitHub's Releases page). Use `v1.0.0` for the first non-beta. GitHub Actions builds the Mac and Windows apps and attaches them to a new Release, so the Download buttons always point to the latest build.

## 2. How to use it

1. **Open a video:** drag it onto the preview, or use *File > Open* (Ctrl+O). The waveform appears on the timeline.
2. **Generate tab**
   * Choose where the words come from:
     * *Listen to the audio…*: fully automatic.
     * *I have the script: match it to the audio timing*: paste your script or load a `.txt`/`.docx`/`.srt` file. Tick **"Each script line = one subtitle"** if you already split the script the way you want it on screen.
     * *I have the script: no audio analysis*: spreads the script evenly over the video. Use it for videos with music only and no speech.
   * Pick the **model** (bigger is more accurate but slower) and the **language** (Auto works, but choosing *Hindi* or *English* is more reliable). *Translate to English* gives English subtitles for speech in any language.
   * Choose how subtitles are split: max characters per line, number of lines, max duration, or a preset such as **Reels: 1 word / 3 words**.
   * Click **Generate subtitles**.
   * You can change the split settings later and click **Re-split existing subtitles**. This reuses the word timings, so it's instant.
3. **Review & fix** in the list and on the timeline:
   * Double-click a time or text cell to edit it. In the text editor, Enter makes a new line.
   * Drag the edges of a block on the timeline to retime it. Alt+drag moves the whole block. Ctrl+wheel zooms.
   * Use **Split**, **Merge**, **Add**, **Delete**, **Start/End = playhead**, **Shift all** (to fix a sync offset), and **Find & replace**. Undo and redo are unlimited.
   * The CPS column turns red when a subtitle is too fast to read.
4. **Style tab:** pick a preset or design your own and **Save as…**. Sizes are set on a 1080p reference frame, so a style looks the same on 720p, 4K and vertical videos.
5. **Export tab:** tick the formats you want and click **Export subtitle files**. You can also click **Burn into new MP4…** for a video with the subtitles drawn on it.
6. **Save your project** (Ctrl+S, saved as `.captioncraft`) to keep working later.

### Which format should I use?
| Need | Use |
|---|---|
| YouTube, Premiere, DaVinci, CapCut, VLC, any player | **SRT** |
| Keep the exact styling and the karaoke word highlight | **ASS**, or *Burn into MP4* |
| A website or HTML5 player | **VTT** |
| Netflix, Amazon or broadcast deliverables | **TTML** |
| Your own scripts or tools | **JSON** (includes the timing of every word) |

---

## 3. Command line / batch (fully automatic)

```bash
# SRT + ASS next to the video
python main.py --cli video.mp4

# Hindi video + your script, Reels style, burn into a new MP4
python main.py --cli video.mp4 --script script.txt --language hi \
    --split "Reels: 3 words" --style "Reels bold karaoke" --burn

# A whole folder, several formats, best model
python main.py --cli "D:/videos/*.mp4" --formats srt,vtt,ass,json --model large-v3-turbo
```
Run `python main.py --cli --help` for all options.

---

## 4. Speed tips
* With an **NVIDIA GPU**, *Device: Auto* uses it automatically and runs 5–20× faster. This needs the CUDA 12 and cuDNN 9 runtime. If the GPU can't be used, the app falls back to the CPU.
* On the CPU, *Small* or *Large v3 Turbo* gives the best balance of speed and accuracy. *Tiny* and *Base* are for quick drafts.
* Downloaded models are stored in *Help > Open models folder*. Set the `CAPTIONCRAFT_MODELS` environment variable to keep them somewhere else.

## 5. Troubleshooting
* **"Missing component":** delete the `.venv` folder and run the launcher again.
* **A font in the burned video looks different:** the font must be installed on your system, or put its `.ttf` file in a folder and choose that folder under *Export > Fonts folder*.
* **The video preview is black, but generating and exporting still work:** your system lacks a codec for preview playback. Re-encode the video, or ignore it.
* **Subtitles are consistently early or late:** use *Shift all…* with the offset in milliseconds.

---

## 6. Project layout
```
main.py                 launcher (GUI, or --cli)
captioncraft/
  models.py             Word / Cue / Style / Project data + .captioncraft save/load
  transcriber.py        faster-whisper speech-to-text with word timestamps
  aligner.py            script-to-audio alignment (sequence matching + interpolation)
  segmenter.py          smart splitting into subtitles, line balancing, timing rules
  formats.py            export (11 formats) + import (SRT/VTT/ASS/SSA/SBV/JSON)
  media.py              FFmpeg: probe, audio extraction, burn-in (libass)
  pipeline.py           generate() used by both the GUI and the CLI
  presets.py            built-in and user style/split presets
  cli.py                command line / batch mode
  gui/                  Qt (PySide6) interface: preview, timeline, table, panels
```
