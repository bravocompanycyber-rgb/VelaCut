# -*- coding: utf-8 -*-
"""VelaCut main window."""
import copy
import hashlib
import json
import math
import os
import subprocess
import sys
import time

from PyQt5.QtCore import QObject, QSettings, QSize, QThread, QTimer, QUrl, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QDesktopServices, QIcon, QKeySequence, QPixmap
from PyQt5.QtMultimedia import QMediaContent, QMediaPlayer
from PyQt5.QtMultimediaWidgets import QVideoWidget
from PyQt5.QtWidgets import (QAction, QApplication, QCheckBox, QColorDialog, QComboBox, QDialog,
                             QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                             QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                             QPlainTextEdit, QProgressBar, QProgressDialog, QPushButton, QScrollArea,
                             QSlider, QSplitter, QStackedWidget, QTabWidget, QTextBrowser, QToolButton,
                             QVBoxLayout, QWidget)

from . import APP_NAME, APP_TAGLINE, __version__, deps
from . import engine as E
from . import theme as T
from .timeline import Timeline

THUMBS = os.path.join(deps.DATA_DIR, "thumbs")
STILLS = os.path.join(deps.DATA_DIR, "stills")
RECOVERY = os.path.join(deps.DATA_DIR, "recovery.vcut")
for _d in (THUMBS, STILLS):
    try:
        os.makedirs(_d, exist_ok=True)
    except OSError:
        pass

FX_VISUAL = ("brightness", "contrast", "saturation", "gamma", "hue", "blur", "sharpen",
             "grayscale", "sepia", "negative", "vignette", "denoise")
FX_PRESETS = [
    ("Cinematic", dict(contrast=1.15, saturation=0.9, gamma=0.95, vignette=True)),
    ("Vivid", dict(saturation=1.6, contrast=1.1, sharpen=0.8)),
    ("Vintage", dict(sepia=True, vignette=True, contrast=1.05, brightness=-0.02)),
    ("Black & White", dict(grayscale=True, contrast=1.2)),
    ("Warm", dict(hue=-8, saturation=1.2, brightness=0.03)),
    ("Cool", dict(hue=12, saturation=1.1)),
    ("Dreamy", dict(blur=1.5, brightness=0.06, saturation=1.2)),
    ("Crisp", dict(sharpen=1.5, contrast=1.1, denoise=True)),
    ("Slow motion 0.5x", dict(speed=0.5)),
    ("Timelapse 4x", dict(speed=4.0)),
    ("Fade in + out", dict(fade_in=1.0, fade_out=1.0)),
    ("Reset all effects", None),
]
TITLE_PRESETS = [
    ("Big title", dict(size=12.0, y=50.0, box=False, text="Your Title")),
    ("Lower third", dict(size=5.5, x=14.0, y=86.0, box=True, text="Name Surname\nRole")),
    ("Subtitle", dict(size=5.0, y=92.0, box=True, text="Subtitle text")),
    ("Impact", dict(size=16.0, y=50.0, box=False, color="#00d4ff", text="BOOM")),
]
SLIDERS = [  # key, label, lo, hi, default, step, format, group
    ("speed", "Speed", 0.1, 8.0, 1.0, 0.05, "%.2fx", "TIMING & AUDIO"),
    ("volume", "Volume", 0.0, 3.0, 1.0, 0.05, "%.2f", "TIMING & AUDIO"),
    ("fade_in", "Fade in (s)", 0.0, 5.0, 0.0, 0.1, "%.1f", "TIMING & AUDIO"),
    ("fade_out", "Fade out (s)", 0.0, 5.0, 0.0, 0.1, "%.1f", "TIMING & AUDIO"),
    ("brightness", "Brightness", -0.5, 0.5, 0.0, 0.01, "%.2f", "COLOR"),
    ("contrast", "Contrast", 0.0, 2.0, 1.0, 0.01, "%.2f", "COLOR"),
    ("saturation", "Saturation", 0.0, 3.0, 1.0, 0.01, "%.2f", "COLOR"),
    ("gamma", "Gamma", 0.3, 3.0, 1.0, 0.01, "%.2f", "COLOR"),
    ("hue", "Hue shift", -180.0, 180.0, 0.0, 1.0, "%d", "COLOR"),
    ("blur", "Blur", 0.0, 20.0, 0.0, 0.1, "%.1f", "LOOK"),
    ("sharpen", "Sharpen", 0.0, 3.0, 0.0, 0.1, "%.1f", "LOOK"),
    ("zoom", "Zoom", 1.0, 3.0, 1.0, 0.01, "%.2fx", "LOOK"),
]
CHECKS = [("grayscale", "Black & white"), ("sepia", "Sepia"), ("negative", "Invert"), ("vignette", "Vignette"),
          ("mirror", "Mirror"), ("flip", "Flip vertical"), ("denoise", "Denoise"), ("fill", "Crop to fill frame"),
          ("mute", "Mute clip audio")]


# ------------------------------------------------------------------ small helpers
class Task(QThread):
    done = pyqtSignal(object)

    def __init__(self, fn):
        super(Task, self).__init__()
        self.fn = fn

    def run(self):
        try:
            r = self.fn()
        except Exception as e:  # reported to the GUI thread, never kills the app
            r = e
        self.done.emit(r)


class Bridge(QObject):
    progress = pyqtSignal(float, str)


class ExportThread(QThread):
    progress = pyqtSignal(float, str)
    finished_ = pyqtSignal(bool, str)

    def __init__(self):
        super(ExportThread, self).__init__()
        self.job = None

    def run(self):
        ok, msg = self.job.run()
        self.finished_.emit(ok, msg)


class ResetSlider(QSlider):
    reset = pyqtSignal()

    def mouseDoubleClickEvent(self, ev):
        self.reset.emit()


class Slider(QWidget):
    changed = pyqtSignal(float)
    pressed = pyqtSignal()

    def __init__(self, title, lo, hi, default, step, fmt):
        super(Slider, self).__init__()
        self.fmt, self.scale, self._quiet, self.default = fmt, 1.0 / step, False, default
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.lab = QLabel(title)
        self.lab.setFixedWidth(88)
        self.s = ResetSlider(Qt.Horizontal)
        self.s.reset.connect(self._reset)
        self.s.setRange(int(round(lo * self.scale)), int(round(hi * self.scale)))
        self.val = QLabel()
        self.val.setFixedWidth(46)
        self.val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        for w in (self.lab, self.s, self.val):
            lay.addWidget(w)
        self.s.valueChanged.connect(self._vc)
        self.s.sliderPressed.connect(self.pressed.emit)
        self.set(default)

    def value(self):
        return self.s.value() / self.scale

    def set(self, v):
        self._quiet = True
        self.s.setValue(int(round(v * self.scale)))
        self.val.setText(self.fmt % self.value())
        self._quiet = False

    def _vc(self, _v):
        self.val.setText(self.fmt % self.value())
        if not self._quiet:
            self.changed.emit(self.value())

    def _reset(self):
        self.set(self.default)
        self.changed.emit(self.default)


class StillLabel(QLabel):
    def __init__(self):
        super(StillLabel, self).__init__()
        self.pm = None
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 180)
        self.setStyleSheet("background:#000; border-radius:10px; color:#8b93aa; font-size:15px;")

    def set_pix(self, pm):
        self.pm = pm
        self._fit()

    def _fit(self):
        if self.pm is not None and not self.pm.isNull():
            self.setPixmap(self.pm.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, ev):
        self._fit()
        super(StillLabel, self).resizeEvent(ev)


def hline_label(text):
    l = QLabel(text)
    l.setObjectName("h")
    return l


def tbtn(icon_name, tip, fn, size=22, checkable=False):
    b = QToolButton()
    b.setIcon(T.icon(icon_name))
    b.setIconSize(QSize(size, size))
    b.setToolTip(tip)
    b.setFocusPolicy(Qt.NoFocus)
    b.clicked.connect(lambda _=False: fn())
    return b


def show_in_folder(path):
    try:
        if os.name == "nt":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))
    except Exception:
        pass


def read_doc(name):
    for base in (os.path.join(deps.RES_DIR, "docs"), deps.RES_DIR):
        p = os.path.join(base, name)
        if os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                return f.read()
    return "%s not found." % name


class DocDialog(QDialog):
    def __init__(self, parent, title, text):
        super(DocDialog, self).__init__(parent)
        self.setWindowTitle(title)
        self.resize(760, 620)
        lay = QVBoxLayout(self)
        tb = QTextBrowser()
        tb.setOpenExternalLinks(True)
        try:
            tb.setMarkdown(text)
        except AttributeError:
            tb.setPlainText(text)
        lay.addWidget(tb)
        b = QPushButton("Close")
        b.clicked.connect(self.accept)
        lay.addWidget(b, 0, Qt.AlignRight)


class ExportDialog(QDialog):
    def __init__(self, parent, project, default_path):
        super(ExportDialog, self).__init__(parent)
        self.project = project
        self.setWindowTitle("Export")
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.res = QComboBox()
        for name, short in E.PRESETS:
            w, h = E.out_size(project.get("canvas", "16:9"), short)
            self.res.addItem("%s  (%d x %d)" % (name, w, h), short)
        self.res.setCurrentIndex(2)
        self.fmt = QComboBox()
        for name, key in E.FORMATS:
            self.fmt.addItem(name, key)
        self.q = QComboBox()
        for name, key in E.QUALITIES:
            self.q.addItem(name, key)
        self.q.setCurrentIndex(2)
        self.fps = QComboBox()
        for name, v in (("Same as project", 0), ("24", 24), ("25", 25), ("30", 30), ("50", 50), ("60", 60)):
            self.fps.addItem(name, v)
        self.speed = QComboBox()
        for name, v in (("Fast encode", "fast"), ("Balanced", "balanced"), ("Smallest file (slow)", "small")):
            self.speed.addItem(name, v)
        self.speed.setCurrentIndex(1)
        self.hw = QCheckBox("Use GPU encoder when available (NVIDIA / Intel / AMD)")
        self.hw.setChecked(True)
        self.ln = QCheckBox("Normalize loudness (-16 LUFS, good for YouTube/social)")
        for lbl, w in (("Resolution", self.res), ("Format", self.fmt), ("Quality", self.q),
                       ("Frame rate", self.fps), ("Encoder speed", self.speed)):
            form.addRow(lbl, w)
        lay.addLayout(form)
        lay.addWidget(self.hw)
        lay.addWidget(self.ln)
        row = QHBoxLayout()
        self.path = QLineEdit(default_path)
        br = QPushButton("Browse...")
        br.clicked.connect(self.browse)
        row.addWidget(self.path, 1)
        row.addWidget(br)
        lay.addWidget(hline_label("SAVE TO"))
        lay.addLayout(row)
        self.fmt.currentIndexChanged.connect(self.fix_ext)
        btns = QHBoxLayout()
        btns.addStretch(1)
        c = QPushButton("Cancel")
        c.clicked.connect(self.reject)
        o = QPushButton("Export")
        o.setObjectName("primary")
        o.clicked.connect(self.accept)
        btns.addWidget(c)
        btns.addWidget(o)
        lay.addLayout(btns)

    def fix_ext(self):
        base = os.path.splitext(self.path.text())[0]
        self.path.setText(base + E.EXT[self.fmt.currentData()])

    def browse(self):
        ext = E.EXT[self.fmt.currentData()]
        p, _ = QFileDialog.getSaveFileName(self, "Export to", self.path.text(), "*%s" % ext)
        if p:
            if not p.lower().endswith(ext):
                p += ext
            self.path.setText(p)

    def settings(self):
        return dict(short=self.res.currentData(), fmt=self.fmt.currentData(), quality=self.q.currentData(),
                    fps=self.fps.currentData(), speed=self.speed.currentData(), hw=self.hw.isChecked(),
                    loudnorm=self.ln.isChecked())


# ------------------------------------------------------------------ main window
class MainWindow(QMainWindow):
    def __init__(self):
        super(MainWindow, self).__init__()
        self.setWindowTitle(APP_NAME)
        lp = os.path.join(deps.RES_DIR, "assets", "logo.png")
        if os.path.isfile(lp):
            self.setWindowIcon(QIcon(lp))
        self.resize(1480, 900)
        self.setAcceptDrops(True)
        self.settings = QSettings("VelaCut", "VelaCut")
        self.project = E.new_project()
        self.path = None
        self.dirty = False
        self.undo, self.redo = [], []
        self.media = {}
        self.sel = ("", -1)
        self.t = 0.0
        self.playing = False
        self.mode = "live"
        self.proxy_path = None
        self._loaded_id = None
        self._pending_seek = None
        self._last = time.monotonic()
        self._loading = False
        self._tasks = set()
        self._still_busy = self._still_dirty = False
        self._still_n = 0
        self._export = None

        self.player = QMediaPlayer(self, QMediaPlayer.VideoSurface)
        self.player.mediaStatusChanged.connect(self.on_media_status)
        self.video = QVideoWidget()
        self.video.setStyleSheet("background:#000;")
        self.player.setVideoOutput(self.video)

        self.build_ui()
        self.build_menus()
        self.clock = QTimer(self)
        self.clock.setInterval(33)
        self.clock.timeout.connect(self.tick)
        self.clock.start()
        self.still_timer = QTimer(self)
        self.still_timer.setSingleShot(True)
        self.still_timer.timeout.connect(self.request_still)
        self.autosave = QTimer(self)
        self.autosave.timeout.connect(self.do_autosave)
        self.autosave.start(60000)
        self.refresh_all()
        QTimer.singleShot(400, self.startup_checks)

    # ---- UI construction
    def build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(10, 8, 10, 6)
        outer.setSpacing(8)

        top = QHBoxLayout()
        logo = QLabel()
        lp = os.path.join(deps.RES_DIR, "assets", "logo.png")
        if os.path.isfile(lp):
            logo.setPixmap(QPixmap(lp).scaled(30, 30, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        name = QLabel('<span style="font-size:17px;font-weight:700;">%s</span> '
                      '<span style="color:%s;">%s</span>' % (APP_NAME, T.MUTED, APP_TAGLINE))
        top.addWidget(logo)
        top.addWidget(name)
        top.addSpacing(18)
        for ic, tip, fn in (("folder", "Open project (Ctrl+O)", self.open_project),
                            ("save", "Save project (Ctrl+S)", self.save_project),
                            ("undo", "Undo (Ctrl+Z)", self.do_undo), ("redo", "Redo (Ctrl+Y)", self.do_redo)):
            top.addWidget(tbtn(ic, tip, fn))
        top.addSpacing(14)
        top.addWidget(QLabel("Canvas"))
        self.canvas = QComboBox()
        for k in E.CANVASES:
            self.canvas.addItem(k)
        self.canvas.currentTextChanged.connect(self.on_canvas)
        top.addWidget(self.canvas)
        top.addWidget(QLabel("FPS"))
        self.fpsbox = QComboBox()
        for v in (24, 25, 30, 50, 60):
            self.fpsbox.addItem(str(v), v)
        self.fpsbox.currentIndexChanged.connect(self.on_fps)
        top.addWidget(self.fpsbox)
        top.addStretch(1)
        prev = QPushButton("  Render preview")
        prev.setIcon(T.icon("play"))
        prev.setToolTip("Render a fast low-res preview with all effects, titles and music (Ctrl+R)")
        prev.setFocusPolicy(Qt.NoFocus)
        prev.clicked.connect(lambda _=False: self.render_preview())
        exp = QPushButton("  Export")
        exp.setObjectName("primary")
        exp.setIcon(T.icon("export", "#07080c"))
        exp.setFocusPolicy(Qt.NoFocus)
        exp.clicked.connect(lambda _=False: self.export())
        top.addWidget(prev)
        top.addWidget(exp)
        outer.addLayout(top)

        vs = QSplitter(Qt.Vertical)
        hs = QSplitter(Qt.Horizontal)
        hs.addWidget(self.build_left())
        hs.addWidget(self.build_viewer())
        hs.addWidget(self.build_inspector())
        hs.setSizes([300, 760, 360])
        hs.setStretchFactor(1, 1)
        vs.addWidget(hs)
        vs.addWidget(self.build_timeline_panel())
        vs.setSizes([620, 260])
        vs.setStretchFactor(0, 1)
        outer.addWidget(vs, 1)

        self.sbar_prog = QProgressBar()
        self.sbar_prog.setFixedWidth(220)
        self.sbar_prog.hide()
        self.info_lbl = QLabel("")
        self.statusBar().addPermanentWidget(self.sbar_prog)
        self.statusBar().addPermanentWidget(self.info_lbl)
        self.statusBar().showMessage("Drop videos, photos or music anywhere to begin.")

    def build_left(self):
        tabs = QTabWidget()
        # media
        m = QWidget()
        ml = QVBoxLayout(m)
        row = QHBoxLayout()
        imp = QPushButton(" Import")
        imp.setIcon(T.icon("plus"))
        imp.setFocusPolicy(Qt.NoFocus)
        imp.clicked.connect(lambda _=False: self.import_dialog())
        add = QPushButton(" Add to timeline")
        add.setFocusPolicy(Qt.NoFocus)
        add.clicked.connect(lambda _=False: self.add_selected_media())
        row.addWidget(imp)
        row.addWidget(add)
        ml.addLayout(row)
        self.bin = QListWidget()
        self.bin.setViewMode(QListWidget.IconMode)
        self.bin.setIconSize(QSize(128, 72))
        self.bin.setResizeMode(QListWidget.Adjust)
        self.bin.setMovement(QListWidget.Static)
        self.bin.setSpacing(6)
        self.bin.setWordWrap(True)
        self.bin.setSelectionMode(QListWidget.ExtendedSelection)
        self.bin.itemDoubleClicked.connect(lambda it: self.add_media_to_timeline(it.data(Qt.UserRole)))
        ml.addWidget(self.bin, 1)
        hint = QLabel("Double-click a clip to add it. Videos, photos and music all work.")
        hint.setWordWrap(True)
        hint.setObjectName("h")
        ml.addWidget(hint)
        tabs.addTab(m, "Media")
        # effects
        e = QWidget()
        el = QVBoxLayout(e)
        el.addWidget(hline_label("ONE-CLICK LOOKS (applies to selected clip)"))
        for nm, fx in FX_PRESETS:
            b = QPushButton(nm)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _=False, f=fx: self.apply_preset(f))
            el.addWidget(b)
        el.addStretch(1)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(e)
        tabs.addTab(sc, "Effects")
        # titles
        t = QWidget()
        tl = QVBoxLayout(t)
        tl.addWidget(hline_label("ADD A TITLE AT THE PLAYHEAD"))
        for nm, d in TITLE_PRESETS:
            b = QPushButton(nm)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _=False, dd=d: self.add_title(dd))
            tl.addWidget(b)
        am = QPushButton(" Add music / audio track")
        am.setIcon(T.icon("music"))
        am.setFocusPolicy(Qt.NoFocus)
        am.clicked.connect(lambda _=False: self.add_music())
        tl.addSpacing(10)
        tl.addWidget(hline_label("AUDIO"))
        tl.addWidget(am)
        tl.addStretch(1)
        tabs.addTab(t, "Titles")
        return tabs

    def build_viewer(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        self.still = StillLabel()
        self.still.setText("Drop media here to start editing")
        self.stack.addWidget(self.video)
        self.stack.addWidget(self.still)
        self.stack.setCurrentIndex(1)
        lay.addWidget(self.stack, 1)
        self.seekbar = QSlider(Qt.Horizontal)
        self.seekbar.setRange(0, 10000)
        self.seekbar.valueChanged.connect(self.on_seekbar)
        lay.addWidget(self.seekbar)
        row = QHBoxLayout()
        self.time_lbl = QLabel("00:00.00 / 00:00.00")
        self.time_lbl.setObjectName("time")
        row.addWidget(self.time_lbl)
        row.addStretch(1)
        self.btn_play = tbtn("play", "Play / Pause (Space)", self.toggle_play, 28)
        row.addWidget(tbtn("prev", "Go to start (Home)", lambda: self.set_time(0, stop=True), 24))
        row.addWidget(self.btn_play)
        row.addWidget(tbtn("next", "Go to end (End)", lambda: self.set_time(E.total_duration(self.project), stop=True), 24))
        row.addStretch(1)
        self.vol_info = QLabel("")
        row.addWidget(self.vol_info)
        lay.addLayout(row)
        return w

    def build_inspector(self):
        self.insp = QStackedWidget()
        self.insp.addWidget(self._page_none())
        self.insp.addWidget(self._page_clip())
        self.insp.addWidget(self._page_text())
        self.insp.addWidget(self._page_audio())
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(self.insp)
        sc.setMinimumWidth(320)
        return sc

    def _page_none(self):
        w = QLabel("Select a clip, title or audio block on the timeline to edit it.\n\n"
                   "Tips:\n- Drag clips to reorder\n- Drag clip edges to trim\n- S splits at the playhead\n"
                   "- Ctrl + mouse wheel zooms\n- Double-click a slider to reset it")
        w.setWordWrap(True)
        w.setAlignment(Qt.AlignTop)
        w.setObjectName("h")
        return w

    def _slider_group(self, lay, group, store):
        lay.addWidget(hline_label(group))
        for key, title, lo, hi, dflt, step, fmt, g in SLIDERS:
            if g != group:
                continue
            s = Slider(title, lo, hi, dflt, step, fmt)
            s.pressed.connect(self.push_undo)
            s.changed.connect(lambda v, k=key, sl=s: self.on_fx(k, v, sl))
            lay.addWidget(s)
            store[key] = s

    def _page_clip(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.clip_title = QLabel("")
        self.clip_title.setWordWrap(True)
        lay.addWidget(self.clip_title)
        form = QFormLayout()
        self.in_spin, self.out_spin = QDoubleSpinBox(), QDoubleSpinBox()
        for sp in (self.in_spin, self.out_spin):
            sp.setDecimals(2)
            sp.setSingleStep(0.1)
            sp.setRange(0, 86400 * 3)
            sp.setSuffix(" s")
        self.in_spin.valueChanged.connect(lambda v: self.on_trim("in", v))
        self.out_spin.valueChanged.connect(lambda v: self.on_trim("out", v))
        form.addRow("Start (source)", self.in_spin)
        form.addRow("End (source)", self.out_spin)
        lay.addLayout(form)
        self.sl = {}
        for g in ("TIMING & AUDIO", "COLOR", "LOOK"):
            self._slider_group(lay, g, self.sl)
        lay.addWidget(hline_label("TOOLS"))
        self.rot = QComboBox()
        for d in (0, 90, 180, 270):
            self.rot.addItem("Rotate %d" % d if d else "No rotation", d)
        self.rot.currentIndexChanged.connect(self.on_rotate)
        lay.addWidget(self.rot)
        self.chk = {}
        for key, label in CHECKS:
            c = QCheckBox(label)
            c.toggled.connect(lambda v, k=key: self.on_check(k, v))
            lay.addWidget(c)
            self.chk[key] = c
        row = QHBoxLayout()
        for ic, tip, fn in (("cut", "Split at playhead (S)", self.split), ("copy", "Duplicate (Ctrl+D)", self.duplicate),
                            ("trash", "Delete (Del)", self.delete_selected)):
            row.addWidget(tbtn(ic, tip, fn))
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        return w

    def _page_text(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(hline_label("TITLE TEXT"))
        self.txt = QPlainTextEdit()
        self.txt.setFixedHeight(80)
        self.txt.textChanged.connect(self.on_text)
        lay.addWidget(self.txt)
        form = QFormLayout()
        self.t_start, self.t_end = QDoubleSpinBox(), QDoubleSpinBox()
        for sp in (self.t_start, self.t_end):
            sp.setRange(0, 86400)
            sp.setDecimals(2)
            sp.setSingleStep(0.1)
            sp.setSuffix(" s")
        self.t_start.valueChanged.connect(lambda v: self.on_text_num("start", v))
        self.t_end.valueChanged.connect(lambda v: self.on_text_num("end", v))
        form.addRow("Appears at", self.t_start)
        form.addRow("Disappears at", self.t_end)
        lay.addLayout(form)
        self.tsl = {}
        for key, title, lo, hi, d, step, fmt in (("size", "Size", 2, 30, 7, 0.5, "%.1f"), ("x", "Horizontal", 0, 100, 50, 1, "%d"),
                                                  ("y", "Vertical", 0, 100, 85, 1, "%d")):
            s = Slider(title, lo, hi, d, step, fmt)
            s.pressed.connect(self.push_undo)
            s.changed.connect(lambda v, k=key, sl=s: self.on_text_num(k, v, sl))
            lay.addWidget(s)
            self.tsl[key] = s
        self.color_btn = QPushButton("Text color...")
        self.color_btn.clicked.connect(lambda _=False: self.pick_color())
        lay.addWidget(self.color_btn)
        self.t_box = QCheckBox("Dark box behind text")
        self.t_box.toggled.connect(lambda v: self.on_text_num("box", v))
        lay.addWidget(self.t_box)
        row = QHBoxLayout()
        row.addWidget(tbtn("trash", "Delete title (Del)", self.delete_selected))
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        return w

    def _page_audio(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.a_title = QLabel("")
        self.a_title.setWordWrap(True)
        lay.addWidget(self.a_title)
        form = QFormLayout()
        self.a_start, self.a_in, self.a_out = QDoubleSpinBox(), QDoubleSpinBox(), QDoubleSpinBox()
        for sp in (self.a_start, self.a_in, self.a_out):
            sp.setRange(0, 86400)
            sp.setDecimals(2)
            sp.setSingleStep(0.1)
            sp.setSuffix(" s")
        self.a_start.valueChanged.connect(lambda v: self.on_audio("start", v))
        self.a_in.valueChanged.connect(lambda v: self.on_audio("in", v))
        self.a_out.valueChanged.connect(lambda v: self.on_audio("out", v))
        form.addRow("Starts on timeline", self.a_start)
        form.addRow("Audio start", self.a_in)
        form.addRow("Audio end", self.a_out)
        lay.addLayout(form)
        self.a_vol = Slider("Volume", 0, 2, 1, 0.05, "%.2f")
        self.a_vol.pressed.connect(self.push_undo)
        self.a_vol.changed.connect(lambda v: self.on_audio("volume", v, self.a_vol))
        lay.addWidget(self.a_vol)
        row = QHBoxLayout()
        row.addWidget(tbtn("trash", "Delete audio (Del)", self.delete_selected))
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        return w

    def build_timeline_panel(self):
        w = QFrame()
        w.setObjectName("card")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 6, 8, 6)
        bar = QHBoxLayout()
        for ic, tip, fn in (("cut", "Split at playhead (S)", self.split), ("copy", "Duplicate (Ctrl+D)", self.duplicate),
                            ("trash", "Delete (Del)", self.delete_selected), ("text", "Add title (T)", lambda: self.add_title(TITLE_PRESETS[0][1])),
                            ("music", "Add music", self.add_music)):
            bar.addWidget(tbtn(ic, tip, fn))
        bar.addStretch(1)
        bar.addWidget(tbtn("zoomout", "Zoom out (-)", lambda: self.timeline.set_zoom(self.timeline.pps / 1.3)))
        bar.addWidget(tbtn("zoomin", "Zoom in (+)", lambda: self.timeline.set_zoom(self.timeline.pps * 1.3)))
        lay.addLayout(bar)
        self.timeline = Timeline()
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.timeline)
        self.scroll.setWidgetResizable(False)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.timeline.scroll = self.scroll
        self.timeline.seek.connect(self.on_timeline_seek)
        self.timeline.selected.connect(self.select)
        self.timeline.editStarted.connect(self.push_undo)
        self.timeline.edited.connect(lambda: self.after_edit(True))
        lay.addWidget(self.scroll, 1)
        return w

    def act(self, menu, text, fn, keys=None, icon=None):
        a = QAction(text, self)
        if keys:
            a.setShortcut(QKeySequence(keys))
        if icon:
            a.setIcon(T.icon(icon))
        a.triggered.connect(lambda _=False, f=fn: f())
        menu.addAction(a)
        return a

    def build_menus(self):
        mb = self.menuBar()
        f = mb.addMenu("&File")
        self.act(f, "New project", self.new_project, "Ctrl+N")
        self.act(f, "Open project...", self.open_project, "Ctrl+O")
        self.act(f, "Save", self.save_project, "Ctrl+S")
        self.act(f, "Save as...", self.save_as, "Ctrl+Shift+S")
        f.addSeparator()
        self.act(f, "Import media...", self.import_dialog, "Ctrl+I")
        self.act(f, "Export...", self.export, "Ctrl+E")
        f.addSeparator()
        self.act(f, "Quit", self.close, "Ctrl+Q")
        e = mb.addMenu("&Edit")
        self.a_undo = self.act(e, "Undo", self.do_undo, "Ctrl+Z")
        self.a_redo = self.act(e, "Redo", self.do_redo, "Ctrl+Y")
        e.addSeparator()
        self.act(e, "Split at playhead", self.split, "S")
        self.act(e, "Duplicate", self.duplicate, "Ctrl+D")
        self.act(e, "Delete", self.delete_selected, "Delete")
        self.act(e, "Add title", lambda: self.add_title(TITLE_PRESETS[0][1]), "T")
        self.act(e, "Add music...", self.add_music, "M")
        pl = mb.addMenu("&Playback")
        self.act(pl, "Play / Pause", self.toggle_play, "Space")
        self.act(pl, "Render preview (with effects)", self.render_preview, "Ctrl+R")
        self.act(pl, "Frame back", lambda: self.step(-1.0 / self.project["fps"]), "Left")
        self.act(pl, "Frame forward", lambda: self.step(1.0 / self.project["fps"]), "Right")
        self.act(pl, "Back 1 second", lambda: self.step(-1), "Shift+Left")
        self.act(pl, "Forward 1 second", lambda: self.step(1), "Shift+Right")
        self.act(pl, "Go to start", lambda: self.set_time(0, stop=True), "Home")
        self.act(pl, "Go to end", lambda: self.set_time(E.total_duration(self.project), stop=True), "End")
        v = mb.addMenu("&View")
        self.act(v, "Zoom in", lambda: self.timeline.set_zoom(self.timeline.pps * 1.3), "=")
        self.act(v, "Zoom out", lambda: self.timeline.set_zoom(self.timeline.pps / 1.3), "-")
        self.act(v, "Fit timeline", self.fit_zoom, "Ctrl+0")
        tl = mb.addMenu("&Tools")
        self.act(tl, "Check / download components (FFmpeg)...", lambda: self.startup_checks(force=True))
        self.act(tl, "Open data & log folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(deps.DATA_DIR)))
        h = mb.addMenu("&Help")
        self.act(h, "How to use", lambda: DocDialog(self, "How to use VelaCut", read_doc("HOWTO.md")).exec_(), "F1")
        self.act(h, "FAQ", lambda: DocDialog(self, "FAQ", read_doc("FAQ.md")).exec_())
        self.act(h, "About VelaCut", self.about)

    # ---- startup, dependencies, recovery
    def startup_checks(self, force=False):
        if not deps.have_ffmpeg():
            r = QMessageBox.question(self, "One-time setup",
                                     "VelaCut needs FFmpeg (the free video engine) to import and export.\n\n"
                                     "Download it now? (about 80 MB, one time only)")
            if r == QMessageBox.Yes:
                self.download_ffmpeg()
            return
        if force:
            QMessageBox.information(self, "Components", "All components are installed:\n%s" % deps.ffmpeg())
            return
        if os.path.isfile(RECOVERY):
            r = QMessageBox.question(self, "Recover project",
                                     "VelaCut did not close normally last time.\nRestore your unsaved work?")
            if r == QMessageBox.Yes:
                try:
                    self.load_into(E.load_project(RECOVERY), None)
                    self.dirty = True
                    self.update_title()
                except Exception as e:
                    QMessageBox.warning(self, "Recover", "Could not restore: %s" % e)
            try:
                os.remove(RECOVERY)
            except OSError:
                pass

    def download_ffmpeg(self):
        dlg = QProgressDialog("Preparing...", None, 0, 1000, self)
        dlg.setWindowTitle("Downloading FFmpeg")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        br = Bridge()
        br.progress.connect(lambda f, t: (dlg.setValue(int(f * 1000)), dlg.setLabelText(t)))
        task = Task(lambda: deps.download_ffmpeg(br.progress.emit))

        def done(r):
            dlg.close()
            ok, msg = r if isinstance(r, tuple) else (False, str(r))
            (QMessageBox.information if ok else QMessageBox.warning)(self, "FFmpeg", msg)
        dlg.show()
        self.start_task(task, done)
        self._bridge = br

    def do_autosave(self):
        if self.dirty and self.project["clips"]:
            try:
                E.save_project(self.project, RECOVERY)
            except Exception:
                pass

    def start_task(self, task, cb=None):
        self._tasks.add(task)
        if cb:
            task.done.connect(cb)
        task.finished.connect(lambda t=task: self._tasks.discard(t))
        task.start()

    # ---- project file ops
    def update_title(self):
        n = os.path.basename(self.path) if self.path else "Untitled"
        self.setWindowTitle("%s%s - %s" % (n, " *" if self.dirty else "", APP_NAME))

    def confirm_discard(self):
        if not self.dirty:
            return True
        r = QMessageBox.question(self, "Unsaved changes", "Save changes to this project first?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save_project()
        return r == QMessageBox.Discard

    def load_into(self, project, path):
        self.pause()
        self.project, self.path, self.dirty = project, path, False
        self.undo, self.redo = [], []
        self.sel = ("", -1)
        self.t = 0.0
        self.invalidate_proxy()
        for c in project["clips"]:
            self.media.setdefault(c["path"], {"kind": c["kind"], "duration": c["media_dur"], "has_audio": c["has_audio"],
                                              "width": 0, "height": 0, "fps": 30})
        self.start_thumbs([c["path"] for c in project["clips"]])
        self.refresh_all()

    def new_project(self):
        if self.confirm_discard():
            self.load_into(E.new_project(), None)

    def open_project(self):
        if not self.confirm_discard():
            return
        p, _ = QFileDialog.getOpenFileName(self, "Open project", self.settings.value("dir", ""), "VelaCut project (*.vcut)")
        if p:
            try:
                proj = E.load_project(p)
                self.load_into(proj, p)
                gone = E.missing_files(proj)
                if gone:
                    QMessageBox.warning(self, "Missing files", "Some media moved or was deleted:\n" + "\n".join(gone[:8]))
            except Exception as e:
                QMessageBox.warning(self, "Open", "Could not open project:\n%s" % e)

    def save_project(self):
        if not self.path:
            return self.save_as()
        try:
            E.save_project(self.project, self.path)
            self.dirty = False
            self.update_title()
            self.statusBar().showMessage("Saved " + self.path, 4000)
            return True
        except Exception as e:
            QMessageBox.warning(self, "Save", "Could not save:\n%s" % e)
            return False

    def save_as(self):
        p, _ = QFileDialog.getSaveFileName(self, "Save project", self.settings.value("dir", ""), "VelaCut project (*.vcut)")
        if not p:
            return False
        if not p.lower().endswith(".vcut"):
            p += ".vcut"
        self.path = p
        self.settings.setValue("dir", os.path.dirname(p))
        return self.save_project()

    # ---- undo
    def push_undo(self):
        self.undo.append(json.dumps(self.project))
        del self.undo[:-120]
        self.redo = []
        self.dirty = True
        self.update_title()

    def _restore(self, snap):
        self.project = json.loads(snap)
        self.sel = ("", -1)
        self.after_edit(True)

    def do_undo(self):
        if self.undo:
            self.redo.append(json.dumps(self.project))
            self._restore(self.undo.pop())

    def do_redo(self):
        if self.redo:
            self.undo.append(json.dumps(self.project))
            self._restore(self.redo.pop())

    # ---- refresh
    def refresh_all(self):
        self.canvas.blockSignals(True)
        self.canvas.setCurrentText(self.project.get("canvas", "16:9"))
        self.canvas.blockSignals(False)
        self.fpsbox.blockSignals(True)
        i = self.fpsbox.findData(int(self.project.get("fps", 30)))
        self.fpsbox.setCurrentIndex(i if i >= 0 else 2)
        self.fpsbox.blockSignals(False)
        self.after_edit(False)
        self.update_title()

    def after_edit(self, refresh_inspector=True):
        self.invalidate_proxy()
        self.timeline.set_project(self.project)
        self.timeline.set_selection(*self.sel)
        if self.sel[1] >= len(self.cur_list()):
            self.sel = ("", -1)
            self.timeline.set_selection("", -1)
        if refresh_inspector:
            self.refresh_inspector()
        total = E.total_duration(self.project)
        self.t = min(self.t, total)
        self.update_time_ui()
        self.info_lbl.setText("%d clip(s)   %s total" % (len(self.project["clips"]), E.fmt_time(total)))
        self.a_undo.setEnabled(bool(self.undo))
        self.a_redo.setEnabled(bool(self.redo))
        self.dirty = self.dirty or bool(self.undo)
        self.update_title()
        self.still_timer.start(140)

    def cur_list(self):
        k = self.sel[0]
        return self.project[{"clip": "clips", "text": "texts", "audio": "audio"}[k]] if k else []

    def cur_item(self):
        lst = self.cur_list()
        return lst[self.sel[1]] if 0 <= self.sel[1] < len(lst) else None

    def select(self, kind, idx):
        self.sel = (kind, idx)
        self.timeline.set_selection(kind, idx)
        self.refresh_inspector()

    def refresh_inspector(self):
        it = self.cur_item()
        self._loading = True
        try:
            kind = self.sel[0] if it is not None else ""
            self.insp.setCurrentIndex({"": 0, "clip": 1, "text": 2, "audio": 3}[kind])
            if kind == "clip":
                fx = E.fx_of(it)
                self.clip_title.setText("<b>%s</b><br><span style='color:%s'>%s</span>" % (
                    os.path.basename(it["path"]), T.MUTED, it["kind"]))
                img = it["kind"] == "image"
                self.in_spin.setEnabled(not img)
                self.in_spin.setValue(it["in"])
                self.out_spin.setRange(0.1, 86400 * 3 if img else max(0.2, it["media_dur"]))
                self.out_spin.setValue(it["out"])
                for k, s in self.sl.items():
                    s.set(fx[k])
                    s.setEnabled(not (img and k in ("speed", "volume")))
                for k, c in self.chk.items():
                    c.setChecked(bool(fx[k]))
                self.rot.setCurrentIndex(max(0, self.rot.findData(int(fx["rotate"]) % 360)))
            elif kind == "text":
                if self.txt.toPlainText() != it["text"]:
                    self.txt.setPlainText(it["text"])
                self.t_start.setValue(it["start"])
                self.t_end.setValue(it["end"])
                for k, s in self.tsl.items():
                    s.set(it[k])
                self.t_box.setChecked(bool(it.get("box", True)))
            elif kind == "audio":
                self.a_title.setText("<b>%s</b>" % it["name"])
                self.a_start.setValue(it["start"])
                self.a_in.setValue(it["in"])
                self.a_out.setValue(it["out"])
                self.a_vol.set(it.get("volume", 1.0))
        finally:
            self._loading = False

    # ---- inspector handlers
    def _touch(self, refresh=False):
        self.dirty = True
        self.invalidate_proxy()
        self.timeline.resize_to_content()
        self.timeline.update()
        total = E.total_duration(self.project)
        self.info_lbl.setText("%d clip(s)   %s total" % (len(self.project["clips"]), E.fmt_time(total)))
        self.update_time_ui()
        self.update_title()
        if refresh:
            self.refresh_inspector()
        self.still_timer.start(180)

    def _pre(self, slider=None):
        if slider is None or not slider.s.isSliderDown():
            self.push_undo()

    def on_fx(self, key, v, slider):
        it = self.cur_item()
        if self._loading or it is None or self.sel[0] != "clip":
            return
        self._pre(slider)
        it["fx"][key] = float(v)
        self._touch()

    def on_check(self, key, v):
        it = self.cur_item()
        if self._loading or it is None or self.sel[0] != "clip":
            return
        self.push_undo()
        it["fx"][key] = bool(v)
        self._touch()

    def on_rotate(self, _i):
        it = self.cur_item()
        if self._loading or it is None or self.sel[0] != "clip":
            return
        self.push_undo()
        it["fx"]["rotate"] = int(self.rot.currentData())
        self._touch()

    def on_trim(self, which, v):
        it = self.cur_item()
        if self._loading or it is None or self.sel[0] != "clip":
            return
        self.push_undo()
        if which == "in":
            it["in"] = min(float(v), it["out"] - 0.1)
        else:
            it["out"] = max(float(v), it["in"] + 0.1)
        self._touch(True)

    def on_text(self):
        it = self.cur_item()
        if self._loading or it is None or self.sel[0] != "text":
            return
        if it["text"] != self.txt.toPlainText():
            self.push_undo()
            it["text"] = self.txt.toPlainText()
            self._touch()

    def on_text_num(self, key, v, slider=None):
        it = self.cur_item()
        if self._loading or it is None or self.sel[0] != "text":
            return
        self._pre(slider)
        if key == "start":
            ln = it["end"] - it["start"]
            it["start"] = float(v)
            it["end"] = it["start"] + ln
        elif key == "end":
            it["end"] = max(float(v), it["start"] + 0.2)
        elif key == "box":
            it["box"] = bool(v)
        else:
            it[key] = float(v)
        self._touch(key in ("start", "end"))

    def pick_color(self):
        it = self.cur_item()
        if it is None or self.sel[0] != "text":
            return
        c = QColorDialog.getColor(QColor(it.get("color", "#ffffff")), self, "Text color")
        if c.isValid():
            self.push_undo()
            it["color"] = c.name()
            self._touch()

    def on_audio(self, key, v, slider=None):
        it = self.cur_item()
        if self._loading or it is None or self.sel[0] != "audio":
            return
        self._pre(slider)
        it[key] = float(v)
        if it["out"] < it["in"] + 0.1:
            it["out"] = it["in"] + 0.1
        self._touch(key in ("in", "out"))

    def on_canvas(self, text):
        if text and text != self.project.get("canvas"):
            self.push_undo()
            self.project["canvas"] = text
            self._touch()

    def on_fps(self, _i):
        v = self.fpsbox.currentData()
        if v and v != self.project.get("fps"):
            self.push_undo()
            self.project["fps"] = int(v)
            self._touch()

    def apply_preset(self, fx):
        it = self.cur_item()
        if it is None or self.sel[0] != "clip":
            self.statusBar().showMessage("Select a clip on the timeline first.", 3000)
            return
        self.push_undo()
        if fx is None:
            it["fx"] = dict(E.DEFAULT_FX)
        else:
            for k in FX_VISUAL:
                it["fx"][k] = E.DEFAULT_FX[k]
            it["fx"].update(fx)
        self.after_edit(True)

    # ---- importing
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        self.import_files(paths, add=True)

    def import_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Import media", self.settings.value("dir", ""), E.MEDIA_FILTER)
        if files:
            self.settings.setValue("dir", os.path.dirname(files[0]))
            self.import_files(files, add=False)

    def import_files(self, paths, add=False):
        expanded = []
        for p in paths:
            if os.path.isdir(p):
                for n in sorted(os.listdir(p)):
                    fp = os.path.join(p, n)
                    if os.path.isfile(fp):
                        expanded.append(fp)
            elif os.path.isfile(p):
                expanded.append(p)
        if not expanded:
            return
        if not deps.have_ffmpeg():
            self.startup_checks()
            return
        self.statusBar().showMessage("Importing %d file(s)..." % len(expanded))

        def job(paths=expanded):
            res = []
            for pth in paths:
                try:
                    info = E.probe(pth)
                    th = None
                    if info["kind"] != "audio":
                        key = hashlib.md5((pth + str(os.path.getmtime(pth))).encode("utf-8", "replace")).hexdigest()
                        th = os.path.join(THUMBS, key + ".jpg")
                        if not os.path.isfile(th):
                            E.make_thumb(pth, info["kind"], info["duration"], th)
                        th = th if os.path.isfile(th) else None
                    res.append((pth, info, th, None))
                except Exception as e:
                    res.append((pth, None, None, str(e)))
            return res

        self.start_task(Task(job), lambda r, a=add: self.imported(r, a))

    def imported(self, res, add):
        if isinstance(res, Exception):
            QMessageBox.warning(self, "Import", str(res))
            return
        bad = []
        for pth, info, th, err in res:
            if err or not info:
                bad.append("%s: %s" % (os.path.basename(pth), err))
                continue
            self.media[pth] = info
            if th:
                self.timeline.thumbs[pth] = QPixmap(th).scaledToHeight(60, Qt.SmoothTransformation)
            self.add_bin_item(pth, info, th)
            if add:
                self.add_media_to_timeline(pth)
        self.statusBar().showMessage("Imported %d file(s)." % (len(res) - len(bad)), 4000)
        if bad:
            QMessageBox.warning(self, "Some files could not be imported", "\n".join(bad[:10]))
        self.timeline.update()

    def add_bin_item(self, pth, info, th):
        for i in range(self.bin.count()):
            if self.bin.item(i).data(Qt.UserRole) == pth:
                return
        it = QListWidgetItem(os.path.basename(pth))
        it.setData(Qt.UserRole, pth)
        it.setToolTip("%s\n%s  %s  %dx%d" % (pth, info["kind"], E.fmt_time(info["duration"]), info["width"], info["height"]))
        it.setIcon(QIcon(th) if th else T.icon("music" if info["kind"] == "audio" else "film", T.MUTED, 64))
        self.bin.addItem(it)

    def start_thumbs(self, paths):
        def job():
            out = {}
            for p in paths:
                try:
                    if os.path.isfile(p):
                        info = E.probe(p)
                        key = hashlib.md5((p + str(os.path.getmtime(p))).encode("utf-8", "replace")).hexdigest()
                        th = os.path.join(THUMBS, key + ".jpg")
                        if not os.path.isfile(th):
                            E.make_thumb(p, info["kind"], info["duration"], th)
                        if os.path.isfile(th):
                            out[p] = th
                except Exception:
                    continue
            return out

        def done(r):
            if isinstance(r, dict):
                for p, th in r.items():
                    self.timeline.thumbs[p] = QPixmap(th).scaledToHeight(60, Qt.SmoothTransformation)
                self.timeline.update()
        if paths and deps.have_ffmpeg():
            self.start_task(Task(job), done)

    def add_selected_media(self):
        items = self.bin.selectedItems()
        if not items:
            self.statusBar().showMessage("Select media in the bin first (or double-click it).", 3000)
        for it in items:
            self.add_media_to_timeline(it.data(Qt.UserRole))

    def add_media_to_timeline(self, path):
        info = self.media.get(path)
        if info is None:
            try:
                info = E.probe(path)
                self.media[path] = info
            except Exception as e:
                QMessageBox.warning(self, "Add", str(e))
                return
        self.push_undo()
        if info["kind"] == "audio":
            self.project["audio"].append(E.new_audio(path, info, self.t))
            self.sel = ("audio", len(self.project["audio"]) - 1)
        else:
            if not self.project["clips"] and info["width"] and info["height"]:
                r = info["width"] / float(info["height"])
                self.project["canvas"] = min(E.CANVASES, key=lambda k: abs(math.log(r / (E.CANVASES[k][0] / float(E.CANVASES[k][1])))))
                self.project["fps"] = min((24, 25, 30, 50, 60), key=lambda f: abs(f - info["fps"]))
                self.refresh_all()
            self.project["clips"].append(E.new_clip(path, info))
            self.sel = ("clip", len(self.project["clips"]) - 1)
        self.after_edit(True)

    def add_music(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Add music / audio", self.settings.value("dir", ""),
                                                "Audio (*.mp3 *.wav *.aac *.m4a *.flac *.ogg *.opus *.wma *.aif *.aiff);;All files (*)")
        if files:
            self.import_files(files, add=True)

    def add_title(self, preset):
        t = E.new_text(self.t, 3.0)
        t.update(preset)
        self.push_undo()
        self.project["texts"].append(t)
        self.sel = ("text", len(self.project["texts"]) - 1)
        self.after_edit(True)

    # ---- edit ops
    def split(self):
        hit = E.clip_at(self.project, self.t)
        if not hit:
            return
        st, d, c = hit
        local = self.t - st
        if local < 0.1 or d - local < 0.1:
            self.statusBar().showMessage("Move the playhead inside a clip to split it.", 3000)
            return
        self.push_undo()
        idx = self.project["clips"].index(c)
        b = copy.deepcopy(c)
        b["id"] = E.uuid.uuid4().hex[:8]
        if c["kind"] == "image":
            c["out"], b["out"] = local, c["out"] - local
        else:
            cut = c["in"] + local * E.fx_of(c)["speed"]
            c["out"], b["in"] = cut, cut
        c["fx"]["fade_out"] = 0.0
        b["fx"]["fade_in"] = 0.0
        self.project["clips"].insert(idx + 1, b)
        self.sel = ("clip", idx + 1)
        self.after_edit(True)

    def duplicate(self):
        it = self.cur_item()
        if it is None:
            return
        self.push_undo()
        n = copy.deepcopy(it)
        n["id"] = E.uuid.uuid4().hex[:8]
        lst = self.cur_list()
        if self.sel[0] == "text":
            ln = n["end"] - n["start"]
            n["start"], n["end"] = it["end"], it["end"] + ln
        elif self.sel[0] == "audio":
            n["start"] = it["start"] + (it["out"] - it["in"])
        lst.insert(self.sel[1] + 1, n)
        self.sel = (self.sel[0], self.sel[1] + 1)
        self.after_edit(True)

    def delete_selected(self):
        it = self.cur_item()
        if it is None:
            return
        self.push_undo()
        self.cur_list().pop(self.sel[1])
        self.sel = ("", -1)
        self.after_edit(True)

    # ---- playback
    def step(self, dt):
        self.set_time(self.t + dt, stop=True)

    def on_timeline_seek(self, t):
        self.set_time(t, stop=False)

    def on_seekbar(self, v):
        if getattr(self, "_seek_quiet", False):
            return
        total = E.total_duration(self.project)
        self.set_time(v / 10000.0 * total, stop=False)

    def update_time_ui(self):
        total = E.total_duration(self.project)
        self.time_lbl.setText("%s / %s" % (E.fmt_time(self.t, True), E.fmt_time(total, True)))
        self._seek_quiet = True
        self.seekbar.setValue(int(self.t / total * 10000) if total > 0 else 0)
        self._seek_quiet = False
        self.timeline.set_playhead(self.t)
        self.btn_play.setIcon(T.icon("pause" if self.playing else "play"))

    def set_time(self, t, stop=False, from_play=False):
        total = E.total_duration(self.project)
        self.t = min(max(0.0, t), total)
        if stop and self.playing:
            self.pause()
        self.update_time_ui()
        if not from_play:
            if self.mode == "proxy":
                self.player.setPosition(int(self.t * 1000))
            elif self.playing:
                self._loaded_id = None
            else:
                self.still_timer.start(120)
        vp = self.scroll.viewport().width()
        x = self.timeline.tx(self.t)
        bar = self.scroll.horizontalScrollBar()
        if x < bar.value() + 20 or x > bar.value() + vp - 40:
            bar.setValue(int(max(0, x - vp * 0.3)))

    def toggle_play(self):
        if self.playing:
            self.pause()
        else:
            self.play()

    def play(self):
        total = E.total_duration(self.project)
        if total <= 0:
            return
        if self.t >= total - 0.05:
            self.t = 0.0
        self.playing = True
        self._last = time.monotonic()
        self._loaded_id = None
        if self.mode == "proxy":
            self.stack.setCurrentIndex(0)
            self.player.setPosition(int(self.t * 1000))
            self.player.play()
        else:
            self.statusBar().showMessage("Live preview shows timing only. Press Ctrl+R for an exact preview with effects, titles and music.", 5000)
        self.update_time_ui()

    def pause(self):
        self.playing = False
        try:
            self.player.pause()
        except Exception:
            pass
        self._loaded_id = None
        self.update_time_ui()
        self.still_timer.start(80)
        if self.mode == "live":
            self.stack.setCurrentIndex(1)

    def tick(self):
        if not self.playing:
            return
        now = time.monotonic()
        dt, self._last = now - self._last, now
        total = E.total_duration(self.project)
        if self.mode == "proxy":
            t = self.player.position() / 1000.0
            if t >= total - 0.05 or self.player.state() == QMediaPlayer.StoppedState and t > 0.2:
                self.set_time(total, stop=True, from_play=True)
                return
            self.set_time(t, from_play=True)
            return
        t = self.t + dt
        if t >= total:
            self.set_time(total, stop=True, from_play=True)
            return
        self.set_time(t, from_play=True)
        self.sync_live(t)

    def sync_live(self, t):
        hit = E.clip_at(self.project, t)
        if not hit:
            self.player.pause()
            return
        st, d, c = hit
        if c["kind"] == "image" or not os.path.isfile(c["path"]):
            if self._loaded_id != c["id"]:
                self._loaded_id = c["id"]
                self.player.pause()
                self.stack.setCurrentIndex(1)
                self.request_still()
            return
        fx = E.fx_of(c)
        want = (c["in"] + (t - st) * fx["speed"]) * 1000.0
        if self._loaded_id != c["id"]:
            self._loaded_id = c["id"]
            self._pending_seek = want
            self.player.setMedia(QMediaContent(QUrl.fromLocalFile(c["path"])))
            self.player.setPlaybackRate(fx["speed"])
            self.player.setVolume(0 if fx["mute"] else int(min(100, fx["volume"] * 100)))
            self.stack.setCurrentIndex(0)
            self.player.play()
        elif self._pending_seek is None and abs(self.player.position() - want) > 450:
            self.player.setPosition(int(want))

    def on_media_status(self, status):
        if status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia) and self._pending_seek is not None:
            self.player.setPosition(int(self._pending_seek))
            self._pending_seek = None
            if self.playing:
                self.player.play()

    # ---- still frame with effects
    def request_still(self):
        if not self.project["clips"] and not self.project["texts"]:
            self.still.pm = None
            self.still.setPixmap(QPixmap())
            self.still.setText("Drop media here to start editing")
            if not self.playing:
                self.stack.setCurrentIndex(1)
            return
        if not deps.have_ffmpeg():
            return
        self._still_dirty = True
        if not self._still_busy:
            self._run_still()

    def _run_still(self):
        self._still_dirty = False
        self._still_busy = True
        self._still_n += 1
        out = os.path.join(STILLS, "s%d.png" % (self._still_n % 4))
        proj, t = copy.deepcopy(self.project), self.t

        def done(r, o=out):
            self._still_busy = False
            if isinstance(r, tuple) and r[0] and os.path.isfile(o):
                pm = QPixmap(o)
                if not pm.isNull():
                    self.still.setText("")
                    self.still.set_pix(pm)
                    if not self.playing:
                        self.stack.setCurrentIndex(1)
            if self._still_dirty:
                self._run_still()
        self.start_task(Task(lambda: E.render_frame(proj, t, out, 540)), done)

    # ---- proxy preview
    def invalidate_proxy(self):
        if self.mode == "proxy":
            self.mode = "live"
            self.playing = False
            self.player.stop()
            self.stack.setCurrentIndex(1)
        self.proxy_path = None

    def render_preview(self):
        if not self.project["clips"]:
            return
        if not deps.have_ffmpeg():
            self.startup_checks()
            return
        self.pause()
        out = os.path.join(deps.DATA_DIR, "preview_%d.mp4" % int(time.time()))
        s = dict(short=360, fmt="mp4-h264", quality="draft", speed="ultra", fps=24, hw=False)
        th = ExportThread()
        job = E.ExportJob(self.project, s, out, th.progress.emit)
        th.job = job
        self.sbar_prog.show()
        th.progress.connect(lambda f, t: (self.sbar_prog.setValue(int(f * 100)), self.statusBar().showMessage("Preview: " + t)))

        def done(ok, msg, o=out):
            self.sbar_prog.hide()
            self._tasks.discard(th)
            if not ok:
                QMessageBox.warning(self, "Preview", msg)
                return
            self.proxy_path = o
            self.mode = "proxy"
            self._pending_seek = None
            self.player.setPlaybackRate(1.0)
            self.player.setVolume(100)
            self.player.setMedia(QMediaContent(QUrl.fromLocalFile(o)))
            self.stack.setCurrentIndex(0)
            self.statusBar().showMessage("Preview ready - playing with effects.", 4000)
            self.play()
        th.finished_.connect(done)
        self._tasks.add(th)
        th.start()

    # ---- export
    def export(self):
        if not self.project["clips"]:
            QMessageBox.information(self, "Export", "Add at least one clip to the timeline first.")
            return
        if not deps.have_ffmpeg():
            self.startup_checks()
            return
        if self._export is not None:
            return
        base = os.path.splitext(self.path)[0] if self.path else os.path.join(self.settings.value("dir", os.path.expanduser("~")), "VelaCut_export")
        dlg = ExportDialog(self, self.project, base + ".mp4")
        if dlg.exec_() != QDialog.Accepted:
            return
        s, out = dlg.settings(), dlg.path.text().strip()
        if not out:
            return
        if os.path.exists(out) and QMessageBox.question(self, "Overwrite?", "%s already exists. Replace it?" % out) != QMessageBox.Yes:
            return
        self.pause()
        th = ExportThread()
        job = E.ExportJob(self.project, s, out, th.progress.emit)
        th.job = job
        pd = QProgressDialog("Starting...", "Cancel", 0, 1000, self)
        pd.setWindowTitle("Exporting")
        pd.setWindowModality(Qt.WindowModal)
        pd.setMinimumDuration(0)
        pd.setAutoClose(False)
        pd.setAutoReset(False)
        pd.setValue(0)
        pd.canceled.connect(job.cancel)
        th.progress.connect(lambda f, t: (pd.setValue(int(f * 1000)), pd.setLabelText(t)))

        def done(ok, msg):
            pd.close()
            self._export = None
            self._tasks.discard(th)
            if ok:
                box = QMessageBox(QMessageBox.Information, "Export complete", msg, QMessageBox.Ok, self)
                b = box.addButton("Show in folder", QMessageBox.ActionRole)
                box.exec_()
                if box.clickedButton() == b:
                    show_in_folder(out)
            elif "cancelled" not in msg.lower():
                QMessageBox.warning(self, "Export failed", msg)
        th.finished_.connect(done)
        self._export = th
        self._tasks.add(th)
        th.start()

    # ---- misc
    def fit_zoom(self):
        total = max(E.total_duration(self.project), 5.0)
        self.timeline.set_zoom((self.scroll.viewport().width() - 60) / total)

    def about(self):
        QMessageBox.about(self, "About VelaCut",
                          "<h2>%s <span style='font-size:12px'>v%s</span></h2><p><i>%s</i></p>"
                          "<p>A fast, no-nonsense video editor powered by FFmpeg.<br>"
                          "No size limits. Exports from 480p to 8K.</p>"
                          "<p style='color:#8b93aa'>Designed &amp; engineered by Claude (Anthropic).</p>" % (APP_NAME, __version__, APP_TAGLINE))

    def closeEvent(self, ev):
        if self._export is not None:
            QMessageBox.information(self, "Export running", "Please wait for the export to finish or cancel it first.")
            ev.ignore()
            return
        if not self.confirm_discard():
            ev.ignore()
            return
        self.player.stop()
        try:
            if os.path.isfile(RECOVERY):
                os.remove(RECOVERY)
        except OSError:
            pass
        ev.accept()
