"""Right-hand side panels: Generate, Style, Export."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox,
                               QFileDialog, QFontComboBox, QFormLayout, QGridLayout, QGroupBox,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QRadioButton,
                               QScrollArea, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from ..formats import FORMATS
from ..models import SegmentSettings, SubtitleStyle
from ..pipeline import (HINDI_HINGLISH, HINDI_MIXED, HINDI_NATIVE, MODE_ALIGN, MODE_AUTO, MODE_EVEN,
                        GenerateOptions)
from ..presets import (builtin_styles, delete_user_style, load_user_styles, save_user_style,
                       segment_presets)
from ..transcriber import LANGUAGES, MODELS


def _scroll(inner: QWidget) -> QScrollArea:
    for cb in inner.findChildren(QComboBox):
        cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        cb.setMinimumContentsLength(10)
    inner.setMinimumWidth(0)
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setWidget(inner)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return sa


def _spin(lo, hi, val, step=1.0, dec=1, suffix=""):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setSingleStep(step)
    s.setValue(val)
    if suffix:
        s.setSuffix(suffix)
    s.setKeyboardTracking(False)
    return s


# =================================================================== GENERATE
class GeneratePanel(QWidget):
    generateRequested = Signal()
    cancelRequested = Signal()
    resegmentRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        inner = QWidget()
        lay = QVBoxLayout(inner)

        # --- source
        g = QGroupBox("1. Where do the words come from?")
        v = QVBoxLayout(g)
        self.rb_auto = QRadioButton("Listen to the audio and write subtitles automatically")
        self.rb_align = QRadioButton("I have the script: match it to the audio timing")
        self.rb_even = QRadioButton("I have the script: no audio analysis, spread evenly")
        self.rb_auto.setChecked(True)
        for rb in (self.rb_auto, self.rb_align, self.rb_even):
            v.addWidget(rb)
            rb.toggled.connect(self._update_enabled)
        lay.addWidget(g)

        # --- speech engine
        self.g_engine = QGroupBox("2. Speech recognition")
        f = QFormLayout(self.g_engine)
        self.model = QComboBox()
        for key, desc in MODELS:
            self.model.addItem(desc, key)
        self.model.setCurrentIndex(0)
        self.model_hint = QLabel("")
        self.model_hint.setWordWrap(True)
        self.model_hint.setStyleSheet("color:#FFB020; font-size:11px")
        self.model.currentIndexChanged.connect(self._update_enabled)
        self.language = QComboBox()
        for code, name in LANGUAGES:
            self.language.addItem(name if not code else f"{name} ({code})", code)
        self.task = QComboBox()
        self.task.addItem("Same language as spoken", "transcribe")
        self.task.addItem("Translate to English", "translate")
        self.task.currentIndexChanged.connect(lambda _: self._update_enabled())
        self.device = QComboBox()
        self.device.addItem("Auto (GPU if available)", "auto")
        self.device.addItem("CPU", "cpu")
        self.device.addItem("NVIDIA GPU (CUDA)", "cuda")
        self.hindi = QComboBox()
        self.hindi.addItem("Hinglish  (Namaste doston)", HINDI_HINGLISH)
        self.hindi.addItem("Hindi + English words  (नमस्ते video)", HINDI_MIXED)
        self.hindi.addItem("Pure Hindi  (नमस्ते वीडियो)", HINDI_NATIVE)
        self.hindi.setToolTip("How Hindi speech is written. Used when Language is Hindi or Auto-detect.")
        self.language.currentIndexChanged.connect(self._update_enabled)
        self.vad = QCheckBox("Skip silence (faster)")
        self.vad.setChecked(True)
        self.recover = QCheckBox("Re-listen to parts with no subtitles  (recommended)")
        self.recover.setChecked(True)
        self.recover.setToolTip("After the first pass, any part of the video that has sound but no\n"
                                "subtitles is listened to again more carefully, so nothing is skipped.")
        self.hotwords = QLineEdit()
        self.hotwords.setPlaceholderText("e.g.  Gemini, Joshi, Dubai, Pune, Peekzi")
        self.hotwords.setToolTip("Names, brands and special words in this video, separated by commas.\n"
                                 "The speech engine listens for these and spells them correctly.")
        f.addRow("Model:", self.model)
        f.addRow("", self.model_hint)
        f.addRow("Language:", self.language)
        f.addRow("Hindi text style:", self.hindi)
        f.addRow("Output:", self.task)
        f.addRow("Device:", self.device)
        f.addRow("Names && special words:", self.hotwords)
        f.addRow(self.vad)
        f.addRow(self.recover)
        lay.addWidget(self.g_engine)

        # --- script
        self.g_script = QGroupBox("Your script")
        v = QVBoxLayout(self.g_script)
        self.script = QPlainTextEdit()
        self.script.setPlaceholderText("Paste your script here, or load a .txt / .docx / .srt file.\n\n"
                                       "Tip: put each subtitle on its own line and tick\n"
                                       "'Each script line = one subtitle'.")
        self.script.setMinimumHeight(140)
        row = QHBoxLayout()
        b = QPushButton("Load script file...")
        b.clicked.connect(self._load_script)
        self.lines_as_cues = QCheckBox("Each script line = one subtitle")
        row.addWidget(b)
        row.addWidget(self.lines_as_cues)
        row.addStretch()
        v.addWidget(self.script)
        v.addLayout(row)
        lay.addWidget(self.g_script)

        # --- segmentation
        g = QGroupBox("3. How subtitles are split")
        f = QFormLayout(g)
        self.seg_preset = QComboBox()
        self._seg_presets = segment_presets()
        self.seg_preset.addItems(list(self._seg_presets.keys()))
        self.seg_preset.currentTextChanged.connect(self._apply_seg_preset)
        self.max_chars = QSpinBox()
        self.max_chars.setRange(8, 120)
        self.max_lines = QSpinBox()
        self.max_lines.setRange(1, 4)
        self.words_per = QSpinBox()
        self.words_per.setRange(0, 12)
        self.words_per.setSpecialValueText("Auto")
        self.max_dur = _spin(0.5, 20, 6, 0.5, 1, " s")
        self.min_dur = _spin(0.1, 5, 0.8, 0.1, 2, " s")
        self.min_gap = _spin(0, 1, 0.06, 0.01, 3, " s")
        self.pause = _spin(0.1, 5, 0.7, 0.1, 2, " s")
        self.linger = _spin(0, 3, 0.4, 0.1, 2, " s")
        self.punct = QCheckBox("Break at sentence ends")
        f.addRow("Preset:", self.seg_preset)
        f.addRow("Max characters / line:", self.max_chars)
        f.addRow("Max lines:", self.max_lines)
        f.addRow("Words per subtitle:", self.words_per)
        f.addRow("Max duration:", self.max_dur)
        f.addRow("Min duration:", self.min_dur)
        f.addRow("Min gap between:", self.min_gap)
        f.addRow("New subtitle after pause:", self.pause)
        f.addRow("Stay on screen after speech:", self.linger)
        f.addRow(self.punct)
        self.btn_reseg = QPushButton("Re-split existing subtitles with these settings")
        self.btn_reseg.setToolTip("Uses the stored word timings - no need to re-run speech recognition")
        self.btn_reseg.clicked.connect(self.resegmentRequested)
        f.addRow(self.btn_reseg)
        lay.addWidget(g)
        self.set_segment(SegmentSettings())

        # --- run
        self.btn_go = QPushButton("Generate subtitles")
        self.btn_go.setObjectName("primary")
        self.btn_go.clicked.connect(self.generateRequested)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.cancelRequested)
        self.btn_cancel.setEnabled(False)
        row = QHBoxLayout()
        row.addWidget(self.btn_go, 1)
        row.addWidget(self.btn_cancel)
        lay.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.status = QLabel("Open a video to begin.")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color:#9a9cab")
        lay.addWidget(self.progress)
        lay.addWidget(self.status)
        lay.addStretch()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(_scroll(inner))
        self._update_enabled()

    def _update_enabled(self):
        self.g_engine.setEnabled(not self.rb_even.isChecked())
        self.g_script.setVisible(not self.rb_auto.isChecked())
        self.task.setEnabled(self.rb_auto.isChecked())
        self.hindi.setEnabled(self.language.currentData() in ("", "hi", "ur")
                              and self.task.currentData() != "translate")
        weak = self.model.currentData() in ("small", "base", "tiny") and \
            self.language.currentData() in ("", "hi", "ur")
        self.model_hint.setText("Small models often mishear Hindi (e.g. 'Gemini' → 'jamnayi'). "
                                "Use Large v3 Turbo for good Hindi." if weak else "")
        self.model_hint.setVisible(weak)

    def _load_script(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load script", "",
                                              "Text / documents (*.txt *.md *.docx *.srt *.vtt);;All files (*)")
        if not path:
            return
        try:
            self.script.setPlainText(read_script_file(path))
        except Exception as e:
            QMessageBox.warning(self, "Load script", str(e))

    def _apply_seg_preset(self, name):
        if name in self._seg_presets:
            self.set_segment(self._seg_presets[name])

    def set_segment(self, s: SegmentSettings):
        self.max_chars.setValue(s.max_chars_per_line)
        self.max_lines.setValue(s.max_lines)
        self.words_per.setValue(s.words_per_cue)
        self.max_dur.setValue(s.max_duration)
        self.min_dur.setValue(s.min_duration)
        self.min_gap.setValue(s.min_gap)
        self.pause.setValue(s.pause_split)
        self.linger.setValue(s.extend_to_fill)
        self.punct.setChecked(s.split_on_punctuation)

    def segment(self) -> SegmentSettings:
        return SegmentSettings(self.max_chars.value(), self.max_lines.value(), self.max_dur.value(),
                               self.min_dur.value(), self.min_gap.value(), self.pause.value(),
                               self.punct.isChecked(), self.words_per.value(), self.linger.value())

    def options(self) -> GenerateOptions:
        mode = MODE_AUTO if self.rb_auto.isChecked() else MODE_ALIGN if self.rb_align.isChecked() else MODE_EVEN
        return GenerateOptions(mode=mode, model=self.model.currentData(), language=self.language.currentData(),
                               task=self.task.currentData(), device=self.device.currentData(),
                               script=self.script.toPlainText(), lines_as_cues=self.lines_as_cues.isChecked(),
                               vad=self.vad.isChecked(), hindi_style=self.hindi.currentData(),
                               hotwords=self.hotwords.text().strip(), recover_gaps=self.recover.isChecked())

    def set_busy(self, busy: bool):
        self.btn_go.setEnabled(not busy)
        self.btn_cancel.setEnabled(busy)
        self.btn_reseg.setEnabled(not busy)
        if busy:
            self.progress.setRange(0, 0)   # busy indicator until first progress value


def read_script_file(path: str) -> str:
    p = Path(path)
    if p.suffix.lower() == ".docx":
        import zipfile
        import re
        with zipfile.ZipFile(p) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        paras = re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S)
        return "\n".join("".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", para)) for para in paras)
    if p.suffix.lower() in (".srt", ".vtt", ".ass", ".ssa", ".sbv"):
        from ..formats import import_file
        return "\n".join(c.plain for c in import_file(p))
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return p.read_text(encoding=enc)
        except UnicodeError:
            continue
    return p.read_text(encoding="latin-1")


# =================================================================== STYLE
class ColorButton(QPushButton):
    changed = Signal(str)

    def __init__(self, color="#FFFFFF", parent=None):
        super().__init__(parent)
        self.setFixedWidth(70)
        self.set_color(color)
        self.clicked.connect(self._pick)

    def set_color(self, c):
        self._c = QColor(c).name().upper()
        fg = "#000" if QColor(self._c).lightness() > 140 else "#fff"
        self.setText(self._c)
        self.setStyleSheet(f"background:{self._c}; color:{fg}; border:1px solid #555; font-size:10px;")

    def color(self):
        return self._c

    def _pick(self):
        c = QColorDialog.getColor(QColor(self._c), self, "Pick colour")
        if c.isValid():
            self.set_color(c.name())
            self.changed.emit(self._c)


class StylePanel(QWidget):
    styleChanged = Signal()
    templatePicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.style_obj = SubtitleStyle()
        self._loading = False
        inner = QWidget()
        lay = QVBoxLayout(inner)

        # templates gallery
        g = QGroupBox("Templates  -  click one to apply")
        v = QVBoxLayout(g)
        from .gallery import StyleGallery
        self.gallery = StyleGallery()
        self.gallery.picked.connect(self._apply_preset)
        v.addWidget(self.gallery)
        h = QHBoxLayout()
        self.current_lbl = QLabel("")
        self.current_lbl.setStyleSheet("color:#b9b3ff; font-weight:600")
        b_save = QPushButton("★ Save my style...")
        b_save.setToolTip("Save the current settings as your own template")
        b_save.clicked.connect(self._save_preset)
        b_del = QPushButton("Delete")
        b_del.setToolTip("Delete one of your own (★) templates")
        b_del.clicked.connect(self._delete_preset)
        h.addWidget(self.current_lbl, 1)
        h.addWidget(b_save)
        h.addWidget(b_del)
        v.addLayout(h)
        lay.addWidget(g)

        # font
        g = QGroupBox("Text")
        f = QFormLayout(g)
        self.font = QFontComboBox()
        self.size = _spin(8, 300, 54, 1, 0, " px")
        self.size.setToolTip("Size in pixels on a 1080p frame - scales with any resolution")
        row = QHBoxLayout()
        self.bold = QCheckBox("Bold")
        self.italic = QCheckBox("Italic")
        self.underline = QCheckBox("Underline")
        self.upper = QCheckBox("UPPERCASE")
        self.lower = QCheckBox("lowercase")
        for w in (self.bold, self.italic, self.underline, self.upper, self.lower):
            row.addWidget(w)
        self.upper.toggled.connect(lambda on: on and self.lower.setChecked(False))
        self.lower.toggled.connect(lambda on: on and self.upper.setChecked(False))
        self.nopunct = QCheckBox("Hide punctuation  (Doston aaj hum...)")
        self.anim = QComboBox()
        self.anim.addItem("None", "none")
        self.anim.addItem("Fade in / out", "fade")
        self.anim.addItem("Pop in", "pop")
        self.anim.addItem("Fade + pop", "fadepop")
        self.color = ColorButton()
        self.opacity = _spin(0, 1, 1, 0.05, 2)
        self.spacing = _spin(-10, 50, 0, 0.5, 1, " px")
        f.addRow("Font:", self.font)
        f.addRow("Size:", self.size)
        f.addRow(row)
        r2 = QHBoxLayout()
        r2.addWidget(self.color)
        r2.addWidget(QLabel("Opacity"))
        r2.addWidget(self.opacity)
        f.addRow("Colour:", r2)
        f.addRow("Letter spacing:", self.spacing)
        f.addRow(self.nopunct)
        f.addRow("Animation:", self.anim)
        lay.addWidget(g)

        # outline / shadow
        g = QGroupBox("Outline && shadow")
        f = QFormLayout(g)
        self.outline_color = ColorButton("#000000")
        self.outline = _spin(0, 30, 3, 0.5, 1, " px")
        r = QHBoxLayout()
        r.addWidget(self.outline_color)
        r.addWidget(self.outline)
        f.addRow("Outline:", r)
        self.shadow_color = ColorButton("#000000")
        self.shadow = _spin(0, 30, 2, 0.5, 1, " px")
        self.shadow_op = _spin(0, 1, 0.6, 0.05, 2)
        r = QHBoxLayout()
        r.addWidget(self.shadow_color)
        r.addWidget(self.shadow)
        r.addWidget(QLabel("Opacity"))
        r.addWidget(self.shadow_op)
        f.addRow("Shadow:", r)
        lay.addWidget(g)

        # background
        g = QGroupBox("Background box")
        f = QFormLayout(g)
        self.bg = QCheckBox("Show box behind text")
        self.bg_color = ColorButton("#000000")
        self.bg_op = _spin(0, 1, 0.6, 0.05, 2)
        self.bg_pad = _spin(0, 60, 10, 1, 0, " px")
        f.addRow(self.bg)
        r = QHBoxLayout()
        r.addWidget(self.bg_color)
        r.addWidget(QLabel("Opacity"))
        r.addWidget(self.bg_op)
        f.addRow("Box colour:", r)
        f.addRow("Padding:", self.bg_pad)
        lay.addWidget(g)

        # position
        g = QGroupBox("Position (or drag the subtitle on the video)")
        hl = QHBoxLayout(g)
        grid = QGridLayout()
        self.align_group = QButtonGroup(self)
        arrows = {7: "↖", 8: "↑", 9: "↗", 4: "←", 5: "●", 6: "→", 1: "↙", 2: "↓", 3: "↘"}
        for i, n in enumerate((7, 8, 9, 4, 5, 6, 1, 2, 3)):
            b = QToolButton()
            b.setText(arrows[n])
            b.setCheckable(True)
            b.setFixedSize(34, 30)
            self.align_group.addButton(b, n)
            grid.addWidget(b, i // 3, i % 3)
        hl.addLayout(grid)
        f = QFormLayout()
        self.mv = _spin(0, 3000, 70, 5, 0, " px")
        self.ml = _spin(0, 1900, 40, 5, 0, " px")
        self.mr = _spin(0, 1900, 40, 5, 0, " px")
        f.addRow("Vertical margin:", self.mv)
        f.addRow("Left margin:", self.ml)
        f.addRow("Right margin:", self.mr)
        hl.addLayout(f)
        lay.addWidget(g)

        # karaoke
        g = QGroupBox("Word highlight (karaoke / reels)")
        f = QFormLayout(g)
        self.karaoke = QCheckBox("Highlight each word as it is spoken")
        self.hl_color = ColorButton("#FFD400")
        f.addRow(self.karaoke)
        f.addRow("Highlight colour:", self.hl_color)
        note = QLabel("Exported to ASS and burned-in video. SRT/VTT can't carry per-word colour.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#8a8d9a; font-size:11px")
        f.addRow(note)
        lay.addWidget(g)
        lay.addStretch()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(_scroll(inner))

        # wiring
        for w in (self.size, self.opacity, self.spacing, self.outline, self.shadow, self.shadow_op,
                  self.bg_op, self.bg_pad, self.mv, self.ml, self.mr):
            w.valueChanged.connect(self._changed)
        for w in (self.bold, self.italic, self.underline, self.upper, self.lower, self.nopunct,
                  self.bg, self.karaoke):
            w.toggled.connect(self._changed)
        self.anim.currentIndexChanged.connect(self._changed)
        for w in (self.color, self.outline_color, self.shadow_color, self.bg_color, self.hl_color):
            w.changed.connect(self._changed)
        self.font.currentFontChanged.connect(self._changed)
        self.align_group.idClicked.connect(self._changed)
        self._reload_presets()
        self.set_style(self.style_obj)

    # ------------------------------------------------------------------
    def _reload_presets(self, select=None):
        self._presets = {}
        for k, v in load_user_styles().items():       # your own templates first
            self._presets["♥ " + k] = v
        self._presets.update(builtin_styles())
        self.gallery.set_styles(self._presets, select or self.style_obj.name)

    def set_preview_background(self, img):
        self.gallery.set_background(img)

    def _apply_preset(self, name):
        st = self._presets.get(name)
        if st:
            st = st.copy()
            st.name = name
            self.set_style(st)
            self._changed()
            self.templatePicked.emit()

    def _save_preset(self):
        name, ok = QInputDialog.getText(self, "Save style preset", "Preset name:")
        if ok and name.strip():
            st = self.style().copy()
            st.name = name.strip()
            save_user_style(st)
            self._reload_presets("♥ " + st.name)

    def _delete_preset(self):
        it = self.gallery.currentItem()
        name = it.data(Qt.UserRole) if it else ""
        if not name.startswith("♥ "):
            QMessageBox.information(self, "Delete template", "Select one of your own (♥) templates to delete.\n"
                                    "Built-in templates can't be deleted.")
            return
        delete_user_style(name[2:])
        self._reload_presets()

    def set_style(self, st: SubtitleStyle):
        self._loading = True
        self.style_obj = st
        self.font.setCurrentFont(QFont(st.font_family))
        self._loaded_combo_family = self.font.currentFont().family()   # may differ if font not installed
        self.size.setValue(st.font_size)
        self.bold.setChecked(st.bold)
        self.italic.setChecked(st.italic)
        self.underline.setChecked(st.underline)
        self.upper.setChecked(st.uppercase)
        self.lower.setChecked(st.lowercase)
        self.nopunct.setChecked(st.hide_punctuation)
        i = self.anim.findData(st.animation)
        self.anim.setCurrentIndex(i if i >= 0 else 0)
        self.current_lbl.setText(f"Current: {st.name}")
        if hasattr(self, "_presets"):
            self.gallery.select_name(st.name)
        self.color.set_color(st.primary_color)
        self.opacity.setValue(st.text_opacity)
        self.spacing.setValue(st.letter_spacing)
        self.outline_color.set_color(st.outline_color)
        self.outline.setValue(st.outline_width)
        self.shadow_color.set_color(st.shadow_color)
        self.shadow.setValue(st.shadow_offset)
        self.shadow_op.setValue(st.shadow_opacity)
        self.bg.setChecked(st.background_enabled)
        self.bg_color.set_color(st.background_color)
        self.bg_op.setValue(st.background_opacity)
        self.bg_pad.setValue(st.background_padding)
        b = self.align_group.button(st.alignment)
        if b:
            b.setChecked(True)
        self.mv.setValue(st.margin_v)
        self.ml.setValue(st.margin_l)
        self.mr.setValue(st.margin_r)
        self.karaoke.setChecked(st.karaoke)
        self.hl_color.set_color(st.highlight_color)
        self._loading = False

    def refresh_from_style(self):
        """Called after the style object was changed elsewhere (dragging on video)."""
        self.set_style(self.style_obj)

    def _changed(self, *_):
        if self._loading:
            return
        st = self.style_obj
        fam = self.font.currentFont().family()
        if fam != getattr(self, "_loaded_combo_family", None):
            st.font_family = fam            # only when the user actually picked another font
        st.font_size = self.size.value()
        st.bold, st.italic = self.bold.isChecked(), self.italic.isChecked()
        st.underline, st.uppercase = self.underline.isChecked(), self.upper.isChecked()
        st.lowercase, st.hide_punctuation = self.lower.isChecked(), self.nopunct.isChecked()
        st.animation = self.anim.currentData() or "none"
        base = self._presets.get(st.name) if hasattr(self, "_presets") else None
        if base is not None and not _same_style(base, st):
            if not st.name.endswith("(edited)"):
                st.name = f"{st.name} (edited)"
            self.gallery.clearSelection()
        self.current_lbl.setText(f"Current: {st.name}")
        st.primary_color, st.text_opacity = self.color.color(), self.opacity.value()
        st.letter_spacing = self.spacing.value()
        st.outline_color, st.outline_width = self.outline_color.color(), self.outline.value()
        st.shadow_color, st.shadow_offset = self.shadow_color.color(), self.shadow.value()
        st.shadow_opacity = self.shadow_op.value()
        st.background_enabled = self.bg.isChecked()
        st.background_color, st.background_opacity = self.bg_color.color(), self.bg_op.value()
        st.background_padding = self.bg_pad.value()
        st.alignment = self.align_group.checkedId() if self.align_group.checkedId() > 0 else 2
        st.margin_v, st.margin_l, st.margin_r = self.mv.value(), self.ml.value(), self.mr.value()
        st.karaoke, st.highlight_color = self.karaoke.isChecked(), self.hl_color.color()
        self.styleChanged.emit()

    def style(self) -> SubtitleStyle:
        return self.style_obj


def _same_style(a: SubtitleStyle, b: SubtitleStyle) -> bool:
    from dataclasses import asdict
    da, db = asdict(a), asdict(b)
    da.pop("name", None)
    db.pop("name", None)
    return da == db


# =================================================================== EXPORT
class ExportPanel(QWidget):
    exportRequested = Signal()
    burnRequested = Signal()
    burnCancel = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        inner = QWidget()
        lay = QVBoxLayout(inner)

        g = QGroupBox("Subtitle files")
        v = QVBoxLayout(g)
        self.checks = {}
        for name, (ext, desc) in FORMATS.items():
            cb = QCheckBox(f"{name}  ({ext})")
            cb.setToolTip(desc)
            cb.setChecked(name in ("SRT", "ASS"))
            self.checks[name] = cb
            d = QLabel(desc)
            d.setStyleSheet("color:#8a8d9a; font-size:11px; margin-left:22px")
            v.addWidget(cb)
            v.addWidget(d)
        lay.addWidget(g)

        g = QGroupBox("Options")
        f = QFormLayout(g)
        self.srt_styled = QCheckBox("Add basic style tags to SRT (colour, bold, position)")
        self.bom = QCheckBox("UTF-8 with BOM (older Windows players / Premiere)")
        f.addRow(self.srt_styled)
        f.addRow(self.bom)
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("Same folder as the video")
        b = QPushButton("Browse...")
        b.clicked.connect(self._browse)
        r = QHBoxLayout()
        r.addWidget(self.folder)
        r.addWidget(b)
        f.addRow("Save to:", r)
        self.basename = QLineEdit()
        self.basename.setPlaceholderText("Video file name")
        f.addRow("File name:", self.basename)
        lay.addWidget(g)

        self.btn_export = QPushButton("Export subtitle files")
        self.btn_export.setObjectName("primary")
        self.btn_export.clicked.connect(self.exportRequested)
        lay.addWidget(self.btn_export)

        g = QGroupBox("Burn subtitles into the video (hard subs)")
        f = QFormLayout(g)
        self.crf = QSpinBox()
        self.crf.setRange(0, 40)
        self.crf.setValue(18)
        self.crf.setToolTip("Lower = better quality, bigger file. 18 is visually lossless.")
        self.preset = QComboBox()
        self.preset.addItems(["ultrafast", "veryfast", "faster", "fast", "medium", "slow"])
        self.preset.setCurrentText("veryfast")
        self.fonts = QLineEdit()
        self.fonts.setPlaceholderText("Optional folder with custom .ttf/.otf fonts")
        bf = QPushButton("...")
        bf.setFixedWidth(32)
        bf.clicked.connect(self._browse_fonts)
        r = QHBoxLayout()
        r.addWidget(self.fonts)
        r.addWidget(bf)
        f.addRow("Quality (CRF):", self.crf)
        f.addRow("Speed:", self.preset)
        f.addRow("Fonts folder:", r)
        r = QHBoxLayout()
        self.btn_burn = QPushButton("Burn into new MP4...")
        self.btn_burn.clicked.connect(self.burnRequested)
        self.btn_burn_cancel = QPushButton("Cancel")
        self.btn_burn_cancel.setEnabled(False)
        self.btn_burn_cancel.clicked.connect(self.burnCancel)
        r.addWidget(self.btn_burn, 1)
        r.addWidget(self.btn_burn_cancel)
        f.addRow(r)
        self.burn_progress = QProgressBar()
        self.burn_progress.setRange(0, 1000)
        f.addRow(self.burn_progress)
        lay.addWidget(g)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color:#9a9cab")
        lay.addWidget(self.status)
        lay.addStretch()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(_scroll(inner))

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Export folder", self.folder.text())
        if d:
            self.folder.setText(d)

    def _browse_fonts(self):
        d = QFileDialog.getExistingDirectory(self, "Fonts folder", self.fonts.text())
        if d:
            self.fonts.setText(d)

    def selected_formats(self):
        return [k for k, cb in self.checks.items() if cb.isChecked()]
