# Changelog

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
