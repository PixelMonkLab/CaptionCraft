# Changelog

## v1.0.0-beta.7
- **Real native apps** for macOS (.dmg / .app), Windows (.exe) and Linux - no Python, no .command file.
  Fixed: the previously released app **crashed on start** (a broken packaging component); every build
  is now automatically started and tested before it is published.
- macOS: "Open With → CaptionCraft" / dropping a video on the Dock icon opens it
- Fixed: "Hide punctuation" removed the brackets of [Speaker] labels
- Smaller app (unused libraries removed from the build)

## v1.0.0-beta.6
- New: **Batch** (🗂 Batch button, Ctrl+B, or drop several videos at once) - subtitle many videos in one go.
  Each video can have its own script; scripts are matched to videos by file name automatically
  (EP02_Final.mp4 ↔ EP02_script.txt), or set / paste one per row. Saves subtitle files, a project per
  video (double-click to open and fix) and optionally a burned-in MP4.
- Fixed: **sound played on the speakers even when headphones were selected** - the app now follows the
  Mac's selected output live, and there is an output picker next to the volume slider.

## v1.0.0-beta.5
- Fixed: **script mode skipped the start** and squeezed the first lines into a split second. The script was
  given to the speech engine as a hint, which makes Whisper skip audio it thinks it already "knows".
  Now only names/English words from the script are used as hints, and words are matched fuzzily
  (sound-alike), so mis-heard words still line up. Unheard words are placed only where there is sound.
- Fixed: **parts of the video with no subtitles** in audio mode. Gentler silence filter, low-confidence
  Hindi is no longer thrown away, and a new second pass re-listens to any part that has sound but no
  subtitles (with checks so music does not become fake text).
- Better Hindi: **Large v3 Turbo** is now the default model (Small often mishears Hindi), Urdu-detected
  speech is treated as Hindi, new **Names & special words** box (e.g. Gemini, Joshi, Dubai).
- Hinglish: fixed "इन" becoming "login", जाएँगे spellings, common mishearings (esa→aisa, cheej→cheez,
  jamnayi→Gemini), more English words (agent, skill, budget, visa, booking...)
- Warning when part of your script is not spoken in the video (wrong script?)
- Vertical videos: keeps natural phrase length and slightly reduces the font instead of chopping lines
- UI: header no longer has Generate/Export buttons above the tabs (no more mis-clicks); numbered step
  tabs; Update button + BETA badge now visible on Mac; nothing is cut off on the right
- Fixed: Space after clicking a button re-pressed that button (now always play/pause);
  Shift all / Find & replace could apply twice; typing in the list replaced a subtitle by accident;
  waveform of a previous video could appear

## v1.0.0-beta.4
- New: **Template gallery** in the Style tab - 20 templates shown as live preview cards on your own video
  (YouTube box, Netflix, Reels karaoke, Hormozi pop, MrBeast bold, Neon glow, Kids comic, News, Podcast...)
- New default template **★ CaptionCraft Standard** - one line, natural phrase breaks, 80 ms gaps
  (modelled on a hand-made broadcast SRT; reproduces 85% of its line breaks)
- Much better **Hinglish**: yeh / woh / toh / nahi / mein / hain, long vowels (nishaan, sawaal, dobaara),
  kehte / pehle, taraf, chaliye, achchhi... 100% word match on the benchmark episode
- More English words detected in Hindi speech (characters, twist, Gemini, prompt, relatable, scroll...)
- New: smarter line splitting - breaks after commas and verbs, never inside "quotes", never after "ek/sabse/apna"
- New: **animations** (fade, pop, fade + pop), **hide punctuation**, **lowercase**
- New: **My word fixes** (Tools menu) - your own spellings, applied automatically every time
- New: **Speaker labels** - mark lines as [Mummy], [Dadi]... (🗣 Speaker button, Ctrl+L)
- New look: header bar with Open / Generate / Export / Burn, drop zone, icon tabs
- Default language is now Hindi with Hinglish output

## v1.0.0-beta.3
- New: **Hinglish** subtitles - Hindi speech written in English letters ("Namaste doston, aaj hum...")
- New: **English words are detected** in Hindi speech and written in proper English (video, subscribe,
  YouTube, iPhone...) - in both Hinglish and Hindi-script styles
- New: Hindi script with English words kept in English ("नमस्ते दोस्तों, आज हम video से...")
- New: your script can be in Hinglish, Hindi or English - it still matches Hindi speech
- New: **vertical / horizontal video is detected automatically** - subtitle size, line length and
  position adapt (Reels/Shorts: placed above the app buttons)
- New: subtitles **always stay inside the frame** - long lines wrap, very long words shrink to fit

## v1.0.0-beta.2
- Fixed: "open() got an unexpected keyword argument 'metadata_errors'" when generating subtitles

## v1.0.0-beta.1
First public **beta** of CaptionCraft. Things may still break: please report problems via *Help > Report a problem* or the GitHub Issues tab.

- Auto subtitles from the audio (offline speech recognition, word-level timing, 35+ languages incl. Hindi)
- Use your own script: matched to the audio timing automatically
- Live styled preview: fonts, colours, outline, shadow, box, 9 positions, drag to move, karaoke word highlight
- Waveform timeline and subtitle editor (split, merge, shift, find & replace, undo)
- Export: SRT, VTT, ASS, SSA, SBV, TTML, LRC, TXT, JSON, CSV, and burn-in to MP4
- In-app **Update** button (top right) and automatic update check
- macOS: double-click `CaptionCraft.command`; downloads its own Python if needed
