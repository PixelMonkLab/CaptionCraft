"""CaptionCraft main window."""
from __future__ import annotations

import copy
import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer, QVideoSink
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QMainWindow, QMessageBox, QPushButton, QSlider, QSplitter,
                               QStatusBar, QTabWidget, QVBoxLayout, QWidget, QPlainTextEdit,
                               QLineEdit, QAbstractSpinBox)

from .. import APP_NAME, IS_BETA, __version__
from .. import formats
from ..media import probe
from ..models import Cue, Project, Word, cue_at, orientation, play_res
from ..segmenter import fix_timing, segment_words, resegment_cue_texts
from .cue_table import CueTable
from .panels import ExportPanel, GeneratePanel, StylePanel
from .video_canvas import Timeline, VideoCanvas
from .workers import (BurnWorker, GenerateWorker, UpdateApplyWorker, UpdateCheckWorker,
                      WaveformWorker)

VIDEO_FILTER = "Media (*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.wmv *.flv *.mts *.m2ts *.ts *.mp3 *.wav *.m4a *.aac *.flac *.ogg);;All files (*)"
SUB_FILTER = "Subtitles (*.srt *.vtt *.ass *.ssa *.sbv *.json);;All files (*)"
PROJECT_FILTER = "CaptionCraft project (*.captioncraft)"


def fmt_time(t: float) -> str:
    t = max(0.0, t)
    m, s = divmod(t, 60)
    h, m = divmod(int(m), 60)
    return f"{h:d}:{m:02d}:{s:05.2f}" if h else f"{m:02d}:{s:05.2f}"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {'Beta ' if IS_BETA else ''}- Subtitle Studio")
        self.resize(1440, 900)
        self.settings = QSettings("CaptionCraft", "CaptionCraft")
        self.project = Project()
        self.project_path: str | None = None
        self.dirty = False
        self.undo_stack: list = []
        self.redo_stack: list = []
        self.gen_worker = None
        self.burn_worker = None
        self.wave_worker = None

        # ---------- media
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.sink = QVideoSink(self)
        self.player.setVideoSink(self.sink)

        # ---------- widgets
        self.canvas = VideoCanvas()
        self.sink.videoFrameChanged.connect(self.canvas.on_frame)
        self._thumb_bg_pending = False
        self.sink.videoFrameChanged.connect(self._maybe_thumb_bg)
        self.timeline = Timeline()
        self.table = CueTable()
        self.gen_panel = GeneratePanel()
        self.style_panel = StylePanel()
        self.export_panel = ExportPanel()
        self.canvas.style = self.style_panel.style()
        self.project.style = self.style_panel.style()

        # transport
        self.btn_play = QPushButton("▶  Play")
        self.btn_play.setFixedWidth(90)
        self.btn_back = QPushButton("⏪ 5s")
        self.btn_fwd = QPushButton("5s ⏩")
        self.btn_prev = QPushButton("⏮ Prev")
        self.btn_next = QPushButton("Next ⏭")
        self.time_lbl = QLabel("00:00.00 / 00:00.00")
        self.time_lbl.setStyleSheet("font-family: Consolas, Menlo, monospace; font-size: 13px;")
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 0)
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setValue(80)
        self.vol.setFixedWidth(90)
        self.speed = QComboBox()
        for r in ("0.5x", "0.75x", "1x", "1.25x", "1.5x", "2x"):
            self.speed.addItem(r, float(r[:-1]))
        self.speed.setCurrentText("1x")
        # audio output: follow the system's selected output (headphones etc.) or a chosen device
        self.media_devices = QMediaDevices(self)
        self.out_combo = QComboBox()
        self.out_combo.setToolTip("Where the sound plays. 'System output' follows your Mac's\n"
                                  "current choice (e.g. headphones) automatically.")
        self.out_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.out_combo.setMinimumContentsLength(12)
        self._fill_outputs()
        self.media_devices.audioOutputsChanged.connect(self._on_outputs_changed)
        self.out_combo.activated.connect(lambda _: self._apply_output())
        trans = QHBoxLayout()
        for w in (self.btn_play, self.btn_back, self.btn_fwd, self.btn_prev, self.btn_next):
            trans.addWidget(w)
        trans.addWidget(self.time_lbl)
        trans.addWidget(self.slider, 1)
        trans.addWidget(QLabel("🔊"))
        trans.addWidget(self.vol)
        trans.addWidget(self.out_combo)
        trans.addWidget(self.speed)

        # cue edit toolbar
        edit_bar = QHBoxLayout()
        self.edit_buttons = {}
        for key, label, tip in [
            ("add", "+ Add", "Add a subtitle at the playhead (Ctrl+N)"),
            ("del", "Delete", "Delete selected subtitles (Del)"),
            ("split", "Split", "Split the subtitle under the playhead at the playhead (Ctrl+K)"),
            ("merge", "Merge", "Merge selected subtitles (Ctrl+M)"),
            ("setstart", "Start = playhead", "Set start of current/selected subtitle to playhead (Ctrl+[)"),
            ("setend", "End = playhead", "Set end of current/selected subtitle to playhead (Ctrl+])"),
            ("shift", "Shift all...", "Move all (or selected) subtitles earlier/later"),
            ("find", "Find && replace...", "Replace text in all subtitles"),
            ("speaker", "🗣 Speaker...", "Add a speaker label like [Mummy] to the selected subtitles"),
        ]:
            b = QPushButton(label)
            b.setToolTip(tip)
            self.edit_buttons[key] = b
            edit_bar.addWidget(b)
        edit_bar.addStretch()
        self.count_lbl = QLabel("0 subtitles")
        self.count_lbl.setStyleSheet("color:#9a9cab")
        edit_bar.addWidget(self.count_lbl)

        left = QSplitter(Qt.Vertical)
        top = QWidget()
        tl = QVBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.canvas, 1)
        tl.addLayout(trans)
        tl.addWidget(self.timeline)
        bottom = QWidget()
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.addLayout(edit_bar)
        bl.addWidget(self.table)
        left.addWidget(top)
        left.addWidget(bottom)
        left.setSizes([560, 300])

        self.tabs = QTabWidget()
        self.tabs.addTab(self.gen_panel, "1 · Generate")
        self.tabs.addTab(self.style_panel, "2 · Style")
        self.tabs.addTab(self.export_panel, "3 · Export")
        self.tabs.setDocumentMode(False)
        self.tabs.tabBar().setExpanding(True)
        self.tabs.setStyleSheet("""
            QTabWidget::pane { margin-top: 2px; }
            QTabBar::tab { min-height: 30px; font-weight: 600; padding: 6px 10px; }
            QTabBar::tab:selected { background: #7C5CFF; color: white; border-color: #7C5CFF; }
        """)
        self.tabs.setMinimumWidth(460)

        main = QSplitter(Qt.Horizontal)
        main.addWidget(left)
        main.addWidget(self.tabs)
        main.setSizes([940, 500])
        main.setStretchFactor(0, 1)
        central = QWidget()
        cl = QVBoxLayout(central)
        cl.setContentsMargins(8, 6, 8, 4)
        cl.setSpacing(10)
        cl.addWidget(self._build_header())
        cl.addWidget(main, 1)
        self.setCentralWidget(central)
        self.setStatusBar(QStatusBar())

        self._build_menu()
        self._connect()
        self._restore_settings()

        self._latest = None
        self.upd_check = None
        self.upd_apply = None
        QTimer.singleShot(3000, lambda: self.check_updates(silent=True))

        QApplication.instance().installEventFilter(self)

        self.out_timer = QTimer(self)          # follow system output changes (e.g. headphones selected)
        self.out_timer.setInterval(1500)
        self.out_timer.timeout.connect(lambda: self.out_combo.currentData() is None and self._apply_output())
        self.out_timer.start()

        self.tick = QTimer(self)
        self.tick.setInterval(33)
        self.tick.timeout.connect(self._on_tick)
        self.tick.start()

    # ================================================================ header
    def _build_header(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("header")
        bar.setStyleSheet("""
            #header { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #241f45, stop:1 #1b1c22);
                      border: 1px solid #2e3039; border-radius: 10px; }
            #header QPushButton { padding: 7px 14px; font-weight: 600; border-radius: 7px; }
            #logo { font-size: 18px; font-weight: 800; color: white; }
            #tag { color: #9a9cab; }
        """)
        h = QHBoxLayout(bar)
        h.setContentsMargins(12, 8, 12, 8)
        from pathlib import Path as _P
        icon_path = _P(__file__).resolve().parents[2] / "assets" / "icon.png"
        if icon_path.exists():
            from PySide6.QtGui import QPixmap
            ic = QLabel()
            ic.setPixmap(QPixmap(str(icon_path)).scaled(30, 30, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            h.addWidget(ic)
        logo = QLabel("CaptionCraft")
        logo.setObjectName("logo")
        h.addWidget(logo)
        h.addSpacing(16)
        open_btn = QPushButton("📂  Open video")
        open_btn.setObjectName("primary")
        open_btn.setToolTip("Open a video or audio file (Ctrl+O). You can also drag it onto the preview.")
        open_btn.clicked.connect(self.open_video_dialog)
        h.addWidget(open_btn)
        save_btn = QPushButton("💾  Save project")
        save_btn.setToolTip("Save everything (subtitles, style, settings) to continue later (Ctrl+S)")
        save_btn.clicked.connect(lambda: self.save_project())
        h.addWidget(save_btn)
        batch_btn = QPushButton("🗂  Batch")
        batch_btn.setToolTip("Subtitle many videos at once, each with its own script (Ctrl+B)")
        batch_btn.clicked.connect(lambda: self.open_batch())
        h.addWidget(batch_btn)
        h.addSpacing(16)
        self.file_lbl = QLabel("No video yet - open or drop one to start")
        self.file_lbl.setObjectName("tag")
        h.addWidget(self.file_lbl, 1)
        if IS_BETA:
            beta = QLabel(f"BETA · v{__version__}")
            beta.setToolTip("This is a beta version - some things may not work perfectly yet.\n"
                            "Please report problems: Help > Report a problem.")
            beta.setStyleSheet("background:#FFB020; color:#1b1c22; font-weight:700; "
                               "border-radius:5px; padding:3px 8px; font-size:11px;")
            h.addWidget(beta)
        self.btn_update = QPushButton("⟳  Check for updates")
        self.btn_update.setToolTip(f"You have version {__version__}. Click to get the latest from GitHub.")
        self.btn_update.clicked.connect(self.update_clicked)
        h.addWidget(self.btn_update)
        return bar

    # ================================================================ menu
    def _build_menu(self):
        mb = self.menuBar()
        m = mb.addMenu("&File")
        self._act(m, "Open video / audio...", self.open_video_dialog, QKeySequence.Open)
        self._act(m, "Import subtitle file...", self.import_subs_dialog, "Ctrl+I")
        self._act(m, "Batch: many videos at once...", lambda: self.open_batch(), "Ctrl+B")
        m.addSeparator()
        self._act(m, "Open project...", self.open_project_dialog, "Ctrl+Shift+O")
        self._act(m, "Save project", self.save_project, QKeySequence.Save)
        self._act(m, "Save project as...", lambda: self.save_project(True), QKeySequence.SaveAs)
        m.addSeparator()
        self._act(m, "Export subtitles", self.export_files, "Ctrl+E")
        self._act(m, "Quick export as...", self.quick_export, "Ctrl+Shift+E")
        m.addSeparator()
        self._act(m, "Quit", self.close, QKeySequence.Quit)

        m = mb.addMenu("&Edit")
        self.act_undo = self._act(m, "Undo", self.undo, QKeySequence.Undo)
        self.act_redo = self._act(m, "Redo", self.redo, QKeySequence.Redo)
        m.addSeparator()
        self._act(m, "Add subtitle at playhead", self.add_cue, "Ctrl+N")
        self._act(m, "Delete selected", self.delete_cues, QKeySequence.Delete)
        self._act(m, "Split at playhead", self.split_cue, "Ctrl+K")
        self._act(m, "Merge selected", self.merge_cues, "Ctrl+M")
        self._act(m, "Set start to playhead", lambda: self.set_edge("start"), "Ctrl+[")
        self._act(m, "Set end to playhead", lambda: self.set_edge("end"), "Ctrl+]")
        self._act(m, "Shift timings...", self.shift_dialog)
        self._act(m, "Find && replace...", self.find_replace)
        self._act(m, "Add speaker label to selected...", self.add_speaker, "Ctrl+L")
        m.addSeparator()
        self._act(m, "Re-wrap lines with current split settings", self.rewrap)
        self._act(m, "Fix overlaps && gaps", self.fix_overlaps)
        self._act(m, "Clear all subtitles", self.clear_all)

        m = mb.addMenu("&Tools")
        self._act(m, "My word fixes (custom spellings)...", self.word_fixes)
        self._act(m, "Apply my word fixes to current subtitles", lambda: self._apply_fixes(None))

        m = mb.addMenu("&Playback")
        self._act(m, "Play / Pause", self.toggle_play, "Ctrl+P")
        self._act(m, "Back 5 s", lambda: self.seek_rel(-5), "Ctrl+Left")
        self._act(m, "Forward 5 s", lambda: self.seek_rel(5), "Ctrl+Right")
        self._act(m, "Previous subtitle", self.prev_cue, "Ctrl+Up")
        self._act(m, "Next subtitle", self.next_cue, "Ctrl+Down")

        m = mb.addMenu("&Help")
        self._act(m, "Check for updates...", lambda: self.check_updates(silent=False))
        self._act(m, "Download page on GitHub", lambda: __import__("webbrowser").open(
            "https://github.com/PixelMonkLab/CaptionCraft/releases/latest"))
        self._act(m, "Report a problem...", lambda: __import__("webbrowser").open(
            "https://github.com/PixelMonkLab/CaptionCraft/issues/new"))
        m.addSeparator()
        self._act(m, "Keyboard shortcuts", self.show_shortcuts)
        self._act(m, "Open models folder", self.open_models_folder)
        self._act(m, "About", self.about)

    def _act(self, menu, text, fn, shortcut=None):
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.triggered.connect(fn)
        menu.addAction(a)
        return a

    def _connect(self):
        self.btn_play.clicked.connect(self.toggle_play)
        self.btn_back.clicked.connect(lambda: self.seek_rel(-5))
        self.btn_fwd.clicked.connect(lambda: self.seek_rel(5))
        self.btn_prev.clicked.connect(self.prev_cue)
        self.btn_next.clicked.connect(self.next_cue)
        self.slider.sliderMoved.connect(lambda v: self.player.setPosition(v))
        self.vol.valueChanged.connect(lambda v: self.audio.setVolume(v / 100))
        self.audio.setVolume(0.8)
        self.speed.currentIndexChanged.connect(lambda _: self.player.setPlaybackRate(self.speed.currentData()))
        self.player.durationChanged.connect(self._on_duration)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.errorOccurred.connect(lambda e, s: self.statusBar().showMessage(f"Playback error: {s}", 8000))

        self.canvas.filesDropped.connect(self._on_drop)
        self.canvas.styleDragged.connect(self._on_style_dragged)
        self.timeline.seekRequested.connect(lambda t: self.player.setPosition(int(t * 1000)))
        self.timeline.aboutToEdit.connect(self.push_undo)
        self.timeline.cueTimingEdited.connect(self._on_cue_timing_edited)
        self.timeline.cueClicked.connect(lambda i: self.table.selectRow(i))
        self.table.cueActivated.connect(lambda r: self.seek_to(self.project.cues[r].start + 0.01))
        self.table.aboutToEdit.connect(self.push_undo)
        self.table.cueEdited.connect(lambda r: self._after_edit(refresh_table=False))
        self.table.itemSelectionChanged.connect(self._on_table_select)

        self.gen_panel.generateRequested.connect(self.generate)
        self.gen_panel.cancelRequested.connect(lambda: self.gen_worker and self.gen_worker.cancel())
        self.gen_panel.resegmentRequested.connect(self.resegment)
        self.style_panel.styleChanged.connect(self._on_style_changed)
        self.style_panel.templatePicked.connect(
            lambda: self.project.video_path and self.auto_fit(self.project.video_width, self.project.video_height))
        self.export_panel.exportRequested.connect(self.export_files)
        self.export_panel.burnRequested.connect(self.burn)
        self.export_panel.burnCancel.connect(lambda: self.burn_worker and self.burn_worker.cancel())

        b = self.edit_buttons
        b["add"].clicked.connect(self.add_cue)
        b["del"].clicked.connect(self.delete_cues)
        b["split"].clicked.connect(self.split_cue)
        b["merge"].clicked.connect(self.merge_cues)
        b["setstart"].clicked.connect(lambda: self.set_edge("start"))
        b["setend"].clicked.connect(lambda: self.set_edge("end"))
        b["shift"].clicked.connect(self.shift_dialog)
        b["find"].clicked.connect(self.find_replace)
        b["speaker"].clicked.connect(self.add_speaker)

    # ================================================================ settings
    def _restore_settings(self):
        s = self.settings
        g = self.gen_panel
        model = s.value("model", "large-v3-turbo")
        if not s.value("v4_turbo_default"):        # one-time: move old 'small' default to turbo
            if model == "small":
                model = "large-v3-turbo"
            s.setValue("v4_turbo_default", 1)
        i = g.model.findData(model)
        if i >= 0:
            g.model.setCurrentIndex(i)
        i = g.hindi.findData(s.value("hindi_style", "hinglish"))
        if i >= 0:
            g.hindi.setCurrentIndex(i)
        g.hotwords.setText(s.value("hotwords", "") or "")
        g.recover.setChecked(str(s.value("recover", "true")).lower() in ("true", "1"))
        i = g.language.findData(s.value("language", "hi"))
        if i >= 0:
            g.language.setCurrentIndex(i)
        geo = s.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)

    def _save_settings(self):
        s = self.settings
        s.setValue("model", self.gen_panel.model.currentData())
        s.setValue("language", self.gen_panel.language.currentData())
        s.setValue("hindi_style", self.gen_panel.hindi.currentData())
        s.setValue("hotwords", self.gen_panel.hotwords.text())
        s.setValue("recover", self.gen_panel.recover.isChecked())
        s.setValue("geometry", self.saveGeometry())

    # ================================================================ keyboard
    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.KeyPress and e.key() == Qt.Key_Space and not e.modifiers() \
                and self.isActiveWindow():
            fw = QApplication.focusWidget()
            typing = isinstance(fw, (QPlainTextEdit, QLineEdit, QAbstractSpinBox, QComboBox)) or \
                (fw is not None and fw.inherits("QAbstractItemView") and
                 self.table.state() == self.table.State.EditingState) or \
                (fw is not None and fw.parent() is not None and isinstance(fw.parent(), QPlainTextEdit))
            if not typing:
                self.toggle_play()
                return True
        return super().eventFilter(obj, e)

    def keyPressEvent(self, e):
        fw = self.focusWidget()
        typing = isinstance(fw, (QPlainTextEdit, QLineEdit, QAbstractSpinBox))
        if e.key() == Qt.Key_Space and not typing and self.table.state() != self.table.State.EditingState:
            self.toggle_play()
            return
        if not typing and e.key() == Qt.Key_Left:
            self.seek_rel(-1)
            return
        if not typing and e.key() == Qt.Key_Right:
            self.seek_rel(1)
            return
        super().keyPressEvent(e)

    # ================================================================ media
    def _on_drop(self, files):
        from .batch import VIDEO_EXT
        vids = [x for x in files if Path(x).suffix.lower() in VIDEO_EXT]
        if len(vids) > 1 or any(os.path.isdir(x) for x in files):
            self.open_batch(files)          # several videos -> batch window
            return
        f = files[0]
        ext = Path(f).suffix.lower()
        if ext in (".srt", ".vtt", ".ass", ".ssa", ".sbv", ".json"):
            self.import_subs(f)
        elif ext == ".captioncraft":
            self.load_project(f)
        elif ext in (".txt", ".docx", ".md"):
            from .panels import read_script_file
            self.gen_panel.script.setPlainText(read_script_file(f))
            self.gen_panel.rb_align.setChecked(True)
            self.tabs.setCurrentIndex(0)
        else:
            self.load_video(f)

    # ================================================================ batch
    def open_batch(self, files=None):
        from .batch import BatchDialog
        if getattr(self, "batch_dlg", None) is None:
            self.batch_dlg = BatchDialog(self._batch_settings, self)
            self.batch_dlg.openInEditor.connect(self.load_project)
        if files:
            paths = []
            for x in files:
                if os.path.isdir(x):
                    paths += [str(p) for p in sorted(Path(x).iterdir()) if p.is_file()]
                else:
                    paths.append(x)
            self.batch_dlg.add_files(paths)
        self.batch_dlg.show()
        self.batch_dlg.raise_()
        self.batch_dlg.activateWindow()

    def _batch_settings(self):
        from .batch import BatchSettings
        if self.gen_worker and self.gen_worker.isRunning():
            QMessageBox.information(self, "Batch", "Please wait until the current video finishes generating.")
            return None
        ep = self.export_panel
        return BatchSettings(opts=self.gen_panel.options(), seg=self.gen_panel.segment(),
                             style=copy.deepcopy(self.project.style), formats=ep.selected_formats(),
                             srt_styled=ep.srt_styled.isChecked(), bom=ep.bom.isChecked(),
                             crf=ep.crf.value(), preset=ep.preset.currentText(),
                             fonts_dir=ep.fonts.text().strip() or None)

    def open_video_dialog(self):
        f, _ = QFileDialog.getOpenFileName(self, "Open video", self.settings.value("last_dir", ""), VIDEO_FILTER)
        if f:
            self.load_video(f)

    def load_video(self, path: str, keep_cues=False):
        if not Path(path).exists():
            QMessageBox.warning(self, "Open video", f"File not found:\n{path}")
            return
        self.settings.setValue("last_dir", str(Path(path).parent))
        try:
            info = probe(path)
        except Exception as e:
            QMessageBox.warning(self, "Open video", f"Could not read file:\n{e}")
            return
        self.project.video_path = path
        self.project.video_width, self.project.video_height = info.width, info.height
        self.project.duration = info.duration
        self.canvas.clear_video()
        self.canvas.set_video_size(info.width, info.height)
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.pause()      # shows first frame
        fit_note = ""
        if not keep_cues:
            self.project.cues = []
            self.project.words = []
            self._after_edit(mark_dirty=False)
            fit_note = self.auto_fit(info.width, info.height)
        self.timeline.peaks = []
        self.timeline.set_data(self.project.cues, info.duration)
        if not self.export_panel.basename.text():
            self.export_panel.basename.setPlaceholderText(Path(path).stem)
        self._thumb_bg_pending = True
        self.file_lbl.setText(f"🎬  {Path(path).name}   ·   {info.width}×{info.height}   ·   {fmt_time(info.duration)}")
        self.wave_worker = WaveformWorker(path, self)
        self.wave_worker.done.connect(lambda peaks, p=path: self._on_wave(peaks) if p == self.project.video_path else None)
        self.wave_worker.start()
        self.setWindowTitle(f"{APP_NAME}{' Beta' if IS_BETA else ''} - {Path(path).name}")
        self.gen_panel.status.setText(
            f"Loaded {Path(path).name}  •  {info.width}x{info.height}  •  {fmt_time(info.duration)}"
            + ("" if info.has_audio else "  •  NO AUDIO TRACK") + (f"\n{fit_note}" if fit_note else ""))
        self.statusBar().showMessage("Video loaded. Go to Generate and click 'Generate subtitles'.", 6000)

    def auto_fit(self, w: int, h: int, quiet: bool = False) -> str:
        """Adapt line length, font size and position to the video's orientation so
        subtitles always fit the frame on one line (natural phrases, like a hand-made SRT)."""
        if not w or not h:
            return ""
        ori = orientation(w, h)
        st = self.project.style
        px, _ = play_res(w, h)
        g = self.gen_panel
        # undo an earlier automatic font reduction before re-fitting
        auto = getattr(self, "_auto_font", None)
        if auto and auto[0] == st.name and abs(st.font_size - auto[2]) < 0.01:
            st.font_size = auto[1]
        self._auto_font = None

        def fit_chars(size):
            cw = size * (0.62 if st.bold else 0.56) * (1.12 if st.uppercase else 1.0)
            return int((px - st.margin_l - st.margin_r) / max(1.0, cw) * 0.85)

        preset = g._seg_presets.get(g.seg_preset.currentText())
        want = preset.max_chars_per_line if preset else g.max_chars.value()
        chars = fit_chars(st.font_size)
        note = ""
        if g.words_per.value() == 0:
            if chars < min(want, 34) and st.font_size <= 64:
                # normal caption styles: shrink the font a little instead of chopping phrases
                new_size = max(36.0, st.font_size * chars / min(want, 34))
                if new_size < st.font_size:
                    self._auto_font = (st.name, st.font_size, new_size)
                    st.font_size = round(new_size)
                    note = f", font {int(self._auto_font[1])}→{int(st.font_size)}px"
                    chars = fit_chars(st.font_size)
            chars = max(10, min(want, chars))
            g.max_chars.setValue(chars)
        row = (st.alignment - 1) // 3
        if ori == "vertical" and row == 0 and st.margin_v < 200:
            st.margin_v = 320          # above the Reels / Shorts / TikTok buttons and caption
        elif ori != "vertical" and row == 0 and st.margin_v >= 200:
            st.margin_v = 70
        self.style_panel.refresh_from_style()
        self.canvas.update()
        label = {"vertical": "Vertical (9:16) video", "square": "Square video",
                 "horizontal": "Horizontal (16:9) video"}[ori]
        msg = f"{label} detected - subtitles sized to fit ({g.max_chars.value()} characters per line{note})."
        if not quiet:
            self.statusBar().showMessage(msg, 8000)
        return msg

    def _maybe_thumb_bg(self, _frame):
        if self._thumb_bg_pending and self.canvas.image is not None:
            self._thumb_bg_pending = False
            QTimer.singleShot(50, lambda: self.style_panel.set_preview_background(self.canvas.image))

    def _on_wave(self, peaks):
        self.timeline.peaks = peaks
        self.timeline.update()

    def _on_duration(self, ms):
        self.slider.setRange(0, ms)
        if ms > 0 and self.project.duration <= 0:
            self.project.duration = ms / 1000
            self.timeline.set_data(self.project.cues, self.project.duration)

    def _on_state(self, st):
        self.btn_play.setText("⏸  Pause" if st == QMediaPlayer.PlaybackState.PlayingState else "▶  Play")

    # ---------- audio output device
    def _fill_outputs(self):
        cur = self.out_combo.currentData() if self.out_combo.count() else None
        self.out_combo.blockSignals(True)
        self.out_combo.clear()
        self.out_combo.addItem("🔈 System output", None)
        for dev in QMediaDevices.audioOutputs():
            self.out_combo.addItem(dev.description(), bytes(dev.id()))
        i = self.out_combo.findData(cur) if cur is not None else 0
        self.out_combo.setCurrentIndex(max(0, i))
        self.out_combo.blockSignals(False)

    def _apply_output(self):
        want = self.out_combo.currentData()
        dev = QMediaDevices.defaultAudioOutput()
        if want is not None:
            for d in QMediaDevices.audioOutputs():
                if bytes(d.id()) == want:
                    dev = d
                    break
        if not dev.isNull() and dev != self.audio.device():
            self.audio.setDevice(dev)

    def _on_outputs_changed(self):
        self._fill_outputs()
        self._apply_output()          # e.g. headphones plugged in -> switch right away

    def toggle_play(self):
        if not self.project.video_path:
            return
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self._apply_output()      # always play on the currently selected system output
            self.player.play()

    def now(self) -> float:
        return self.player.position() / 1000.0

    def seek_to(self, t):
        self.player.setPosition(int(max(0.0, t) * 1000))
        self._on_tick(force=True)

    def seek_rel(self, d):
        self.seek_to(self.now() + d)

    def prev_cue(self):
        t = self.now() - 0.05
        prev = [c for c in self.project.cues if c.start < t]
        if prev:
            self.seek_to(prev[-1].start + 0.01)

    def next_cue(self):
        t = self.now() + 0.05
        nxt = [c for c in self.project.cues if c.start > t]
        if nxt:
            self.seek_to(nxt[0].start + 0.01)

    def _on_tick(self, force=False):
        t = self.now()
        if not force and abs(t - self.canvas.time) < 0.001:
            return
        self.canvas.set_time(t)
        self.timeline.set_time(t)
        if not self.slider.isSliderDown():
            self.slider.setValue(int(t * 1000))
        self.time_lbl.setText(f"{fmt_time(t)} / {fmt_time(self.project.duration)}")
        idx = cue_at(self.project.cues, t)
        if idx is not None and self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.table.highlight(idx)

    # ================================================================ generate
    def generate(self):
        if not self.project.video_path:
            QMessageBox.information(self, "Generate", "Open a video first (File > Open, or drag it onto the preview).")
            return
        if self.gen_worker and self.gen_worker.isRunning():
            return
        bd = getattr(self, "batch_dlg", None)
        if bd is not None and bd.worker is not None and bd.worker.isRunning():
            QMessageBox.information(self, "Generate", "A batch is running - please wait until it finishes.")
            return
        opts = self.gen_panel.options()
        if self.project.cues and QMessageBox.question(
                self, "Generate", "Replace the current subtitles?") != QMessageBox.Yes:
            return
        seg = self.gen_panel.segment()
        self.project.segment = seg
        self.project.script_text = opts.script
        self.gen_panel.set_busy(True)
        self.gen_panel.status.setText("Starting...")
        self.gen_worker = GenerateWorker(self.project.video_path, opts, seg, self)
        self.gen_worker.progress.connect(self._on_gen_progress)
        self.gen_worker.done.connect(self._on_gen_done)
        self.gen_worker.failed.connect(self._on_gen_failed)
        self.gen_worker.start()

    def _on_gen_progress(self, p, s):
        if p > 0:
            self.gen_panel.progress.setRange(0, 1000)
            self.gen_panel.progress.setValue(int(p * 1000))
        self.gen_panel.status.setText(s)

    def _on_gen_done(self, res):
        self.gen_panel.set_busy(False)
        self.gen_panel.progress.setRange(0, 1000)
        self.gen_panel.progress.setValue(1000)
        self.push_undo()
        self.project.cues = res.cues
        self.project.words = res.words
        self.project.language = res.language or self.project.language
        self._after_edit()
        lang = f" • language: {res.language}" if res.language else ""
        self.gen_panel.status.setText(f"Done: {len(res.cues)} subtitles{lang}. Review them below, then Style and Export.")
        self.statusBar().showMessage("Subtitles generated.", 5000)
        if getattr(res, "warning", ""):
            self.gen_panel.status.setText("⚠ " + res.warning)
            QMessageBox.warning(self, "Please check", res.warning)

    def _on_gen_failed(self, msg):
        self.gen_panel.set_busy(False)
        self.gen_panel.progress.setRange(0, 1000)
        self.gen_panel.progress.setValue(0)
        self.gen_panel.status.setText(msg.splitlines()[0] if msg else "Failed")
        if msg != "Cancelled.":
            QMessageBox.warning(self, "Generate", msg)

    def resegment(self):
        seg = self.gen_panel.segment()
        self.project.segment = seg
        if not self.project.words:
            if not self.project.cues:
                return
            # imported subtitles have no word timing: only re-wrap lines
            self.push_undo()
            resegment_cue_texts(self.project.cues, seg)
            self._after_edit()
            self.statusBar().showMessage("No word timings stored - re-wrapped lines only.", 6000)
            return
        self.push_undo()
        self.project.cues = segment_words([copy.copy(w) for w in self.project.words], seg)
        self._after_edit()
        self.statusBar().showMessage(f"Re-split into {len(self.project.cues)} subtitles.", 5000)

    # ================================================================ editing
    def push_undo(self):
        self.undo_stack.append(copy.deepcopy(self.project.cues))
        self.undo_stack = self.undo_stack[-100:]
        self.redo_stack.clear()

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(copy.deepcopy(self.project.cues))
            self.project.cues = self.undo_stack.pop()
            self._after_edit()

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(copy.deepcopy(self.project.cues))
            self.project.cues = self.redo_stack.pop()
            self._after_edit()

    def _after_edit(self, refresh_table=True, mark_dirty=True):
        cues = self.project.cues
        cues.sort(key=lambda c: c.start)
        self.canvas.cues = cues
        self.timeline.set_data(cues, self.project.duration)
        if refresh_table:
            self.table.set_cues(cues)
        else:
            self.table.cues = cues
        self.count_lbl.setText(f"{len(cues)} subtitles")
        self.canvas.update()
        if mark_dirty:
            self.dirty = True

    def _on_cue_timing_edited(self, i):
        self.table.refresh_row(i)
        self.canvas.update()
        self.dirty = True

    def _on_table_select(self):
        rows = self.table.selected_rows()
        self.timeline.selected = rows[0] if rows else -1
        self.timeline.update()

    def _target_index(self):
        idx = cue_at(self.project.cues, self.now())
        if idx is not None:
            return idx
        rows = self.table.selected_rows()
        return rows[0] if rows else None

    def add_cue(self):
        t = self.now()
        cues = self.project.cues
        nxt = min((c.start for c in cues if c.start > t), default=t + 2.0)
        end = min(t + 2.0, nxt - 0.05) if nxt > t + 0.3 else t + 2.0
        self.push_undo()
        cues.append(Cue(t, end, "New subtitle"))
        self._after_edit()
        i = next(k for k, c in enumerate(self.project.cues) if c.start == t and c.text == "New subtitle")
        self.table.selectRow(i)
        self.table.editItem(self.table.item(i, 5))

    def delete_cues(self):
        rows = self.table.selected_rows()
        if not rows:
            return
        self.push_undo()
        for r in reversed(rows):
            del self.project.cues[r]
        self._after_edit()

    def split_cue(self):
        t = self.now()
        idx = cue_at(self.project.cues, t)
        if idx is None:
            self.statusBar().showMessage("Put the playhead inside a subtitle to split it.", 4000)
            return
        c = self.project.cues[idx]
        self.push_undo()
        if c.words_match_text() and len(c.words) > 1:
            before = [w for w in c.words if w.start < t] or c.words[:1]
            if len(before) == len(c.words):
                before = c.words[:-1]
            after = c.words[len(before):]
            from ..segmenter import wrap_lines
            s = self.project.segment
            a = Cue(c.start, t, wrap_lines(before, s.max_chars_per_line, s.max_lines), before)
            after = [copy.copy(w) for w in after]
            after[0].text = after[0].text.lstrip()
            b = Cue(t, c.end, wrap_lines(after, s.max_chars_per_line, s.max_lines), after)
        else:
            toks = c.plain.split(" ")
            frac = (t - c.start) / c.duration if c.duration else 0.5
            k = max(1, min(len(toks) - 1, round(len(toks) * frac))) if len(toks) > 1 else 1
            a = Cue(c.start, t, " ".join(toks[:k]))
            b = Cue(t, c.end, " ".join(toks[k:]) or "...")
        self.project.cues[idx:idx + 1] = [a, b]
        self._after_edit()

    def merge_cues(self):
        rows = self.table.selected_rows()
        if len(rows) == 1 and rows[0] + 1 < len(self.project.cues):
            rows = [rows[0], rows[0] + 1]
        if len(rows) < 2:
            self.statusBar().showMessage("Select two or more subtitles to merge.", 4000)
            return
        self.push_undo()
        sel = [self.project.cues[r] for r in rows]
        words = [w for c in sel for w in c.words] if all(c.words_match_text() for c in sel) else []
        merged = Cue(sel[0].start, sel[-1].end, " ".join(c.plain for c in sel), words)
        if words:
            from ..segmenter import wrap_lines
            s = self.project.segment
            merged.text = wrap_lines(words, s.max_chars_per_line, s.max_lines)
        for r in reversed(rows):
            del self.project.cues[r]
        self.project.cues.append(merged)
        self._after_edit()

    def set_edge(self, which):
        rows = self.table.selected_rows()
        idx = rows[0] if rows else self._target_index()
        if idx is None:
            return
        self.push_undo()
        c = self.project.cues[idx]
        t = self.now()
        if which == "start":
            c.start = min(t, c.end - 0.05)
        else:
            c.end = max(t, c.start + 0.05)
        self._after_edit()
        self.table.selectRow(idx)

    def shift_dialog(self):
        if not self.project.cues:
            return
        rows = self.table.selected_rows()
        scope = "selected" if len(rows) > 1 else "all"
        ms, ok = QInputDialog.getInt(
            self, "Shift timings",
            f"Shift {scope} subtitles by milliseconds\n(negative = earlier, positive = later):",
            0, -3600000, 3600000, 100)
        if not ok or ms == 0:
            return
        self.push_undo()
        d = ms / 1000
        targets = [self.project.cues[r] for r in rows] if scope == "selected" else self.project.cues
        done = set()
        pool = [w for c in targets for w in c.words] + (self.project.words if scope == "all" else [])
        for w in pool:
            if id(w) not in done:
                done.add(id(w))
                w.start, w.end = max(0.0, w.start + d), max(0.0, w.end + d)
        for c in targets:
            c.start = max(0.0, c.start + d)
            c.end = max(c.start + 0.05, c.end + d)
        self._after_edit()

    def find_replace(self):
        if not self.project.cues:
            return
        find, ok = QInputDialog.getText(self, "Find & replace", "Find:")
        if not ok or not find:
            return
        rep, ok = QInputDialog.getText(self, "Find & replace", f"Replace '{find}' with:")
        if not ok:
            return
        self.push_undo()
        n = 0
        done = set()
        for c in self.project.cues:
            if find in c.text:
                n += c.text.count(find)
                c.text = c.text.replace(find, rep)
                if c.words:
                    for w in c.words:
                        if id(w) not in done:
                            done.add(id(w))
                            w.text = w.text.replace(find, rep)
                    if not c.words_match_text():
                        c.words = []
        for w in self.project.words:
            if id(w) not in done:
                done.add(id(w))
                w.text = w.text.replace(find, rep)
        self._after_edit()
        self.statusBar().showMessage(f"Replaced {n} occurrence(s).", 5000)

    def add_speaker(self):
        rows = self.table.selected_rows()
        if not rows:
            idx = self._target_index()
            rows = [idx] if idx is not None else []
        if not rows:
            self.statusBar().showMessage("Select the subtitles that this person says first.", 5000)
            return
        last = getattr(self, "_last_speaker", "")
        name, ok = QInputDialog.getText(self, "Speaker label",
                                        f"Who is speaking in the {len(rows)} selected subtitle(s)?\n"
                                        "(Leave empty to remove labels)", text=last)
        if not ok:
            return
        import re as _re
        self._last_speaker = name.strip()
        self.push_undo()
        for r in rows:
            c = self.project.cues[r]
            body = _re.sub(r"^\[[^\]]*\]\s*", "", c.text)
            c.text = f"[{name.strip()}] {body}" if name.strip() else body
            if c.words and not c.words_match_text():
                c.words = []
        self._after_edit()

    def word_fixes(self):
        from .dialogs import WordFixesDialog
        WordFixesDialog(self, apply_now=self._apply_fixes if self.project.cues else None).exec()

    def _apply_fixes(self, pairs):
        from .. import wordfixes
        if not self.project.cues:
            return
        self.push_undo()
        n = wordfixes.fix_cues(self.project.cues, pairs)
        self.project.words = wordfixes.fix_words(self.project.words, pairs)
        self._after_edit()
        self.statusBar().showMessage(f"Word fixes applied to {n} subtitle(s).", 6000)

    def rewrap(self):
        if self.project.cues:
            self.push_undo()
            resegment_cue_texts(self.project.cues, self.gen_panel.segment())
            self._after_edit()

    def fix_overlaps(self):
        if self.project.cues:
            self.push_undo()
            s = self.gen_panel.segment()
            s.extend_to_fill = 0
            fix_timing(self.project.cues, s)
            self._after_edit()

    def clear_all(self):
        if self.project.cues and QMessageBox.question(self, "Clear", "Delete all subtitles?") == QMessageBox.Yes:
            self.push_undo()
            self.project.cues = []
            self._after_edit()

    # ================================================================ style
    def _on_style_changed(self):
        self.project.style = self.style_panel.style()
        self.canvas.style = self.project.style
        self.canvas.update()
        self.dirty = True

    def _on_style_dragged(self):
        self.style_panel.refresh_from_style()
        self.dirty = True

    # ================================================================ import / export
    def import_subs_dialog(self):
        f, _ = QFileDialog.getOpenFileName(self, "Import subtitles", self.settings.value("last_dir", ""), SUB_FILTER)
        if f:
            self.import_subs(f)

    def import_subs(self, path):
        try:
            cues = formats.import_file(path)
        except Exception as e:
            QMessageBox.warning(self, "Import", f"Could not read subtitles:\n{e}")
            return
        self.push_undo()
        self.project.cues = cues
        self.project.words = [w for c in cues for w in c.words]
        self._after_edit()
        self.statusBar().showMessage(f"Imported {len(cues)} subtitles from {Path(path).name}", 5000)

    def _export_base(self) -> Path:
        ep = self.export_panel
        folder = ep.folder.text().strip() or (str(Path(self.project.video_path).parent) if self.project.video_path
                                               else str(Path.home()))
        name = ep.basename.text().strip() or (Path(self.project.video_path).stem if self.project.video_path
                                              else "subtitles")
        return Path(folder) / name

    def export_files(self):
        if not self.project.cues:
            QMessageBox.information(self, "Export", "There are no subtitles to export yet.")
            return
        fmts = self.export_panel.selected_formats()
        if not fmts:
            QMessageBox.information(self, "Export", "Tick at least one format in the Export tab.")
            self.tabs.setCurrentIndex(2)
            return
        base = self._export_base()
        base.parent.mkdir(parents=True, exist_ok=True)
        written = []
        try:
            for f in fmts:
                ext = formats.FORMATS[f][0]
                out = base.with_name(base.name + ext)
                formats.write(f, out, self.project.cues, self.project.style, self.project.video_width,
                              self.project.video_height, self.export_panel.srt_styled.isChecked(),
                              self.project.language or "en", self.export_panel.bom.isChecked())
                written.append(out)
        except Exception as e:
            QMessageBox.warning(self, "Export", f"Export failed:\n{e}")
            return
        msg = "Saved:\n" + "\n".join(str(p) for p in written)
        self.export_panel.status.setText(msg)
        self.statusBar().showMessage(f"Exported {len(written)} file(s) to {base.parent}", 8000)
        self._reveal(base.parent)

    def quick_export(self):
        if not self.project.cues:
            return
        filt = ";;".join(f"{k} (*{v[0]})" for k, v in formats.FORMATS.items())
        path, chosen = QFileDialog.getSaveFileName(self, "Export subtitles", str(self._export_base()) + ".srt", filt)
        if not path:
            return
        fmt = chosen.split(" (")[0] if chosen else "SRT"
        formats.write(fmt, path, self.project.cues, self.project.style, self.project.video_width,
                      self.project.video_height, self.export_panel.srt_styled.isChecked(),
                      self.project.language or "en", self.export_panel.bom.isChecked())
        self.statusBar().showMessage(f"Saved {path}", 6000)

    def burn(self):
        if not self.project.video_path or not self.project.cues:
            QMessageBox.information(self, "Burn", "Open a video and create subtitles first.")
            return
        if self.burn_worker and self.burn_worker.isRunning():
            return
        default = str(self._export_base()) + "_subtitled.mp4"
        out, _ = QFileDialog.getSaveFileName(self, "Save video with subtitles", default, "MP4 video (*.mp4)")
        if not out:
            return
        if os.path.abspath(out) == os.path.abspath(self.project.video_path):
            QMessageBox.warning(self, "Burn", "Choose a different file name than the original video.")
            return
        ass = formats.export_ass(self.project.cues, self.project.style, self.project.video_width,
                                 self.project.video_height)
        ep = self.export_panel
        fonts = ep.fonts.text().strip() or None
        ep.btn_burn.setEnabled(False)
        ep.btn_burn_cancel.setEnabled(True)
        ep.burn_progress.setValue(0)
        ep.status.setText("Burning subtitles into video...")
        self.burn_worker = BurnWorker(self.project.video_path, ass, out, ep.crf.value(),
                                      ep.preset.currentText(), fonts, self.project.duration, self)
        self.burn_worker.progress.connect(lambda p: ep.burn_progress.setValue(int(p * 1000)))
        self.burn_worker.done.connect(self._burn_done)
        self.burn_worker.failed.connect(self._burn_failed)
        self.burn_worker.start()

    def _burn_done(self, out):
        ep = self.export_panel
        ep.btn_burn.setEnabled(True)
        ep.btn_burn_cancel.setEnabled(False)
        ep.status.setText(f"Video saved:\n{out}")
        self._reveal(Path(out).parent)

    def _burn_failed(self, msg):
        ep = self.export_panel
        ep.btn_burn.setEnabled(True)
        ep.btn_burn_cancel.setEnabled(False)
        ep.status.setText(msg.splitlines()[0] if msg else "Failed")
        if msg != "Cancelled.":
            QMessageBox.warning(self, "Burn", msg)

    def _reveal(self, folder: Path):
        box = QMessageBox(self)
        box.setWindowTitle("Done")
        box.setText(f"Saved to:\n{folder}")
        open_btn = box.addButton("Open folder", QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Ok)
        box.exec()
        if box.clickedButton() == open_btn:
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    # ================================================================ project
    def save_project(self, save_as=False):
        if save_as or not self.project_path:
            default = str(self._export_base()) + ".captioncraft"
            path, _ = QFileDialog.getSaveFileName(self, "Save project", default, PROJECT_FILTER)
            if not path:
                return False
            if not path.endswith(".captioncraft"):
                path += ".captioncraft"
            self.project_path = path
        self.project.segment = self.gen_panel.segment()
        self.project.script_text = self.gen_panel.script.toPlainText()
        self.project.save(self.project_path)
        self.dirty = False
        self.statusBar().showMessage(f"Project saved: {self.project_path}", 5000)
        return True

    def open_project_dialog(self):
        f, _ = QFileDialog.getOpenFileName(self, "Open project", self.settings.value("last_dir", ""), PROJECT_FILTER)
        if f:
            self.load_project(f)

    def load_project(self, path):
        try:
            p = Project.load(path)
        except Exception as e:
            QMessageBox.warning(self, "Open project", str(e))
            return
        self.project = p
        self.project_path = path
        self.style_panel.set_style(p.style)
        self.canvas.style = p.style
        self.gen_panel.set_segment(p.segment)
        self.gen_panel.script.setPlainText(p.script_text)
        if p.video_path and Path(p.video_path).exists():
            self.load_video(p.video_path, keep_cues=True)
        elif p.video_path:
            QMessageBox.information(self, "Open project",
                                    f"Video not found:\n{p.video_path}\nUse File > Open video to relink it.")
        self.undo_stack.clear()
        self._after_edit(mark_dirty=False)

    # ================================================================ updates
    def check_updates(self, silent=True):
        if self.upd_check and self.upd_check.isRunning():
            return
        if not silent:
            self.btn_update.setText("Checking...")
            self.btn_update.setEnabled(False)
        self.upd_check = UpdateCheckWorker(self)
        self.upd_check.result.connect(lambda a, l, e: self._on_update_result(a, l, e, silent))
        self.upd_check.start()

    def _on_update_result(self, available, latest, error, silent):
        self.btn_update.setEnabled(True)
        if error:
            self.btn_update.setText("⟳  Check for updates")
            if not silent:
                QMessageBox.warning(self, "Update", f"Couldn't reach GitHub:\n{error}")
            return
        if available:
            self._latest = latest
            self.btn_update.setText(f"⬆  Update to v{latest}")
            self.btn_update.setObjectName("primary")
            self.btn_update.setStyleSheet("")
            self.btn_update.style().unpolish(self.btn_update)
            self.btn_update.style().polish(self.btn_update)
            self.statusBar().showMessage(f"A new version (v{latest}) is available - click Update at the top right.", 10000)
            if not silent:
                self.update_clicked()
        else:
            self.btn_update.setText(f"✓  Up to date (v{__version__})")
            if not silent:
                QMessageBox.information(self, "Update", f"You already have the latest version (v{__version__}).")

    def update_clicked(self):
        if not self._latest:
            self.check_updates(silent=False)
            return
        from .. import updater
        if not updater.can_self_update():
            if QMessageBox.question(self, "Update available",
                                    f"Version {self._latest} is available.\n\nOpen the download page?") == QMessageBox.Yes:
                import webbrowser
                webbrowser.open(updater.RELEASES_URL)
            return
        notes = updater.changelog_for(self._latest)
        msg = f"Update CaptionCraft from v{__version__} to v{self._latest}?"
        if notes:
            msg += "\n\nWhat's new:\n" + notes[:1200]
        msg += "\n\nThe app will restart. Save your project first if you need it."
        if QMessageBox.question(self, "Update", msg) != QMessageBox.Yes:
            return
        if self.dirty and self.project.cues:
            if QMessageBox.question(self, "Update", "Save the current project before updating?") == QMessageBox.Yes:
                if not self.save_project():
                    return
        self.btn_update.setEnabled(False)
        self.btn_update.setText("Updating...")
        self.upd_apply = UpdateApplyWorker(self)
        self.upd_apply.status.connect(lambda s: (self.btn_update.setText(s[:40]), self.statusBar().showMessage(s)))
        self.upd_apply.done.connect(self._on_updated)
        self.upd_apply.failed.connect(self._on_update_failed)
        self.upd_apply.start()

    def _on_updated(self):
        from .. import updater
        QMessageBox.information(self, "Update", f"Updated to v{self._latest}. CaptionCraft will now restart.")
        self.dirty = False
        self._save_settings()
        updater.restart()

    def _on_update_failed(self, msg):
        self.btn_update.setEnabled(True)
        self.btn_update.setText(f"⬆  Update to v{self._latest}")
        QMessageBox.warning(self, "Update failed", f"{msg}\n\nYou can also download it from GitHub (Help > Download page).")

    # ================================================================ misc
    def show_shortcuts(self):
        QMessageBox.information(self, "Keyboard shortcuts", """
Space ............. Play / pause (when not typing)
Left / Right ...... Back / forward 1 second
Ctrl+Left/Right ... Back / forward 5 seconds
Ctrl+Up/Down ...... Previous / next subtitle
Ctrl+N ............ Add subtitle at playhead
Ctrl+K ............ Split subtitle at playhead
Ctrl+M ............ Merge selected subtitles
Ctrl+[ / Ctrl+] ... Set start / end to playhead
Delete ............ Delete selected subtitles
Ctrl+Z / Ctrl+Y ... Undo / redo
Ctrl+E ............ Export
Ctrl+S ............ Save project

Timeline: click = seek, drag a block's edge = retime,
Alt+drag a block = move it, Ctrl+wheel = zoom.
Preview: drag the subtitle up/down to reposition it.""")

    def open_models_folder(self):
        from PySide6.QtGui import QDesktopServices
        from ..paths import models_dir
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(models_dir())))

    def about(self):
        QMessageBox.about(self, f"About {APP_NAME}",
                          f"<b>{APP_NAME} {__version__}</b>" + (" <span style='color:#FFB020'>(Beta)</span>" if IS_BETA else "") + "<br>Native subtitle studio.<br><br>"
                          "Speech recognition: faster-whisper (OpenAI Whisper, offline)<br>"
                          "Video: FFmpeg + libass<br>UI: Qt (PySide6)")

    def closeEvent(self, e):
        if self.dirty and self.project.cues:
            r = QMessageBox.question(self, "Unsaved changes", "Save the project before closing?",
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if r == QMessageBox.Cancel:
                e.ignore()
                return
            if r == QMessageBox.Save and not self.save_project():
                e.ignore()
                return
        for w in (self.gen_worker, self.burn_worker):
            if w and w.isRunning():
                w.cancel()
                w.wait(3000)
        if self.wave_worker and self.wave_worker.isRunning():
            self.wave_worker.wait(5000)
        self._save_settings()
        e.accept()
