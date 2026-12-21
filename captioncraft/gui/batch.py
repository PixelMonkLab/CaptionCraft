"""Batch window: subtitle many videos in one go, each with its own (optional) script."""
from __future__ import annotations

import copy
import os
import re
import traceback
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileDialog,
                               QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QDialogButtonBox)

from .. import formats
from ..models import Project, SegmentSettings, SubtitleStyle
from ..pipeline import MODE_ALIGN, MODE_AUTO, MODE_EVEN, GenerateOptions, generate

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv", ".flv", ".mts", ".m2ts", ".ts",
             ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
SCRIPT_EXT = {".txt", ".docx", ".md", ".srt", ".vtt"}
MODES = [("Audio (automatic)", MODE_AUTO), ("Script → match to audio", MODE_ALIGN),
         ("Script → spread evenly", MODE_EVEN)]

C_VIDEO, C_SCRIPT, C_MODE, C_STATUS = range(4)


@dataclass
class Job:
    video: str
    script_path: str = ""
    script_text: str = ""
    mode: str = MODE_AUTO
    status: str = "Waiting"
    project_path: str = ""
    outputs: List[str] = field(default_factory=list)

    def script(self) -> str:
        if self.script_text:
            return self.script_text
        if self.script_path:
            from .panels import read_script_file
            return read_script_file(self.script_path)
        return ""


# ---------------------------------------------------------------- script matching
def _key(name: str) -> str:
    s = Path(name).stem.lower()
    s = re.sub(r"(final|script|scripts|subtitle|subtitles|captions?|hindi|hinglish|draft|v\d+|copy)", " ", s)
    return re.sub(r"[^a-z0-9]+", "", s)


def match_script(video: str, scripts: List[str]) -> str:
    """Best script file for a video, by file name (exact stem, then shared prefix/episode code)."""
    vstem = Path(video).stem.lower()
    for s in scripts:
        if Path(s).stem.lower() == vstem:
            return s
    vk = _key(video)
    best, best_len = "", 0
    for s in scripts:
        sk = _key(s)
        if not sk or not vk:
            continue
        n = 0
        while n < min(len(sk), len(vk)) and sk[n] == vk[n]:
            n += 1
        if sk == vk:
            n = 999
        if n > best_len:
            best, best_len = s, n
    if best_len >= 6:
        # must be unambiguous
        rivals = [s for s in scripts if s != best and _key(s)[:best_len] == vk[:best_len]]
        if not rivals:
            return best
    return ""


def scripts_near(video: str) -> List[str]:
    folder = Path(video).parent
    try:
        return [str(p) for p in folder.iterdir() if p.suffix.lower() in SCRIPT_EXT and p.is_file()]
    except OSError:
        return []


# ---------------------------------------------------------------- worker
@dataclass
class BatchSettings:
    opts: GenerateOptions
    seg: SegmentSettings
    style: SubtitleStyle
    formats: List[str]
    out_dir: str = ""                 # "" = next to each video
    srt_styled: bool = False
    bom: bool = False
    save_project: bool = True
    burn: bool = False
    crf: int = 18
    preset: str = "veryfast"
    fonts_dir: Optional[str] = None


class BatchWorker(QThread):
    rowProgress = Signal(int, float, str)
    rowDone = Signal(int, str)
    rowFailed = Signal(int, str)
    allDone = Signal(int, int)

    def __init__(self, jobs: List[Job], rows: List[int], cfg: BatchSettings, parent=None):
        super().__init__(parent)
        self.jobs, self.rows, self.cfg = jobs, rows, cfg
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        ok = fail = 0
        from ..media import burn_subtitles, probe
        for r in self.rows:
            if self._cancel:
                break
            job = self.jobs[r]
            try:
                cfg = self.cfg
                script = job.script() if job.mode != MODE_AUTO else ""
                if job.mode != MODE_AUTO and not script.strip():
                    raise ValueError("This row needs a script (or switch it to 'Audio').")
                opts = replace(cfg.opts, mode=job.mode, script=script)
                info = probe(job.video)
                style = copy.deepcopy(cfg.style)
                seg = copy.deepcopy(cfg.seg)
                res = generate(job.video, opts, seg,
                               progress=lambda p, s, r=r: self.rowProgress.emit(r, p, s),
                               cancel=lambda: self._cancel)
                out_dir = Path(cfg.out_dir) if cfg.out_dir else Path(job.video).parent
                out_dir.mkdir(parents=True, exist_ok=True)
                base = out_dir / Path(job.video).stem
                outs = []
                for f in cfg.formats:
                    p = base.with_name(base.name + formats.FORMATS[f][0])
                    formats.write(f, p, res.cues, style, info.width, info.height, cfg.srt_styled,
                                  res.language or "hi", cfg.bom)
                    outs.append(str(p))
                if cfg.save_project:
                    pr = Project(video_path=job.video, language=res.language, cues=res.cues, words=res.words,
                                 style=style, segment=seg, script_text=script, video_width=info.width,
                                 video_height=info.height, duration=res.duration)
                    pp = base.with_name(base.name + ".captioncraft")
                    pr.save(pp)
                    job.project_path = str(pp)
                    outs.append(str(pp))
                if cfg.burn:
                    self.rowProgress.emit(r, 0.0, "Burning subtitles into video...")
                    out_mp4 = str(base) + "_subtitled.mp4"
                    burn_subtitles(job.video, formats.export_ass(res.cues, style, info.width, info.height),
                                   out_mp4, cfg.crf, cfg.preset, cfg.fonts_dir, info.duration,
                                   progress=lambda p, r=r: self.rowProgress.emit(r, p, "Burning video..."),
                                   cancel=lambda: self._cancel)
                    outs.append(out_mp4)
                job.outputs = outs
                msg = f"✓ {len(res.cues)} subtitles"
                if res.warning:
                    msg = "⚠ " + res.warning
                self.rowDone.emit(r, msg)
                ok += 1
            except InterruptedError:
                self.rowFailed.emit(r, "Cancelled")
                break
            except Exception as e:
                self.rowFailed.emit(r, f"✗ {e}")
                traceback.print_exc()
                fail += 1
        self.allDone.emit(ok, fail)


# ---------------------------------------------------------------- dialog
class BatchDialog(QDialog):
    openInEditor = Signal(str)        # project path

    def __init__(self, settings_fn: Callable[[], BatchSettings], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Batch - subtitle many videos")
        self.resize(1080, 640)
        self.setAcceptDrops(True)
        self.settings_fn = settings_fn
        self.jobs: List[Job] = []
        self.worker: Optional[BatchWorker] = None

        v = QVBoxLayout(self)
        intro = QLabel("Add your videos (or drag them here). Scripts are matched to videos by file name - "
                       "e.g.  EP02_Final.mp4  ↔  EP02_script.txt. Videos without a script use the audio.\n"
                       "Model, language, Hinglish, split, style and formats are taken from the "
                       "Generate / Style / Export tabs.")
        intro.setWordWrap(True)
        intro.setStyleSheet("color:#b9b8c8")
        v.addWidget(intro)

        bar = QHBoxLayout()
        for text, fn, tip in [("＋ Add videos...", self.add_videos_dialog, "Select one or many videos"),
                              ("📄 Add scripts...", self.add_scripts_dialog,
                               "Select script files - each is matched to its video by name"),
                              ("Set script for row...", self.set_script_dialog, "Pick a script file for the selected rows"),
                              ("Paste script for row...", self.paste_script, "Paste a script for the selected row"),
                              ("No script", self.clear_script, "Use the audio for the selected rows"),
                              ("Remove", self.remove_rows, "Remove the selected rows")]:
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch()
        v.addLayout(bar)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Video", "Script", "Mode", "Status"])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(C_VIDEO, QHeaderView.Stretch)
        h.setSectionResizeMode(C_SCRIPT, QHeaderView.Stretch)
        h.setSectionResizeMode(C_MODE, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(C_STATUS, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.cellDoubleClicked.connect(self._double)
        v.addWidget(self.table, 1)

        g = QGroupBox("Output")
        gl = QHBoxLayout(g)
        self.out_dir = QLineEdit()
        self.out_dir.setPlaceholderText("Next to each video")
        bdir = QPushButton("Folder...")
        bdir.clicked.connect(self._pick_dir)
        self.save_proj = QCheckBox("Save a project for each video (open later to review / fix)")
        self.save_proj.setChecked(True)
        self.burn = QCheckBox("Also burn subtitles into a new MP4")
        gl.addWidget(QLabel("Save to:"))
        gl.addWidget(self.out_dir, 1)
        gl.addWidget(bdir)
        gl.addWidget(self.save_proj)
        gl.addWidget(self.burn)
        v.addWidget(g)

        bottom = QHBoxLayout()
        self.overall = QProgressBar()
        self.overall.setRange(0, 1000)
        self.summary = QLabel("")
        self.summary.setStyleSheet("color:#9a9cab")
        self.btn_start = QPushButton("▶  Start batch")
        self.btn_start.setObjectName("primary")
        self.btn_start.clicked.connect(self.start)
        self.btn_cancel = QPushButton("Stop")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(lambda: self.worker and self.worker.cancel())
        bottom.addWidget(self.summary, 1)
        bottom.addWidget(self.overall, 1)
        bottom.addWidget(self.btn_start)
        bottom.addWidget(self.btn_cancel)
        v.addLayout(bottom)

    # ------------------------------------------------------------ rows
    def add_files(self, paths: List[str]):
        vids = [p for p in paths if Path(p).suffix.lower() in VIDEO_EXT
                and not Path(p).stem.endswith("_subtitled")]      # skip videos we made ourselves
        scripts = [p for p in paths if Path(p).suffix.lower() in SCRIPT_EXT]
        have = {j.video for j in self.jobs}
        for vpath in vids:
            if vpath in have:
                continue
            job = Job(vpath)
            sp = match_script(vpath, scripts) or match_script(vpath, scripts_near(vpath))
            if sp:
                job.script_path, job.mode = sp, MODE_ALIGN
            self.jobs.append(job)
            self._add_row(job)
        if scripts:
            self.attach_scripts(scripts)
        self._update_summary()

    def attach_scripts(self, scripts: List[str]):
        for r, job in enumerate(self.jobs):
            sp = match_script(job.video, scripts)
            if sp:
                job.script_path, job.script_text, job.mode = sp, "", MODE_ALIGN
                self._refresh_row(r)

    def _add_row(self, job: Job):
        r = self.table.rowCount()
        self.table.insertRow(r)
        mode = QComboBox()
        for label, m in MODES:
            mode.addItem(label, m)
        mode.currentIndexChanged.connect(lambda _i, r=r, cb=mode: self._mode_changed(r, cb))
        self.table.setCellWidget(r, C_MODE, mode)
        self._refresh_row(r)

    def _refresh_row(self, r: int):
        job = self.jobs[r]
        self.table.setItem(r, C_VIDEO, QTableWidgetItem("🎬 " + Path(job.video).name))
        self.table.item(r, C_VIDEO).setToolTip(job.video)
        if job.script_text:
            s = "📝 pasted script"
        elif job.script_path:
            s = "📄 " + Path(job.script_path).name
        else:
            s = "—  (uses the audio)"
        it = QTableWidgetItem(s)
        it.setToolTip(job.script_path or "Double-click to choose a script file")
        self.table.setItem(r, C_SCRIPT, it)
        cb = self.table.cellWidget(r, C_MODE)
        cb.blockSignals(True)
        cb.setCurrentIndex(cb.findData(job.mode))
        cb.blockSignals(False)
        st = QTableWidgetItem(job.status)
        if job.status.startswith("✓"):
            st.setForeground(QColor("#6ee7a8"))
        elif job.status.startswith(("✗", "⚠")):
            st.setForeground(QColor("#ff9b6b"))
        self.table.setItem(r, C_STATUS, st)

    def _mode_changed(self, r, cb):
        self.jobs[r].mode = cb.currentData()

    def _rows(self) -> List[int]:
        return sorted({i.row() for i in self.table.selectedIndexes()})

    # ------------------------------------------------------------ actions
    def add_videos_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Add videos", "",
                                                "Videos (" + " ".join("*" + e for e in sorted(VIDEO_EXT)) + ")")
        if files:
            self.add_files(files)

    def add_scripts_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Add scripts", "", "Scripts (*.txt *.docx *.md *.srt *.vtt)")
        if not files:
            return
        before = sum(1 for j in self.jobs if j.script_path)
        self.attach_scripts(files)
        after = sum(1 for j in self.jobs if j.script_path)
        unmatched = len(files) - (after - before)
        if unmatched > 0:
            QMessageBox.information(self, "Scripts", f"{after - before} script(s) matched by file name.\n"
                                    f"{unmatched} could not be matched - select a row and use "
                                    "'Set script for row...'.")
        self._update_summary()

    def set_script_dialog(self):
        rows = self._rows()
        if not rows:
            QMessageBox.information(self, "Script", "Select a row first.")
            return
        f, _ = QFileDialog.getOpenFileName(self, "Script for this video", str(Path(self.jobs[rows[0]].video).parent),
                                           "Scripts (*.txt *.docx *.md *.srt *.vtt)")
        if f:
            for r in rows:
                j = self.jobs[r]
                j.script_path, j.script_text, j.mode = f, "", MODE_ALIGN
                self._refresh_row(r)
        self._update_summary()

    def paste_script(self):
        rows = self._rows()
        if len(rows) != 1:
            QMessageBox.information(self, "Script", "Select one row first.")
            return
        d = QDialog(self)
        d.setWindowTitle("Paste script - " + Path(self.jobs[rows[0]].video).name)
        d.resize(620, 460)
        lay = QVBoxLayout(d)
        ed = QPlainTextEdit(self.jobs[rows[0]].script_text)
        lay.addWidget(ed)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        if d.exec() and ed.toPlainText().strip():
            j = self.jobs[rows[0]]
            j.script_text, j.script_path, j.mode = ed.toPlainText(), "", MODE_ALIGN
            self._refresh_row(rows[0])
        self._update_summary()

    def clear_script(self):
        for r in self._rows():
            j = self.jobs[r]
            j.script_path, j.script_text, j.mode = "", "", MODE_AUTO
            self._refresh_row(r)
        self._update_summary()

    def remove_rows(self):
        if self.worker and self.worker.isRunning():
            return
        for r in reversed(self._rows()):
            self.table.removeRow(r)
            del self.jobs[r]
        # rebuild mode-combo bindings (row numbers shifted)
        jobs = self.jobs
        self.jobs = []
        self.table.setRowCount(0)
        for j in jobs:
            self.jobs.append(j)
            self._add_row(j)
        self._update_summary()

    def _pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Save all outputs to")
        if d:
            self.out_dir.setText(d)

    def _double(self, r, c):
        job = self.jobs[r]
        if c == C_SCRIPT and not (self.worker and self.worker.isRunning()):
            self.table.selectRow(r)
            self.set_script_dialog()
        elif job.project_path and Path(job.project_path).exists():
            self.openInEditor.emit(job.project_path)

    def _update_summary(self):
        n = len(self.jobs)
        s = sum(1 for j in self.jobs if j.mode != MODE_AUTO)
        self.summary.setText(f"{n} video(s) · {s} with script · {n - s} from audio")

    # ------------------------------------------------------------ run
    def start(self):
        if self.worker and self.worker.isRunning():
            return
        todo = [r for r, j in enumerate(self.jobs) if not j.status.startswith("✓")]
        if not todo:
            QMessageBox.information(self, "Batch", "Add some videos first (or all are already done).")
            return
        missing = [Path(self.jobs[r].video).name for r in todo
                   if self.jobs[r].mode != MODE_AUTO and not (self.jobs[r].script_path or self.jobs[r].script_text)]
        if missing:
            QMessageBox.warning(self, "Batch", "These rows are set to use a script but have none:\n" +
                                "\n".join(missing))
            return
        cfg = self.settings_fn()
        if cfg is None:
            return
        if not cfg.formats and not self.save_proj.isChecked() and not self.burn.isChecked():
            QMessageBox.warning(self, "Batch", "Nothing to save - tick at least one format in the Export tab.")
            return
        cfg.out_dir = self.out_dir.text().strip()
        cfg.save_project = self.save_proj.isChecked()
        cfg.burn = self.burn.isChecked()
        for r in todo:
            self.jobs[r].status = "Waiting"
            self._refresh_row(r)
        self._todo = todo
        self._done_count = 0
        self.worker = BatchWorker(self.jobs, todo, cfg, self)
        self.worker.rowProgress.connect(self._on_progress)
        self.worker.rowDone.connect(self._on_row_done)
        self.worker.rowFailed.connect(self._on_row_failed)
        self.worker.allDone.connect(self._on_all_done)
        self.btn_start.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.overall.setValue(0)
        self.worker.start()

    def _on_progress(self, r, p, s):
        self.jobs[r].status = f"{int(p * 100):3d}%  {s[:80]}"
        self.table.setItem(r, C_STATUS, QTableWidgetItem(self.jobs[r].status))
        k = self._todo.index(r) if r in self._todo else 0
        self.overall.setValue(int(1000 * (k + p) / max(1, len(self._todo))))

    def _on_row_done(self, r, msg):
        self.jobs[r].status = msg
        self._refresh_row(r)

    def _on_row_failed(self, r, msg):
        self.jobs[r].status = msg if msg.startswith("✗") else "✗ " + msg
        self._refresh_row(r)

    def _on_all_done(self, ok, fail):
        self.btn_start.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.overall.setValue(1000)
        self.summary.setText(f"Finished: {ok} done, {fail} failed. Double-click a row to open it in the editor.")

    def closeEvent(self, e):
        if self.worker and self.worker.isRunning():
            if QMessageBox.question(self, "Batch", "A batch is running. Stop it and close?") != QMessageBox.Yes:
                e.ignore()
                return
            self.worker.cancel()
            self.worker.wait(5000)
        e.accept()

    # drag & drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = []
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if os.path.isdir(p):
                paths += [str(x) for x in Path(p).iterdir() if x.is_file()]
            elif p:
                paths.append(p)
        self.add_files(paths)
