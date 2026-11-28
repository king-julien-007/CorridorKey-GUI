#!/usr/bin/env python3
"""
CorridorKey GUI v2 (glass edition) - bento-layout front end for CorridorKey 2.0's infer.py.

Drop next to infer.py in the CorridorKey2.0 repo and run with the repo's venv python:

    pip install PyQt6
    python corridorkey_gui.py

Wraps `python infer.py ...` using only the README's documented flags (flags at
their documented default are not passed). Preview uses ffmpeg to build a small
proxy strip of frames - it is a scrub/preview aid, not a real-time player.
"""
from __future__ import annotations

import codecs
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import (QPoint, QPointF, QProcess, QProcessEnvironment, QRectF, QSettings,
                          QSize, Qt, QTimer, pyqtSignal)
from PyQt6.QtGui import (QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath,
                         QImage, QPalette, QPen, QPixmap, QPolygonF, QRadialGradient, QTextCursor, QTextOption)
from PyQt6.QtWidgets import (
    QAbstractItemView, QAbstractSpinBox, QApplication, QButtonGroup, QCheckBox, QComboBox,
    QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLayout,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSlider, QSpinBox,
    QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene,
    QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

FROZEN = bool(getattr(sys, "frozen", False))
# As an .exe, the folder that holds the exe is the CorridorKey repo root (next to infer.py).
ROOT = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
INFER = ROOT / "infer.py"
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".mxf"}
FRAME_EXT = {".exr", ".png", ".jpg", ".jpeg"}
HINT_IMG_EXT = {".png", ".jpg", ".jpeg", ".exr"}
QT_IMG_EXT = {".png", ".jpg", ".jpeg"}
VIEWS = [("input", "Input"), ("alpha", "Alpha"), ("fg", "FG"), ("checker", "Check"), ("cutout", "Cutout")]

THEME = {"a1": "#ff7a3d", "a2": "#ffc233"}
ACCENTS = {
    "Ember": ("#ff7a3d", "#ffc233"),
    "Violet": ("#7c6cff", "#c06bff"),
    "Aqua": ("#18c4b8", "#5ad1ff"),
    "Rose": ("#ff5d8f", "#ffa36b"),
}

# Procedural wallpapers (used when no custom image is chosen).
# glows: (x, y, radius, (r, g, b, a)) in 0..1 of the canvas.
PRESETS = {
    "Ember": dict(base=("#0b0806", "#1c0f08"), beam=(255, 200, 140),
                  glows=[(0.12, 1.0, 0.75, (255, 106, 40, 170)), (0.95, 0.05, 0.65, (255, 196, 70, 120)),
                         (0.55, 0.45, 0.45, (70, 150, 140, 70)), (0.0, 0.2, 0.4, (255, 140, 60, 40))]),
    "Aurora": dict(base=("#070914", "#0d0b22"), beam=(190, 170, 255),
                   glows=[(0.1, 0.1, 0.7, (120, 90, 255, 150)), (0.9, 0.9, 0.7, (255, 90, 170, 120)),
                          (0.5, 0.5, 0.5, (40, 200, 220, 90))]),
    "Midnight": dict(base=("#060914", "#0f1a3c"), beam=None,
                     glows=[(0.85, 0.1, 0.7, (79, 125, 255, 140)), (0.1, 0.9, 0.6, (138, 99, 255, 110))]),
    "Forest": dict(base=("#050c09", "#0b1a12"), beam=None,
                   glows=[(0.15, 0.15, 0.7, (40, 170, 110, 120)), (0.9, 0.85, 0.6, (230, 180, 70, 90)),
                          (0.5, 0.5, 0.4, (40, 120, 140, 60))]),
}

QSS = """
QWidget { color:#f2ebe4; font-size:13px; }
QWidget#root { background:#0c0907; }
QWidget#pageHost { background: transparent; }
QLabel { background: transparent; }
QLabel#greet { font-size:26px; font-weight:600; color:#fff7f0; }
QLabel#greetSub { font-size:12px; color:#b7aca2; }
QLabel#title { font-size:15px; font-weight:600; color:#fff7f0; }
QLabel#sub { font-size:11px; color:#a0958b; }
QLabel#cap { font-size:11px; color:#a0958b; margin-top:6px; }
QLabel#rowtitle { font-size:13px; font-weight:600; color:#fff7f0; }
QLabel#pillLabel { background: rgba(255,255,255,9%); border:1px solid rgba(255,255,255,10%); border-radius:12px;
                   padding:4px 12px; color:#d9cfc6; font-size:11px; }
QLabel#logo { background:@ACC_D@; border-radius:22px; color:white; font-weight:700; font-size:14px; }
QLabel#tile { background: rgba(255,255,255,10%); border:1px solid rgba(255,255,255,16%); border-radius:13px;
              font-size:17px; color:@A2@; }
QLabel#orb { border-radius:11px; background:#4a423c; }
QLabel#orb[state="running"] { background:@A1@; }
QLabel#orb[state="ok"] { background:#5ee0a0; }
QLabel#orb[state="err"] { background:#ff6b6b; }
QFrame#div { background: rgba(255,255,255,12%); min-height:1px; max-height:1px; border:none; }

QToolButton#nav { background: rgba(255,255,255,5%); border:1px solid rgba(255,255,255,14%); border-radius:23px;
                  color:#b7aca2; font-size:18px; }
QToolButton#nav:hover { background: rgba(255,255,255,14%); color:white; }
QToolButton#nav:checked { background: rgba(255,255,255,94%); border:1px solid white; color:#1a1411; }

QPushButton#pill { background: rgba(255,255,255,9%); border:1px solid rgba(255,255,255,14%); border-radius:15px;
                   padding:6px 16px; color:#e6ddd4; font-size:12px; }
QPushButton#pill:hover { background: rgba(255,255,255,20%); color:white; }
QPushButton#pill:pressed { background: rgba(@R1@,35%); }
QPushButton#pill:disabled { color:#6a5f56; background: rgba(255,255,255,4%); border:1px solid rgba(255,255,255,6%); }
QPushButton#pill::menu-indicator { width:0; }
QPushButton#hbtn { background: rgba(255,255,255,9%); border:1px solid rgba(255,255,255,18%); border-radius:22px;
                   min-height:42px; padding:0 20px; color:#f2ebe4; font-size:12px; }
QPushButton#hbtn:hover { background: rgba(255,255,255,20%); color:white; }
QPushButton#hround { background: rgba(255,255,255,9%); border:1px solid rgba(255,255,255,20%); border-radius:22px;
                     font-size:18px; color:white; padding:0; }
QPushButton#hround:hover { background: rgba(255,255,255,22%); }
QPushButton#hround:disabled { color:#6a5f56; }
QPushButton#primary { background:@ACC@; border:none; border-radius:23px; min-height:46px; font-size:14px; font-weight:700; color:white; }
QPushButton#primary:hover { background:@ACC_HI@; }
QPushButton#primary:disabled { background: rgba(255,255,255,8%); color:#7a6f66; }
QPushButton#primary[running="true"] { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #ff5d6c, stop:1 #ff8f6b); }
QPushButton#ghostbig { background: rgba(255,255,255,9%); border:1px solid rgba(255,255,255,14%); border-radius:22px;
                       min-height:44px; font-size:13px; font-weight:600; color:#e6ddd4; }
QPushButton#ghostbig:hover { background: rgba(255,255,255,20%); color:white; }
QPushButton#seg { background:transparent; border:none; border-radius:11px; padding:4px 9px; color:#a0958b; font-size:11px; }
QPushButton#seg:hover { color:white; }
QPushButton#seg:checked { background: rgba(@R1@,34%); color:white; }
QPushButton#seg:disabled { color:#5a5048; }
QFrame#segbar { background: rgba(0,0,0,26%); border:1px solid rgba(255,255,255,8%); border-radius:14px; }
QPushButton#ctl { background: rgba(255,255,255,9%); border:none; border-radius:14px; min-width:30px; min-height:28px; padding:0 8px; color:#e6ddd4; font-size:13px; }
QPushButton#ctl:hover { background: rgba(255,255,255,20%); color:white; }
QPushButton#play { background:@ACC@; border:none; border-radius:26px; min-width:52px; max-width:52px; min-height:52px; max-height:52px; font-size:17px; color:white; padding:0; }
QPushButton#play:hover { background:@ACC_HI@; }

QFrame#drop { background: rgba(255,255,255,4%); border:1.5px dashed rgba(255,255,255,30%); border-radius:20px; }
QFrame#drop[hover="true"] { background: rgba(@R1@,14%); border:1.5px dashed @A1@; }
QLabel#dropOrb { background:@ACC_D@; border-radius:34px; color:white; font-size:30px; }
QLabel#dropTitle { font-size:19px; font-weight:600; color:#fff7f0; }

QFrame#jobrow { background: rgba(255,255,255,6%); border:1px solid rgba(255,255,255,6%); border-radius:17px; }
QFrame#jobrow[sel="true"] { background: rgba(255,255,255,12%); border:1px solid rgba(@R1@,70%); }
QFrame#jobrow[state="running"] { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 rgba(@R1@,72%), stop:1 rgba(@R1@,36%)); border:1px solid rgba(255,255,255,18%); }
QLabel#dot { background: rgba(255,255,255,12%); border-radius:18px; color:#e6ddd4; font-weight:600; }
QFrame#jobrow[state="running"] QLabel#dot { background: rgba(255,255,255,26%); color:white; }
QFrame#jobrow[state="done"] QLabel#dot { background: rgba(94,224,160,18%); color:#5ee0a0; }
QFrame#jobrow[state="failed"] QLabel#dot { background: rgba(255,107,107,18%); color:#ff6b6b; }
QListWidget#qlist { background:transparent; border:none; outline:0; }
QListWidget#qlist::item { background:transparent; border:none; }
QListWidget#qlist::item:selected { background:transparent; }

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox { background: rgba(0,0,0,30%); border:1px solid rgba(255,255,255,14%); border-radius:11px;
                                                 padding:6px 11px; min-height:20px; selection-background-color:@A1@; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus { border:1px solid @A1@; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled { color:#6a5f56; background: rgba(0,0,0,18%); border:1px solid rgba(255,255,255,6%); }
QComboBox::drop-down { border:none; width:26px; }
QComboBox::down-arrow { image:url(@CHEV@); width:10px; height:10px; }
QComboBox QAbstractItemView { background:#1a1411; border:1px solid rgba(255,255,255,16%); selection-background-color:rgba(@R1@,45%); outline:0; padding:4px; }

QProgressBar { background: rgba(255,255,255,10%); border:none; border-radius:2px; min-height:4px; max-height:4px; }
QProgressBar::chunk { border-radius:2px; background:@ACC@; }
QSlider::groove:horizontal { height:4px; background: rgba(255,255,255,14%); border-radius:2px; }
QSlider::sub-page:horizontal { background:@ACC@; border-radius:2px; }
QSlider::handle:horizontal { background:#ffffff; width:12px; height:12px; margin:-4px 0; border-radius:6px; }
QPlainTextEdit#log { background:transparent; border:none; color:#d6c8bb; font-size:11px; selection-background-color:@A1@; }

QScrollArea { background:transparent; border:none; }
QScrollArea > QWidget > QWidget { background:transparent; }
QScrollBar:vertical { background:transparent; width:8px; margin:2px; }
QScrollBar::handle:vertical { background: rgba(255,255,255,24%); border-radius:4px; min-height:30px; }
QScrollBar::handle:vertical:hover { background: rgba(255,255,255,42%); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:none; }
QScrollBar:horizontal { height:0; }
QToolTip { background:#1a1411; color:#f2ebe4; border:1px solid rgba(255,255,255,20%); padding:4px 8px; }
QMenu { background:#1a1411; border:1px solid rgba(255,255,255,16%); border-radius:10px; padding:6px; }
QMenu::item { padding:6px 18px; border-radius:6px; }
QMenu::item:selected { background:rgba(@R1@,45%); }
"""


def build_qss() -> str:
    a1, a2 = THEME["a1"], THEME["a2"]
    c1, c2 = QColor(a1), QColor(a2)
    acc = f"qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {a1}, stop:1 {a2})"
    acc_d = f"qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {a1}, stop:1 {a2})"
    acc_hi = (f"qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {c1.lighter(115).name()}, "
              f"stop:1 {c2.lighter(110).name()})")
    r1 = f"{c1.red()},{c1.green()},{c1.blue()}"
    return (QSS.replace("@ACC_HI@", acc_hi).replace("@ACC_D@", acc_d).replace("@ACC@", acc)
               .replace("@R1@", r1).replace("@A1@", a1).replace("@A2@", a2)
               .replace("@CHEV@", make_chevron()))


# ----------------------------------------------------------------- helpers
def default_python() -> str:
    for p in (ROOT / "venv" / "Scripts" / "python.exe", ROOT / "venv" / "bin" / "python"):
        if p.exists():
            return str(p)
    if FROZEN:  # sys.executable is this .exe, not a Python interpreter
        return shutil.which("python") or "python"
    return sys.executable


def has_frames(d: Path) -> bool:
    try:
        return any(f.suffix.lower() in FRAME_EXT for f in d.iterdir() if f.is_file())
    except OSError:
        return False


def find_companion_hint(inp: Path) -> Optional[Path]:
    """README launcher convention: <clip>_AlphaHint.mp4 (full) or <clip>FrameHint.png (first frame)."""
    base = inp.stem if inp.is_file() else inp.name
    for cand in (inp.parent / f"{base}_AlphaHint.mp4", inp.parent / f"{base}FrameHint.png"):
        if cand.exists():
            return cand
    return None


def repolish(w: QWidget):
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


def make_chevron() -> str:
    path = Path(tempfile.gettempdir()) / "ckgui_chevron.png"
    pm = QPixmap(20, 20)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor("#a0958b"))
    pen.setWidthF(2.2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawPolyline(QPolygonF([QPointF(5, 8), QPointF(10, 13), QPointF(15, 8)]))
    p.end()
    pm.save(str(path))
    return path.as_posix()


def dark_titlebar(win: QWidget):
    if os.name != "nt":
        return
    try:
        import ctypes
        hwnd = int(win.winId())
        v = ctypes.c_int(1)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass


@dataclass
class Job:
    input: Path
    hint: Optional[Path] = None
    status: str = "Queued"      # Queued / Running / Done / Failed / Skipped / Stopped
    elapsed: float = 0.0

    @property
    def is_dir(self) -> bool:
        return self.input.is_dir()

    @property
    def name(self) -> str:
        return self.input.name if self.is_dir else self.input.stem


# ----------------------------------------------------------------- glass / backdrop
_PRESET_CACHE: dict[str, QPixmap] = {}


def make_preset(name: str, w: int = 1600, h: int = 1000) -> QPixmap:
    spec = PRESETS[name]
    pm = QPixmap(w, h)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor(spec["base"][0]))
    g.setColorAt(1, QColor(spec["base"][1]))
    p.fillRect(pm.rect(), QBrush(g))
    for cx, cy, rad, col in spec["glows"]:
        rg = QRadialGradient(cx * w, cy * h, rad * max(w, h))
        rg.setColorAt(0, QColor(*col))
        rg.setColorAt(0.5, QColor(col[0], col[1], col[2], col[3] // 3))
        rg.setColorAt(1, QColor(col[0], col[1], col[2], 0))
        p.fillRect(pm.rect(), QBrush(rg))
    if spec.get("beam"):
        r, gr, b = spec["beam"]
        for off, wd, al in ((-0.18, 0.16, 34), (0.14, 0.10, 22)):
            p.save()
            p.translate(w * 0.5, h * 0.5)
            p.rotate(-24)
            bw = wd * w
            x0 = off * w - bw / 2
            lg = QLinearGradient(x0, 0, x0 + bw, 0)
            lg.setColorAt(0, QColor(r, gr, b, 0))
            lg.setColorAt(0.5, QColor(r, gr, b, al))
            lg.setColorAt(1, QColor(r, gr, b, 0))
            p.fillRect(QRectF(x0, -h, bw, 2 * h), QBrush(lg))
            p.restore()
    p.end()
    return pm


def get_preset(name: str) -> QPixmap:
    if name not in PRESETS:
        name = "Ember"
    if name not in _PRESET_CACHE:
        _PRESET_CACHE[name] = make_preset(name)
    return _PRESET_CACHE[name]


def load_image(path: str) -> Optional[QPixmap]:
    pm = QPixmap(path)
    if pm.isNull():
        return None
    if max(pm.width(), pm.height()) > 3200:
        pm = pm.scaled(3200, 3200, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return pm


def cover_pixmap(src: QPixmap, w: int, h: int) -> QPixmap:
    """Scale to fill w x h (like CSS background-size: cover), centre-cropped."""
    s = src.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
    return s.copy((s.width() - w) // 2, (s.height() - h) // 2, w, h)


def blur_pixmap(pm: QPixmap, radius: float) -> QPixmap:
    """Real gaussian-style blur, done at reduced resolution for speed with mirrored edge padding."""
    k = min(1.0, 640.0 / pm.width())
    sw, sh = max(16, int(pm.width() * k)), max(16, int(pm.height() * k))
    r = max(0.5, radius * k)
    pad = min(int(r * 2) + 4, sw - 1, sh - 1)
    fmt = QImage.Format.Format_ARGB32_Premultiplied
    small = pm.scaled(sw, sh, Qt.AspectRatioMode.IgnoreAspectRatio,
                      Qt.TransformationMode.SmoothTransformation).toImage().convertToFormat(fmt)
    canvas = QImage(sw + 2 * pad, sh + 2 * pad, fmt)
    canvas.fill(Qt.GlobalColor.transparent)
    hm, vm, bm = small.mirrored(True, False), small.mirrored(False, True), small.mirrored(True, True)
    p = QPainter(canvas)
    p.drawImage(pad, pad, small)
    for dx in (-sw, sw):
        p.drawImage(pad + dx, pad, hm)
    for dy in (-sh, sh):
        p.drawImage(pad, pad + dy, vm)
    for dx in (-sw, sw):
        for dy in (-sh, sh):
            p.drawImage(pad + dx, pad + dy, bm)
    p.end()
    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(QPixmap.fromImage(canvas))
    eff = QGraphicsBlurEffect()
    eff.setBlurRadius(r)
    eff.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
    item.setGraphicsEffect(eff)
    scene.addItem(item)
    out = QImage(canvas.size(), fmt)
    out.fill(Qt.GlobalColor.transparent)
    q = QPainter(out)
    scene.render(q, QRectF(out.rect()), QRectF(canvas.rect()))
    q.end()
    crop = QPixmap.fromImage(out).copy(pad, pad, sw, sh)
    return crop.scaled(pm.width(), pm.height(), Qt.AspectRatioMode.IgnoreAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)


class Backdrop(QWidget):
    """Window background: the wallpaper (dimmed + vignette) and a pre-blurred copy the glass cards sample from."""

    def __init__(self):
        super().__init__()
        self.setObjectName("root")
        self.src: Optional[QPixmap] = None
        self.dim, self.blur_r, self.tint = 0.35, 28, 110
        self._key = None
        self._sharp: Optional[QPixmap] = None
        self._soft: Optional[QPixmap] = None
        self._resizing = False
        self._rt = QTimer(self)
        self._rt.setSingleShot(True)
        self._rt.setInterval(140)
        self._rt.timeout.connect(self._resize_done)

    def configure(self, src: QPixmap, dim: float, blur: int, tint: int):
        self.src, self.dim, self.blur_r, self.tint = src, dim, blur, tint
        self._key = None
        self._repaint_all()

    def _repaint_all(self):
        self.update()
        for c in self.findChildren(GlassCard):
            c.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._resizing = True        # stretch the cached pixmaps while dragging, rebuild once it settles
        self._rt.start()

    def _resize_done(self):
        self._resizing = False
        self._key = None
        self._repaint_all()

    def _ensure(self):
        w, h = self.width(), self.height()
        if w < 4 or h < 4 or self.src is None:
            return
        key = (w, h, self.src.cacheKey(), round(self.dim, 3), self.blur_r)
        if key == self._key:
            return
        if self._resizing and self._key is not None and self._sharp is not None:
            return
        dpr = self.devicePixelRatioF()
        pw, ph = int(w * dpr), int(h * dpr)
        sharp = cover_pixmap(self.src, pw, ph)
        p = QPainter(sharp)
        p.fillRect(sharp.rect(), QColor(0, 0, 0, int(255 * self.dim)))
        vg = QRadialGradient(pw / 2, ph / 2, max(pw, ph) * 0.72)
        vg.setColorAt(0.5, QColor(0, 0, 0, 0))
        vg.setColorAt(1.0, QColor(0, 0, 0, 170))
        p.fillRect(sharp.rect(), QBrush(vg))
        p.end()
        self._sharp = sharp
        self._soft = blur_pixmap(sharp, self.blur_r * dpr) if self.blur_r > 0 else sharp
        self._key = key

    def soft_pixmap(self) -> Optional[QPixmap]:
        self._ensure()
        return self._soft

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0c0907"))
        self._ensure()
        if self._sharp is not None:
            p.drawPixmap(self.rect(), self._sharp, self._sharp.rect())


class GlassCard(QFrame):
    """Frosted-glass panel: samples the blurred wallpaper behind it, adds tint, sheen and a light-catching border."""

    def __init__(self, radius: int = 26):
        super().__init__()
        self.setObjectName("glass")
        self.radius = radius

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, self.radius, self.radius)
        bd = getattr(self.window(), "backdrop", None)
        tint = 110
        if bd is not None:
            tint = bd.tint
            soft = bd.soft_pixmap()
            if soft is not None:
                rx = soft.width() / max(1, bd.width())
                ry = soft.height() / max(1, bd.height())
                o = self.mapTo(bd, QPoint(0, 0))
                src = QRectF(o.x() * rx, o.y() * ry, self.width() * rx, self.height() * ry)
                p.save()
                p.setClipPath(path)
                p.drawPixmap(QRectF(self.rect()), soft, src)
                p.restore()
        p.fillPath(path, QColor(16, 12, 10, tint))
        sheen = QLinearGradient(r.topLeft(), r.bottomRight())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 34))
        sheen.setColorAt(0.45, QColor(255, 255, 255, 8))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(path, QBrush(sheen))
        edge = QLinearGradient(r.topLeft(), r.bottomRight())
        edge.setColorAt(0.0, QColor(255, 255, 255, 100))
        edge.setColorAt(0.35, QColor(255, 255, 255, 28))
        edge.setColorAt(0.7, QColor(255, 255, 255, 14))
        edge.setColorAt(1.0, QColor(255, 255, 255, 64))
        p.setPen(QPen(QBrush(edge), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)


# ----------------------------------------------------------------- widgets
class Switch(QCheckBox):
    """Pill toggle: label on the left, switch on the right."""

    def __init__(self, text=""):
        super().__init__(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(30)

    def sizeHint(self):
        return QSize(180, 30)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect()
        tw, th = 38, 20
        tr = QRectF(r.right() - tw - 2, (r.height() - th) / 2, tw, th)
        on, en = self.isChecked(), self.isEnabled()
        p.setPen(Qt.PenStyle.NoPen)
        if on:
            g = QLinearGradient(tr.topLeft(), tr.topRight())
            g.setColorAt(0, QColor(THEME["a1"]))
            g.setColorAt(1, QColor(THEME["a2"]))
            p.setBrush(QBrush(g))
        else:
            p.setBrush(QColor(255, 255, 255, 50))
        p.setOpacity(1.0 if en else 0.4)
        p.drawRoundedRect(tr, th / 2, th / 2)
        kx = tr.right() - th + 2 if on else tr.left() + 2
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QRectF(kx, tr.top() + 2, th - 4, th - 4))
        p.setOpacity(1.0)
        p.setPen(QColor("#f2ebe4" if en else "#6a5f56"))
        w = int(tr.left() - 10)
        p.drawText(QRectF(0, 0, w, r.height()),
                   int(Qt.AlignmentFlag.AlignVCenter.value) | int(Qt.AlignmentFlag.AlignLeft.value),
                   self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, w))


class DropZone(QFrame):
    clicked = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setObjectName("drop")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def set_hover(self, on: bool):
        self.setProperty("hover", on)
        repolish(self)


class JobRow(QFrame):
    GLYPH = {"running": "▶", "done": "✓", "failed": "✕", "skipped": "↷", "stopped": "■"}

    def __init__(self):
        super().__init__()
        self.setObjectName("jobrow")
        self.setFixedHeight(58)
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 8, 14, 8)
        h.setSpacing(10)
        self.dot = QLabel()
        self.dot.setObjectName("dot")
        self.dot.setFixedSize(36, 36)
        self.dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.t = QLabel()
        self.t.setObjectName("rowtitle")
        self.s = QLabel()
        self.s.setObjectName("sub")
        for lab in (self.t, self.s):
            lab.setMinimumWidth(0)
            lab.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            col.addWidget(lab)
        self.r = QLabel()
        self.r.setObjectName("sub")
        h.addWidget(self.dot)
        h.addLayout(col, 1)
        h.addWidget(self.r)

    def update_job(self, idx: int, job: Job, pct: int = 0, selected: bool = False):
        st = job.status.lower()
        self.setProperty("state", st)
        self.setProperty("sel", selected)
        self.dot.setText(self.GLYPH.get(st, str(idx + 1)))
        self.t.setText(job.name)
        kind = "sequence" if job.is_dir else "clip"
        self.s.setText(f"{kind} · hint: {job.hint.name}" if job.hint else f"{kind} · no hint")
        if st == "running":
            self.r.setText(f"{pct}%" if pct else "…")
        elif st == "done":
            self.r.setText(f"{job.elapsed:.0f}s")
        else:
            self.r.setText(job.status if st != "queued" else "")
        repolish(self)
        repolish(self.dot)


class FrameView(QWidget):
    """Rounded preview surface with a checkerboard under the image (so alpha reads)."""

    def __init__(self):
        super().__init__()
        self.pix: Optional[QPixmap] = None
        self.msg = "Select a clip to preview"
        self.setMinimumHeight(130)

    def set_pixmap(self, pm):
        self.pix = pm
        self.update()

    def set_message(self, text):
        self.pix = None
        self.msg = text
        self.update()

    def _checker(self, p, r):
        t = 10
        a, b = QColor("#2a2521"), QColor("#1d1916")
        p.save()
        p.setClipRect(r, Qt.ClipOperation.IntersectClip)
        for j in range(int(r.height() / t) + 1):
            for i in range(int(r.width() / t) + 1):
                p.fillRect(QRectF(r.left() + i * t, r.top() + j * t, t, t), a if (i + j) % 2 == 0 else b)
        p.restore()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, 16, 16)
        p.setClipPath(path)
        p.fillRect(self.rect(), QColor(0, 0, 0, 95))
        if self.pix and not self.pix.isNull():
            s = self.pix.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            tgt = QRectF((self.width() - s.width()) / 2, (self.height() - s.height()) / 2, s.width(), s.height())
            self._checker(p, tgt)
            p.drawPixmap(tgt, self.pix, QRectF(self.pix.rect()))
        else:
            p.setPen(QColor("#8d8279"))
            p.drawText(rect.adjusted(18, 0, -18, 0), self.msg, QTextOption(Qt.AlignmentFlag.AlignCenter))


# ----------------------------------------------------------------- main window
class MainWindow(QMainWindow):
    NAV = [
        ("◎", "Hints", "How the model is guided"),
        ("◧", "Output", "What gets written"),
        ("⇥", "Input & test", "Frame folders, partial runs"),
        ("▦", "Memory", "VRAM / window size"),
        ("◈", "Encoding", "ffmpeg video options"),
        ("⚙", "Run & paths", "Interpreter, folders, batch rules"),
        ("◐", "Appearance", "Background, glass & accent"),
    ]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("CorridorKey")
        self.resize(1400, 930)
        self.setMinimumSize(1120, 770)
        self.setAcceptDrops(True)

        self.jobs: list[Job] = []
        self.rows: list[JobRow] = []
        self.queue: list[Job] = []
        self.cur_job: Optional[Job] = None
        self.proc: Optional[QProcess] = None
        self.running = False
        self.stop_requested = False
        self.total = self.done_n = self.failed = self.job_pct = 0
        self.job_t0 = self.run_t0 = 0.0
        self._cr = False
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.w: dict[str, QWidget] = {}
        self.edit_btns: list[QPushButton] = []
        self._dark_done = False
        self._bg_key = None
        self._bg_src: Optional[QPixmap] = None
        self._accent_name = "Ember"

        # preview state
        self.pv_job: Optional[Job] = None
        self.pv_view = "input"
        self.pv_frames: list[Path] = []
        self.pv_idx = 0
        self.pv_rate = 8.0
        self.pv_tmp: Optional[Path] = None
        self.pv_proc: Optional[QProcess] = None
        self.pv_token = 0
        self.pv_timer = QTimer(self)
        self.pv_timer.timeout.connect(self._pv_tick)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self._tick)

        self._build()
        self._load_settings()
        self._connect_appearance()
        self._apply_appearance()
        self._sync_enabled()
        self._goto_page(0)
        self._refresh()
        self._env_check()

    # ------------------------------------------------------------- building
    def reg(self, key, widget):
        self.w[key] = widget
        return widget

    def _card(self, radius=26):
        c = GlassCard(radius)
        l = QVBoxLayout(c)
        l.setContentsMargins(20, 18, 20, 18)
        l.setSpacing(10)
        return c, l

    @staticmethod
    def _label(text, name):
        l = QLabel(text)
        l.setObjectName(name)
        return l

    @staticmethod
    def _div():
        d = QFrame()
        d.setObjectName("div")
        return d

    def _build(self):
        root = Backdrop()
        self.backdrop = root
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(16, 16, 16, 16)
        h.setSpacing(14)

        load = self._build_load()
        queue = self._build_queue()
        activity = self._build_activity()
        settings = self._build_settings()
        viewer = self._build_viewer()
        h.addWidget(self._build_sidebar())

        grid = QGridLayout()
        grid.setSpacing(14)
        grid.addWidget(load, 0, 0, 1, 5)
        grid.addWidget(queue, 0, 5, 1, 2)
        grid.addWidget(activity, 1, 0, 1, 3)
        grid.addWidget(settings, 1, 3, 1, 2)
        grid.addWidget(viewer, 1, 5, 1, 2)
        for c in range(7):
            grid.setColumnStretch(c, 1)
        grid.setRowStretch(0, 11)
        grid.setRowStretch(1, 10)
        col = QVBoxLayout()
        col.setSpacing(14)
        col.addWidget(self._build_header())
        col.addLayout(grid, 1)
        h.addLayout(col, 1)

    # ---- sidebar
    def _build_sidebar(self):
        side, v = self._card(32)
        side.setFixedWidth(70)
        v.setContentsMargins(11, 14, 11, 14)
        v.setSpacing(8)
        logo = QLabel("CK")
        logo.setObjectName("logo")
        logo.setFixedSize(44, 44)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(logo, 0, Qt.AlignmentFlag.AlignHCenter)
        v.addWidget(self._div())
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for i, (glyph, name, _blurb) in enumerate(self.NAV):
            if i == 5:
                v.addWidget(self._div())
            b = QToolButton()
            b.setObjectName("nav")
            b.setText(glyph)
            b.setToolTip(name)
            b.setCheckable(True)
            b.setFixedSize(46, 46)
            self.nav_group.addButton(b, i)
            v.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        self.nav_group.idClicked.connect(self._goto_page)
        v.addStretch(1)
        self.orb = QLabel()
        self.orb.setObjectName("orb")
        self.orb.setFixedSize(22, 22)
        self.orb.setProperty("state", "idle")
        self.orb.setToolTip("Status")
        v.addWidget(self.orb, 0, Qt.AlignmentFlag.AlignHCenter)
        return side

    def _set_state(self, s):
        self.orb.setProperty("state", s)
        repolish(self.orb)

    # ---- big top-left: load
    def _build_load(self):
        c, l = self._card()
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(self._tile("▣"))
        hv = QVBoxLayout()
        hv.setSpacing(0)
        hv.addWidget(self._label("Load media", "title"))
        hv.addWidget(self._label("Drag clips, folders or frame sequences anywhere in this window", "sub"))
        head.addLayout(hv, 1)
        for text, fn in (("Set hint", self.set_hint), ("Clear hint", self.clear_hint), ("Remove", self.remove_selected)):
            b = QPushButton(text)
            b.setObjectName("pill")
            b.clicked.connect(fn)
            head.addWidget(b)
            self.edit_btns.append(b)
        clr = QPushButton("Clear ▾")
        clr.setObjectName("pill")
        m = QMenu(clr)
        m.addAction("Clear finished", self.clear_done)
        m.addAction("Clear all", self.clear_all)
        clr.setMenu(m)
        head.addWidget(clr)
        self.edit_btns.append(clr)
        l.addLayout(head)

        self.drop = DropZone()
        self.drop.clicked.connect(self.add_files_dialog)
        dv = QVBoxLayout(self.drop)
        dv.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dv.setSpacing(8)
        orb = QLabel("＋")
        orb.setObjectName("dropOrb")
        orb.setFixedSize(68, 68)
        orb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dv.addWidget(orb, 0, Qt.AlignmentFlag.AlignHCenter)
        t = self._label("Drop footage here", "dropTitle")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dv.addWidget(t)
        s = self._label("mp4 · mov · mkv · folders of clips · EXR / PNG / JPG sequences\nor click to browse", "sub")
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dv.addWidget(s)
        self.drop_count = self._label("", "pillLabel")
        dv.addWidget(self.drop_count, 0, Qt.AlignmentFlag.AlignHCenter)
        l.addWidget(self.drop, 1)

        foot = QHBoxLayout()
        for text, fn in (("＋  Add clips", self.add_files_dialog), ("＋  Add folder", self.add_folder_dialog)):
            b = QPushButton(text)
            b.setObjectName("pill")
            b.clicked.connect(fn)
            foot.addWidget(b)
            self.edit_btns.append(b)
        foot.addStretch(1)
        self.env_label = self._label("", "pillLabel")
        foot.addWidget(self.env_label)
        l.addLayout(foot)
        return c

    # ---- top-right: queue
    def _build_queue(self):
        c, l = self._card()
        hd = QHBoxLayout()
        hd.setSpacing(10)
        hd.addWidget(self._tile("☰"))
        hv = QVBoxLayout()
        hv.setSpacing(0)
        hv.addWidget(self._label("Queue", "title"))
        self.q_sub = self._label("empty", "sub")
        hv.addWidget(self.q_sub)
        hd.addLayout(hv, 1)
        l.addLayout(hd)
        self.qlist = QListWidget()
        self.qlist.setObjectName("qlist")
        self.qlist.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.qlist.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.qlist.setSpacing(5)
        self.qlist.setFrameShape(QFrame.Shape.NoFrame)
        self.qlist.itemSelectionChanged.connect(self._on_sel)
        l.addWidget(self.qlist, 1)
        self.q_empty = self._label("Nothing queued yet", "sub")
        self.q_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(self.q_empty, 1)
        self.run_btn = QPushButton("▶  Run queue")
        self.run_btn.setObjectName("primary")
        self.run_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.run_btn.clicked.connect(self._toggle_run)
        l.addWidget(self.run_btn)
        return c

    # ---- bottom-left: activity / log
    def _build_activity(self):
        c, l = self._card()
        hd = QHBoxLayout()
        hd.setSpacing(10)
        hd.addWidget(self._tile("≋"))
        hv = QVBoxLayout()
        hv.setSpacing(0)
        hv.addWidget(self._label("Activity", "title"))
        self.act_sub = self._label("Idle", "sub")
        hv.addWidget(self.act_sub)
        hd.addLayout(hv, 1)
        l.addLayout(hd)
        self.log = QPlainTextEdit()
        self.log.setObjectName("log")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(20000)
        f = QFont("Consolas" if os.name == "nt" else "Monospace")
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setPointSize(9)
        self.log.setFont(f)
        l.addWidget(self.log, 1)
        foot = QHBoxLayout()
        self.pill_clip = self._label("clip 0/0", "pillLabel")
        self.pill_time = self._label("00:00", "pillLabel")
        foot.addWidget(self.pill_clip)
        foot.addStretch(1)
        foot.addWidget(self.pill_time)
        l.addLayout(foot)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        l.addWidget(self.bar)
        return c

    # ---- bottom-middle: settings
    def _build_settings(self):
        c, l = self._card()
        self.set_title = self._label("", "title")
        self.set_sub = self._label("", "sub")
        self.set_tile = self._tile("◎")
        hd = QHBoxLayout()
        hd.setSpacing(10)
        hd.addWidget(self.set_tile)
        hv = QVBoxLayout()
        hv.setSpacing(0)
        hv.addWidget(self.set_title)
        hv.addWidget(self.set_sub)
        hd.addLayout(hv, 1)
        l.addLayout(hd)
        self.stack = QStackedWidget()
        for page in (self._pg_hints(), self._pg_output(), self._pg_input(),
                     self._pg_memory(), self._pg_encoding(), self._pg_paths(), self._pg_appearance()):
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setFrameShape(QFrame.Shape.NoFrame)
            sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            sc.setWidget(page)
            self.stack.addWidget(sc)
        l.addWidget(self.stack, 1)
        b = QPushButton("Copy command")
        b.setObjectName("ghostbig")
        b.setToolTip("Copy the infer.py command for the selected clip")
        b.clicked.connect(self.copy_command)
        l.addWidget(b)
        return c

    def _goto_page(self, i):
        self.stack.setCurrentIndex(i)
        self.nav_group.button(i).setChecked(True)
        self.set_tile.setText(self.NAV[i][0])
        self.set_title.setText(self.NAV[i][1])
        self.set_sub.setText(self.NAV[i][2])

    def _page(self, *items):
        w = QWidget()
        w.setObjectName("pageHost")
        l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 8, 0)
        l.setSpacing(5)
        for it in items:
            if isinstance(it, str):
                c = self._label(it, "cap")
                c.setWordWrap(True)
                l.addWidget(c)
            elif isinstance(it, QLayout):
                l.addLayout(it)
            else:
                l.addWidget(it)
        l.addStretch(1)
        return w

    def _switch(self, key, text, checked=False, tip=""):
        s = self.reg(key, Switch(text))
        s.setChecked(checked)
        if tip:
            s.setToolTip(tip)
        return s

    def _dspin(self, key, lo, hi, step, val):
        s = self.reg(key, QDoubleSpinBox())
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setDecimals(2)
        s.setValue(val)
        s.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        return s

    def _spin(self, key, lo, hi, val):
        s = self.reg(key, QSpinBox())
        s.setRange(lo, hi)
        s.setValue(val)
        s.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        return s

    def _combo(self, key, items, cur=None, editable=False):
        c = self.reg(key, QComboBox())
        c.addItems(items)
        c.setEditable(editable)
        if cur:
            c.setCurrentText(cur)
        return c

    def _pathrow(self, key, text):
        le = self.reg(key, QLineEdit(text))
        b = QPushButton("…")
        b.setObjectName("ctl")
        b.clicked.connect(lambda: self._browse_dir(le))
        r = QHBoxLayout()
        r.addWidget(le, 1)
        r.addWidget(b)
        return le, r

    def _pg_hints(self):
        self.auto_hint = self._switch("auto_hint", "Auto-detect hints", True,
                                      "Use <clip>_AlphaHint.mp4 / <clip>FrameHint.png next to each clip")
        self.hint_q = self._dspin("hint_q", 0, 1, 0.05, 0.95)
        self.carry = self._switch("carry", "Hann carry", True,
                                  "Model feeds its own predictions forward as hints. Off = most literal hint-video mode.")
        self.carry_q = self._dspin("carry_q", 0, 1, 0.05, 0.95)
        return self._page(self.auto_hint, "Hint quality  (0.95 clean matte · 0.75 rough · ≤0.5 scribble)", self.hint_q,
                          self.carry, "Carry hint quality", self.carry_q,
                          "Per clip: select a row, then 'Set hint'. Image = first-frame hint, video = full hint video.")

    def _pg_output(self):
        sw = [self._switch(f"out_{k}", n, k in ("alpha", "fg")) for k, n in
              (("alpha", "Alpha matte"), ("fg", "Foreground"), ("checker", "Checker review"), ("cutout", "Cutout (RGBA)"))]
        self.fmt = self._combo("fmt", ["video", "exr"])
        self.fmt.currentTextChanged.connect(self._sync_enabled)
        self.exr_dtype = self._combo("exr_dtype", ["half", "float"])
        self.despill = self._dspin("despill", 0, 1, 0.05, 0.5)
        self.cutout_lin = self._switch("cutout_lin", "Cutout scene-linear", False, "Video format only")
        return self._page(*sw, "Format  (exr = unclamped linear HDR sequence)", self.fmt, "EXR pixel type", self.exr_dtype,
                          "Despill strength  (checker / cutout)", self.despill, self.cutout_lin)

    def _pg_input(self):
        self.fd_linear = self._switch("fd_linear", "Linear frame folders", False,
                                      "REQUIRED for linear EXR plates, or they get clipped to 0-1")
        self.fd_fps = self._dspin("fd_fps", 1, 240, 1, 24)
        self.test_on = self._switch("test_on", "Test mode (partial clip)")
        self.test_on.stateChanged.connect(self._sync_enabled)
        self.test_n = self._spin("test_n", 1, 100000, 100)
        self.test_mode = self._combo("test_mode", ["begin", "middle", "random_middle"])
        return self._page(self.fd_linear, "FPS for frame folders", self.fd_fps, self.test_on,
                          "Frames", self.test_n, "Start", self.test_mode)

    def _pg_memory(self):
        self.mem_mode = self._combo("mem_mode", ["Auto (recommended)", "Manual"])
        self.mem_mode.currentTextChanged.connect(self._sync_enabled)
        self.chunk = self._spin("chunk", 1, 256, 8)
        self.stride = self._spin("stride", 1, 256, 4)
        self.low_vram = self._switch("low_vram", "Low-VRAM mode", False, "Slower, uses disk")
        self.low_vram.stateChanged.connect(self._sync_enabled)
        self.temp_dir, tr = self._pathrow("temp_dir", "")
        return self._page("Profile  (auto picks window size from free VRAM per clip)", self.mem_mode,
                          "Hann chunk (frames per window)", self.chunk, "Hann stride", self.stride,
                          self.low_vram, "Temp folder (low-VRAM)", tr)

    def _pg_encoding(self):
        self.codec = self.reg("codec", QLineEdit("libx264"))
        self.crf = self._spin("crf", 0, 51, 12)
        self.preset = self._combo("preset", ["ultrafast", "superfast", "veryfast", "faster", "fast",
                                             "medium", "slow", "slower", "veryslow"], "medium")
        self.pix = self._combo("pix", ["yuv444p10le", "yuv444p"], editable=True)
        return self._page("ffmpeg codec", self.codec, "CRF", self.crf, "Preset", self.preset, "Pixel format", self.pix)

    def _pg_paths(self):
        self.out_base, orow = self._pathrow("out_base", str(ROOT / "output"))
        self.py_path = self.reg("python", QLineEdit(default_python()))
        self.skip_existing = self._switch("skip_existing", "Skip finished outputs", True,
                                          "Skip clips whose output folder already has files (resume a batch)")
        self.continue_err = self._switch("continue_err", "Continue on failure", True)
        return self._page("Output base folder (one subfolder per clip)", orow, "Python interpreter", self.py_path,
                          self.skip_existing, self.continue_err)

    # ---- header + appearance
    @staticmethod
    def _tile(glyph):
        t = QLabel(glyph)
        t.setObjectName("tile")
        t.setFixedSize(40, 40)
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return t

    def _build_header(self):
        w = QWidget()
        w.setObjectName("pageHost")
        h = QHBoxLayout(w)
        h.setContentsMargins(6, 0, 6, 0)
        h.setSpacing(10)
        v = QVBoxLayout()
        v.setSpacing(0)
        self.greet = self._label("Ready to key?", "greet")
        self.greet_sub = self._label("", "greetSub")
        v.addWidget(self.greet)
        v.addWidget(self.greet_sub)
        h.addLayout(v, 1)
        look = QPushButton("◐   Appearance")
        look.setObjectName("hbtn")
        look.setCursor(Qt.CursorShape.PointingHandCursor)
        look.clicked.connect(lambda _c=False: self._goto_page(len(self.NAV) - 1))
        add = QPushButton("＋")
        add.setObjectName("hround")
        add.setFixedSize(44, 44)
        add.setToolTip("Add clips")
        add.setCursor(Qt.CursorShape.PointingHandCursor)
        add.clicked.connect(self.add_files_dialog)
        self.edit_btns.append(add)
        h.addWidget(look)
        h.addWidget(add)
        return w

    def _update_greeting(self):
        if not hasattr(self, "greet"):
            return
        n = len(self.jobs)
        if self.running:
            nm = self.cur_job.name if self.cur_job else "starting up"
            self.greet.setText("Keying in progress…")
            self.greet_sub.setText(f"Working on {nm}  ·  {self.done_n}/{self.total} finished")
        elif n == 0:
            self.greet.setText("Ready to key?")
            self.greet_sub.setText("Drop footage anywhere in this window to get started")
        else:
            self.greet.setText(f"{n} clip{'s' if n != 1 else ''} lined up")
            self.greet_sub.setText("Tune the settings, then hit Run queue")

    def _slider_row(self, key, lo, hi, val, suffix="%"):
        s = self.reg(key, QSlider(Qt.Orientation.Horizontal))
        s.setRange(lo, hi)
        s.setValue(val)
        lab = QLabel(f"{val}{suffix}")
        lab.setObjectName("sub")
        lab.setFixedWidth(46)
        lab.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        s.valueChanged.connect(lambda v: lab.setText(f"{v}{suffix}"))
        r = QHBoxLayout()
        r.addWidget(s, 1)
        r.addWidget(lab)
        return s, r

    def _pg_appearance(self):
        self.bg_mode = self._combo("bg_mode", list(PRESETS) + ["Custom image"], "Ember")
        self.bg_path = self.reg("bg_path", QLineEdit(""))
        self.bg_path.setReadOnly(True)
        self.bg_path.setPlaceholderText("No custom image chosen")
        browse = QPushButton("Choose image…")
        browse.setObjectName("pill")
        browse.setCursor(Qt.CursorShape.PointingHandCursor)
        browse.clicked.connect(self.choose_bg)
        reset = QPushButton("Reset look")
        reset.setObjectName("pill")
        reset.setCursor(Qt.CursorShape.PointingHandCursor)
        reset.clicked.connect(self.reset_look)
        btns = QHBoxLayout()
        btns.addWidget(browse)
        btns.addWidget(reset)
        btns.addStretch(1)
        self.bg_blur, blur_row = self._slider_row("bg_blur", 0, 60, 28, " px")
        self.bg_tint, tint_row = self._slider_row("bg_tint", 0, 100, 45)
        self.bg_dim, dim_row = self._slider_row("bg_dim", 0, 80, 35)
        self.accent = self._combo("accent", list(ACCENTS), "Ember")
        return self._page("Background  (built-in wallpaper, or your own image)", self.bg_mode, self.bg_path, btns,
                          "Glass blur  (frosted-glass strength)", blur_row,
                          "Glass tint  (how solid the panels are)", tint_row,
                          "Background dim  (keeps text readable on bright photos)", dim_row,
                          "Accent colour", self.accent,
                          "Tip: dark, moody photos look best. Any PNG / JPG / WebP / BMP works.")

    def choose_bg(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose a background image", "",
                                           "Images (*.png *.jpg *.jpeg *.webp *.bmp);;All files (*)")
        if not f:
            return
        if QPixmap(f).isNull():
            QMessageBox.warning(self, "Can't use that image", f"Qt couldn't read:\n{f}")
            return
        self.bg_path.setText(f)
        self.bg_mode.setCurrentText("Custom image")
        self._ap_timer.start()

    def reset_look(self):
        self.bg_path.setText("")
        self.bg_mode.setCurrentText("Ember")
        self.bg_blur.setValue(28)
        self.bg_tint.setValue(45)
        self.bg_dim.setValue(35)
        self.accent.setCurrentText("Ember")
        self._ap_timer.start()

    def _on_bg_mode(self, text):
        if text == "Custom image" and not self.bg_path.text().strip():
            self.choose_bg()
            if not self.bg_path.text().strip():
                self.bg_mode.setCurrentText("Ember")
            return
        self._ap_timer.start()

    def _connect_appearance(self):
        self._ap_timer = QTimer(self)
        self._ap_timer.setSingleShot(True)
        self._ap_timer.setInterval(40)
        self._ap_timer.timeout.connect(self._apply_appearance)
        for s in (self.bg_blur, self.bg_tint, self.bg_dim):
            s.valueChanged.connect(lambda _v: self._ap_timer.start())
        self.bg_mode.currentTextChanged.connect(self._on_bg_mode)
        self.accent.currentTextChanged.connect(lambda _t: self._ap_timer.start())

    def _apply_appearance(self):
        name = self.accent.currentText()
        if name in ACCENTS and name != self._accent_name:
            THEME["a1"], THEME["a2"] = ACCENTS[name]
            self._accent_name = name
            QApplication.instance().setStyleSheet(build_qss())
            for sw in self.findChildren(Switch):
                sw.update()
        mode, path = self.bg_mode.currentText(), self.bg_path.text().strip()
        if (mode, path) != self._bg_key or self._bg_src is None:
            pm = None
            if mode == "Custom image":
                pm = load_image(path) if path and Path(path).exists() else None
                if pm is None:
                    self._log_line("Custom background missing or unreadable - using Ember instead.\n")
            self._bg_src = pm if pm is not None else get_preset(mode if mode in PRESETS else "Ember")
            self._bg_key = (mode, path)
        self.backdrop.configure(self._bg_src, self.bg_dim.value() / 100.0, self.bg_blur.value(),
                                20 + self.bg_tint.value() * 2)

    def _sync_enabled(self, *_):
        manual = self.mem_mode.currentText() == "Manual"
        self.chunk.setEnabled(manual)
        self.stride.setEnabled(manual)
        self.low_vram.setEnabled(manual)
        self.temp_dir.setEnabled(manual and self.low_vram.isChecked())
        is_exr = self.fmt.currentText() == "exr"
        self.exr_dtype.setEnabled(is_exr)
        self.cutout_lin.setEnabled(not is_exr)
        for wdg in (self.codec, self.crf, self.preset, self.pix):
            wdg.setEnabled(not is_exr)
        t = self.test_on.isChecked()
        self.test_n.setEnabled(t)
        self.test_mode.setEnabled(t)

    # ---- bottom-right: viewer / player
    def _build_viewer(self):
        c, l = self._card()
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(self._tile("◉"))
        hv = QVBoxLayout()
        hv.setSpacing(0)
        hv.addWidget(self._label("Preview", "title"))
        self.v_sub = self._label("—", "sub")
        hv.addWidget(self.v_sub)
        head.addLayout(hv, 1)
        self.loop = self.reg("loop", Switch("Loop"))
        self.loop.setChecked(True)
        self.loop.setFixedWidth(92)
        head.addWidget(self.loop, 0, Qt.AlignmentFlag.AlignTop)
        l.addLayout(head)

        self.viewer = FrameView()
        l.addWidget(self.viewer, 1)

        segbar = QFrame()
        segbar.setObjectName("segbar")
        sl = QHBoxLayout(segbar)
        sl.setContentsMargins(4, 3, 4, 3)
        sl.setSpacing(2)
        self.seg_group = QButtonGroup(self)
        self.seg_group.setExclusive(True)
        self.seg_btns: dict[str, QPushButton] = {}
        for key, label in VIEWS:
            b = QPushButton(label)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.clicked.connect(lambda _c=False, k=key: self._pick_view(k))
            self.seg_group.addButton(b)
            self.seg_btns[key] = b
            sl.addWidget(b, 1)
        l.addWidget(segbar)

        ctl = QHBoxLayout()
        ctl.setSpacing(6)
        ctl.addStretch(1)

        def mk(text, fn, name="ctl"):
            b = QPushButton(text)
            b.setObjectName(name)
            b.clicked.connect(fn)
            return b
        self.play_btn = mk("▶", self._pv_toggle, "play")
        for b in (mk("|◂", lambda: self._pv_show(0)), mk("‹", lambda: self._pv_show(self.pv_idx - 1)),
                  self.play_btn,
                  mk("›", lambda: self._pv_show(self.pv_idx + 1)), mk("▸|", lambda: self._pv_show(len(self.pv_frames) - 1))):
            ctl.addWidget(b)
        ctl.addStretch(1)
        l.addLayout(ctl)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.valueChanged.connect(lambda v: self._pv_show(v, from_slider=True))
        l.addWidget(self.slider)
        self._sync_view_buttons()
        return c

    # ------------------------------------------------------------ drag & drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self.drop.set_hover(True)

    def dragLeaveEvent(self, e):
        self.drop.set_hover(False)

    def dropEvent(self, e):
        self.drop.set_hover(False)
        for u in e.mimeData().urls():
            self.add_path(Path(u.toLocalFile()))
        self._refresh()

    def showEvent(self, e):
        super().showEvent(e)
        if not self._dark_done:
            dark_titlebar(self)
            self._dark_done = True

    # ------------------------------------------------------------ queue mgmt
    def add_files_dialog(self):
        exts = " ".join(f"*{x}" for x in sorted(VIDEO_EXT))
        files, _ = QFileDialog.getOpenFileNames(self, "Add clips", "", f"Video ({exts});;All files (*)")
        for f in files:
            self.add_path(Path(f))
        self._refresh()

    def add_folder_dialog(self):
        d = QFileDialog.getExistingDirectory(self, "Add folder (clips, or a frame sequence)")
        if d:
            self.add_path(Path(d))
            self._refresh()

    def _add_job(self, p: Path):
        if any(j.input == p for j in self.jobs):
            return
        hint = find_companion_hint(p) if self.auto_hint.isChecked() else None
        self.jobs.append(Job(p, hint))

    def add_path(self, p: Path):
        if self.running:
            self._log_line("Can't edit the queue while running.\n")
            return
        if p.is_file():
            if p.suffix.lower() in VIDEO_EXT and not p.stem.endswith("_AlphaHint"):
                self._add_job(p)
            else:
                self._log_line(f"Ignored (not a clip): {p.name}\n")
        elif p.is_dir():
            vids = sorted(f for f in p.iterdir() if f.is_file() and f.suffix.lower() in VIDEO_EXT
                          and not f.stem.endswith("_AlphaHint"))
            if vids:
                for v in vids:
                    self._add_job(v)
            elif has_frames(p):
                self._add_job(p)
            else:
                subs = sorted(s for s in p.iterdir() if s.is_dir() and has_frames(s))
                if not subs:
                    self._log_line(f"Nothing usable in {p}\n")
                for s in subs:
                    self._add_job(s)

    def _selected_rows(self):
        return sorted(self.qlist.row(i) for i in self.qlist.selectedItems())

    def set_hint(self):
        rows = self._selected_rows()
        if not rows or self.running:
            return
        exts = " ".join(f"*{x}" for x in sorted(HINT_IMG_EXT | {".mp4", ".mov", ".mkv"}))
        f, _ = QFileDialog.getOpenFileName(self, "Hint (image = first frame, video = full)", "",
                                           f"Hints ({exts});;All files (*)")
        if f:
            for r in rows:
                self.jobs[r].hint = Path(f)
            self._refresh()

    def clear_hint(self):
        if self.running:
            return
        for r in self._selected_rows():
            self.jobs[r].hint = None
        self._refresh()

    def remove_selected(self):
        if self.running:
            return
        for r in reversed(self._selected_rows()):
            del self.jobs[r]
        self._refresh()

    def clear_done(self):
        if not self.running:
            self.jobs = [j for j in self.jobs if j.status != "Done"]
            self._refresh()

    def clear_all(self):
        if not self.running:
            self.jobs.clear()
            self._refresh()

    def _out_dir(self, job: Job) -> Path:
        return Path(self.out_base.text().strip() or str(ROOT / "output")) / job.name

    def _refresh(self):
        sel = set(self._selected_rows())
        self.qlist.blockSignals(True)
        self.qlist.clear()
        self.rows = []
        for i, _j in enumerate(self.jobs):
            it = QListWidgetItem()
            it.setSizeHint(QSize(0, 62))
            self.qlist.addItem(it)
            r = JobRow()
            self.qlist.setItemWidget(it, r)
            self.rows.append(r)
            if i in sel:
                it.setSelected(True)
        self.qlist.blockSignals(False)
        for i, j in enumerate(self.jobs):
            self.rows[i].update_job(i, j, selected=i in sel)
        n, nh = len(self.jobs), sum(1 for j in self.jobs if j.hint)
        self.qlist.setVisible(bool(n))
        self.q_empty.setVisible(not n)
        self.q_sub.setText(f"{n} clip{'s' if n != 1 else ''} · {nh} with hints" if n else "empty")
        self.drop_count.setText(f"{n} in queue" if n else "queue empty")
        if self.pv_job is not None and self.pv_job not in self.jobs:
            self.load_preview(None)
        self._update_greeting()

    def _set_status(self, job: Job, text: str):
        job.status = text
        if job in self.jobs and self.rows:
            i = self.jobs.index(job)
            self.rows[i].update_job(i, job, self.job_pct, i in set(self._selected_rows()))
            self.qlist.scrollToItem(self.qlist.item(i))

    def _on_sel(self):
        sel = set(self._selected_rows())
        for i, r in enumerate(self.rows):
            r.setProperty("sel", i in sel)
            repolish(r)
        if sel:
            job = self.jobs[min(sel)]
            if job is not self.pv_job:
                self.load_preview(job, "input")

    def _env_check(self):
        ff = shutil.which("ffmpeg") is not None
        inf = INFER.exists()
        parts = [f"ffmpeg {'✓' if ff else '✕ missing'}", f"infer.py {'✓' if inf else '✕ not found'}"]
        self.env_label.setText("  ·  ".join(parts))

    # ----------------------------------------------------- command building
    def build_cmd(self, job: Job) -> list[str]:
        g = lambda k: self.w[k]
        cmd = [self.py_path.text().strip(), "-u", str(INFER),
               "--input", str(job.input), "--output_dir", str(self._out_dir(job))]

        if job.hint:
            video_hint = job.hint.suffix.lower() not in HINT_IMG_EXT
            cmd += ["--hint_video" if video_hint else "--hint_first_frame", str(job.hint)]
            if abs(g("hint_q").value() - 0.95) > 1e-9:
                cmd += ["--hint_quality", f"{g('hint_q').value():g}"]
            if not g("carry").isChecked():
                cmd += ["--no_carry_hint"]
            elif abs(g("carry_q").value() - 0.95) > 1e-9:
                cmd += ["--carry_hint_quality", f"{g('carry_q').value():g}"]

        outs = [k for k in ("alpha", "fg", "checker", "cutout") if g(f"out_{k}").isChecked()]
        if outs and outs != ["alpha", "fg"]:
            cmd += ["--outputs", *outs]

        if g("fmt").currentText() == "exr":
            cmd += ["--output_format", "exr"]
            if g("exr_dtype").currentText() == "float":
                cmd += ["--exr_dtype", "float"]
        else:
            if g("cutout_lin").isChecked():
                cmd += ["--cutout_linear"]
            if g("codec").text().strip() != "libx264":
                cmd += ["--ffmpeg_codec", g("codec").text().strip()]
            if g("crf").value() != 12:
                cmd += ["--crf", str(g("crf").value())]
            if g("preset").currentText() != "medium":
                cmd += ["--preset", g("preset").currentText()]
            if g("pix").currentText().strip() != "yuv444p10le":
                cmd += ["--pix_fmt", g("pix").currentText().strip()]

        if abs(g("despill").value() - 0.5) > 1e-9:
            cmd += ["--despill_strength", f"{g('despill').value():g}"]

        if job.is_dir:
            cmd += ["--frame_dir_fps", f"{g('fd_fps').value():g}"]
            if g("fd_linear").isChecked():
                cmd += ["--frame_dir_linear"]

        if g("mem_mode").currentText() == "Manual":
            cmd += ["--hann_chunk", str(g("chunk").value()), "--hann_stride", str(g("stride").value())]
            if g("low_vram").isChecked():
                cmd += ["--low_vram"]
                if g("temp_dir").text().strip():
                    cmd += ["--temp_dir", g("temp_dir").text().strip()]

        if g("test_on").isChecked():
            cmd += ["--num_frames", str(g("test_n").value()), "--start_mode", g("test_mode").currentText()]
        return cmd

    @staticmethod
    def _quote(cmd: list[str]) -> str:
        return subprocess.list2cmdline(cmd) if os.name == "nt" else shlex.join(cmd)

    def copy_command(self):
        if not self.jobs:
            QMessageBox.information(self, "Copy command", "Add a clip first.")
            return
        rows = self._selected_rows()
        job = self.jobs[rows[0] if rows else 0]
        QApplication.clipboard().setText(self._quote(self.build_cmd(job)))
        self._log_line(f"Command for '{job.name}' copied to clipboard.\n")

    # ---------------------------------------------------------------- running
    def _toggle_run(self):
        self.stop() if self.running else self.start()

    def start(self):
        if self.running:
            return
        if not INFER.exists():
            QMessageBox.critical(self, "infer.py not found",
                                 f"Expected it at:\n{INFER}\n\nPut this script in the CorridorKey2.0 repo root.")
            return
        if shutil.which("ffmpeg") is None:
            if QMessageBox.question(self, "ffmpeg not on PATH",
                                    "The README says ffmpeg must be on PATH. Run anyway?") != QMessageBox.StandardButton.Yes:
                return
        if not self.jobs:
            QMessageBox.information(self, "Queue empty", "Add some clips first.")
            return
        self.queue = [j for j in self.jobs if j.status != "Done"]
        if not self.queue:
            QMessageBox.information(self, "Nothing to do", "Everything is already Done. Clear finished or add more.")
            return
        for j in self.queue:
            self._set_status(j, "Queued")
        self._save_settings()
        self.total, self.done_n, self.failed, self.job_pct = len(self.queue), 0, 0, 0
        self.stop_requested = False
        self.run_t0 = time.time()
        self._set_running(True)
        self._next()

    def _set_running(self, on: bool):
        self.running = on
        self.run_btn.setText("■  Stop" if on else "▶  Run queue")
        self.run_btn.setProperty("running", on)
        repolish(self.run_btn)
        for b in self.edit_btns:
            b.setEnabled(not on)
        self._set_state("running" if on else "idle")
        self._update_greeting()
        if on:
            self.clock.start(1000)
        else:
            self.clock.stop()

    def _tick(self):
        s = int(time.time() - self.run_t0)
        self.pill_time.setText(f"{s // 60:02d}:{s % 60:02d}")
        self._update_greeting()

    def _next(self):
        while True:
            if self.stop_requested or not self.queue:
                return self._finish()
            job = self.queue.pop(0)
            out = self._out_dir(job)
            if self.skip_existing.isChecked() and out.exists() and any(out.iterdir()):
                self._set_status(job, "Skipped")
                self.done_n += 1
                self._log_line(f"--- Skipped (output exists): {job.name}\n")
                continue
            break

        self.cur_job = job
        self.job_pct = 0
        self.job_t0 = time.time()
        self._cr = False
        self._decoder.reset()
        try:
            self._out_dir(job).mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self._log_line(f"Can't create output dir: {e}\n")
        cmd = self.build_cmd(job)
        self._set_status(job, "Running")
        self.act_sub.setText(f"{job.name}")
        self._update_bar()
        self._log_line(f"\n=== [{self.done_n + 1}/{self.total}] {job.input}\n$ {self._quote(cmd)}\n")

        p = QProcess(self)
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.setWorkingDirectory(str(ROOT))
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONUNBUFFERED", "1")
        p.setProcessEnvironment(env)
        p.readyReadStandardOutput.connect(self._on_out)
        p.finished.connect(self._on_finished)
        p.errorOccurred.connect(self._on_error)
        self.proc = p
        p.start(cmd[0], cmd[1:])

    def _on_out(self):
        if not self.proc:
            return
        text = self._decoder.decode(bytes(self.proc.readAllStandardOutput()))
        self._log_chunk(text)
        pcts = re.findall(r"(\d{1,3})\s*%", text)
        if pcts:
            self.job_pct = max(0, min(100, int(pcts[-1])))
            self._update_bar()
            if self.cur_job:
                self._set_status(self.cur_job, "Running")

    def _on_error(self, err):
        if err == QProcess.ProcessError.FailedToStart:
            self._log_line("Failed to start process. Check the Python interpreter in Run & paths.\n")
            self._job_over(False)

    def _on_finished(self, code, status):
        if self.proc:
            tail = self._decoder.decode(bytes(self.proc.readAllStandardOutput()), final=True)
            if tail:
                self._log_chunk(tail)
        self._job_over(code == 0 and status == QProcess.ExitStatus.NormalExit, code)

    def _job_over(self, ok: bool, code: int = -1):
        job = self.cur_job
        if job is None:
            return
        self.cur_job = None
        if self.proc:
            self.proc.deleteLater()
            self.proc = None
        job.elapsed = time.time() - self.job_t0
        if self.stop_requested:
            self._set_status(job, "Stopped")
        elif ok:
            self._set_status(job, "Done")
            self._after_done(job)
        else:
            self.failed += 1
            self._set_status(job, "Failed")
            self._log_line(f"!!! Failed (exit code {code}): {job.name}\n")
        self.done_n += 1
        self.job_pct = 0
        self._update_bar()
        if not ok and not self.continue_err.isChecked():
            self.stop_requested = True
        self._next()

    def _after_done(self, job: Job):
        """If the finished clip is on screen, jump to the best available result view."""
        if self.pv_job is job:
            view = self.pv_view
            if view == "input":
                for k in ("checker", "cutout", "alpha", "fg"):
                    if self._find_out(job, k)[0] is not None:
                        view = k
                        break
            self.load_preview(job, view)

    def stop(self):
        if not self.running:
            return
        self.stop_requested = True
        self._log_line("\n>>> Stop requested\n")
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            pid = self.proc.processId()
            if os.name == "nt" and pid:
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                               creationflags=0x08000000)
            else:
                self.proc.kill()
        else:
            self._finish()

    def _finish(self):
        self._set_running(False)
        self.queue.clear()
        n_done = sum(1 for j in self.jobs if j.status == "Done")
        self.act_sub.setText("Stopped" if self.stop_requested else "Finished")
        self.pill_clip.setText("stopped" if self.stop_requested else f"done · {self.failed} failed")
        self._set_state("idle" if self.stop_requested else ("err" if self.failed else "ok"))
        if not self.stop_requested:
            self.bar.setValue(1000)
        self._log_line(f"\n=== Queue finished. Done: {n_done}, failed: {self.failed}\n")

    def _update_bar(self):
        if self.total:
            self.bar.setValue(int((self.done_n * 100 + self.job_pct) / self.total * 10))
            self.pill_clip.setText(f"clip {min(self.done_n + 1, self.total)}/{self.total}")

    # -------------------------------------------------------------------- log
    def _log_line(self, text: str):
        self._log_chunk(text)

    def _log_chunk(self, text: str):
        cur = self.log.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        for part in re.split(r"(\r\n|\n|\r)", text):
            if part in ("\n", "\r\n"):
                cur.insertText("\n")
                self._cr = False
            elif part == "\r":
                self._cr = True
            elif part:
                if self._cr:  # tqdm-style in-place update
                    cur.movePosition(QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor)
                    cur.removeSelectedText()
                    self._cr = False
                cur.insertText(part)
        self.log.setTextCursor(cur)
        self.log.ensureCursorVisible()

    # ---------------------------------------------------------------- preview
    def _find_out(self, job: Job, key: str):
        out = self._out_dir(job)
        if not out.is_dir():
            return None, "No output yet. Run the queue first."
        vids = sorted(f for f in out.iterdir()
                      if f.is_file() and f.suffix.lower() in VIDEO_EXT and key in f.stem.lower())
        if vids:
            return vids[0], ""
        if any(d.is_dir() and key in d.name.lower() for d in out.iterdir()):
            return None, "EXR sequences can't be previewed here yet."
        return None, f"No '{key}' output found in the output folder."

    def _sync_view_buttons(self):
        job = self.pv_job
        for key, b in self.seg_btns.items():
            if job is None:
                ok = False
            elif key == "input":
                ok = True
            else:
                ok = self._find_out(job, key)[0] is not None
            b.setEnabled(ok)
            b.blockSignals(True)
            b.setChecked(key == self.pv_view and job is not None)
            b.blockSignals(False)

    def _pick_view(self, key):
        if self.pv_job is not None:
            self.load_preview(self.pv_job, key)

    def _pv_cleanup(self):
        self.pv_token += 1
        self.pv_timer.stop()
        self.play_btn.setText("▶")
        if self.pv_proc is not None:
            if self.pv_proc.state() != QProcess.ProcessState.NotRunning:
                self.pv_proc.kill()
            self.pv_proc.deleteLater()
            self.pv_proc = None
        if self.pv_tmp is not None:
            shutil.rmtree(self.pv_tmp, ignore_errors=True)
            self.pv_tmp = None
        self.pv_frames = []

    def load_preview(self, job: Optional[Job], view: str = "input"):
        self._pv_cleanup()
        self.pv_job, self.pv_view = job, view
        self.slider.blockSignals(True)
        self.slider.setRange(0, 0)
        self.slider.blockSignals(False)
        self._sync_view_buttons()
        if job is None:
            self.v_sub.setText("—")
            self.viewer.set_message("Select a clip to preview")
            return
        self.v_sub.setText(f"{job.name} · {view}")
        if view == "input":
            src, err = job.input, ""
        else:
            src, err = self._find_out(job, view)
        if src is None:
            self.viewer.set_message(err)
            return
        if src.is_dir():
            self._pv_from_dir(src)
        else:
            self._pv_extract(src)

    def _pv_from_dir(self, d: Path):
        imgs = sorted(f for f in d.iterdir() if f.is_file() and f.suffix.lower() in QT_IMG_EXT)
        if not imgs:
            exr = any(f.suffix.lower() == ".exr" for f in d.iterdir())
            self.viewer.set_message("EXR sequences can't be previewed here yet." if exr else "No frames found.")
            return
        n = min(len(imgs), 90)
        idxs = [round(i * (len(imgs) - 1) / (n - 1)) for i in range(n)] if n > 1 else [0]
        self.pv_rate = 8.0
        self._pv_set([imgs[i] for i in idxs])

    @staticmethod
    def _probe_duration(src: Path) -> Optional[float]:
        exe = shutil.which("ffprobe")
        if not exe:
            return None
        try:
            kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
            r = subprocess.run([exe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                               capture_output=True, text=True, timeout=8, **kw)
            return float(r.stdout.strip())
        except Exception:
            return None

    def _pv_extract(self, src: Path):
        exe = shutil.which("ffmpeg")
        if not exe:
            self.viewer.set_message("ffmpeg not found on PATH.")
            return
        dur = self._probe_duration(src)
        fps = min(8.0, 90.0 / dur) if dur and dur > 0 else 2.0
        self.pv_rate = fps if fps >= 6 else 8.0
        self.pv_tmp = Path(tempfile.mkdtemp(prefix="ckgui_"))
        self.viewer.set_message("Building preview…")
        token = self.pv_token
        p = QProcess(self)
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.finished.connect(lambda *_a, t=token: self._pv_done(t))
        self.pv_proc = p
        p.start(exe, ["-v", "error", "-y", "-i", str(src), "-vf", f"fps={fps:.4f},scale=560:-2",
                      "-frames:v", "90", "-pix_fmt", "rgba", str(self.pv_tmp / "%04d.png")])

    def _pv_done(self, token: int):
        if token != self.pv_token or self.pv_tmp is None:
            return
        frames = sorted(self.pv_tmp.glob("*.png"))
        if not frames:
            msg = bytes(self.pv_proc.readAllStandardOutput()).decode("utf-8", "replace")[-300:] if self.pv_proc else ""
            self.viewer.set_message("Couldn't build a preview for this file.")
            self._log_line(f"[preview] ffmpeg produced no frames. {msg}\n")
            return
        self._pv_set(frames)

    def _pv_set(self, frames: list[Path]):
        self.pv_frames = frames
        self.slider.blockSignals(True)
        self.slider.setRange(0, len(frames) - 1)
        self.slider.blockSignals(False)
        self._pv_show(0)

    def _pv_show(self, i: int, from_slider: bool = False):
        if not self.pv_frames:
            return
        i = max(0, min(len(self.pv_frames) - 1, i))
        self.pv_idx = i
        self.viewer.set_pixmap(QPixmap(str(self.pv_frames[i])))
        if not from_slider:
            self.slider.blockSignals(True)
            self.slider.setValue(i)
            self.slider.blockSignals(False)
        if self.pv_job:
            self.v_sub.setText(f"{self.pv_job.name} · {self.pv_view} · {i + 1}/{len(self.pv_frames)}")

    def _pv_toggle(self):
        if not self.pv_frames:
            return
        if self.pv_timer.isActive():
            self.pv_timer.stop()
            self.play_btn.setText("▶")
        else:
            self.pv_timer.start(int(1000 / self.pv_rate))
            self.play_btn.setText("❚❚")

    def _pv_tick(self):
        i = self.pv_idx + 1
        if i >= len(self.pv_frames):
            if self.loop.isChecked():
                i = 0
            else:
                self.pv_timer.stop()
                self.play_btn.setText("▶")
                return
        self._pv_show(i)

    # --------------------------------------------------------------- settings
    def _browse_dir(self, line: QLineEdit):
        d = QFileDialog.getExistingDirectory(self, "Choose folder", line.text())
        if d:
            line.setText(d)
            self._refresh()

    def _save_settings(self):
        s = QSettings("CorridorKeyGUI", "settings_v2")
        for k, wdg in self.w.items():
            if isinstance(wdg, QCheckBox):
                s.setValue(k, wdg.isChecked())
            elif isinstance(wdg, (QSpinBox, QDoubleSpinBox, QSlider)):
                s.setValue(k, wdg.value())
            elif isinstance(wdg, QComboBox):
                s.setValue(k, wdg.currentText())
            elif isinstance(wdg, QLineEdit):
                s.setValue(k, wdg.text())

    def _load_settings(self):
        s = QSettings("CorridorKeyGUI", "settings_v2")
        for k, wdg in self.w.items():
            if not s.contains(k):
                continue
            v = s.value(k)
            try:
                if isinstance(wdg, QCheckBox):
                    wdg.setChecked(str(v).lower() in ("true", "1"))
                elif isinstance(wdg, (QSpinBox, QSlider)):
                    wdg.setValue(int(v))
                elif isinstance(wdg, QDoubleSpinBox):
                    wdg.setValue(float(v))
                elif isinstance(wdg, QComboBox):
                    wdg.setCurrentText(str(v))
                elif isinstance(wdg, QLineEdit):
                    wdg.setText(str(v))
            except (TypeError, ValueError):
                pass
        if not Path(self.py_path.text()).exists():
            self.py_path.setText(default_python())

    def closeEvent(self, e):
        if self.running:
            if QMessageBox.question(self, "Quit", "A job is running. Stop it and quit?") \
                    != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            self.stop()
        self._pv_cleanup()
        self._save_settings()
        e.accept()


def apply_theme(app: QApplication):
    app.setStyle("Fusion")
    if hasattr(app.styleHints(), "setColorScheme"):
        try:
            app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
        except Exception:
            pass
    pal = QPalette()
    for role, col in ((QPalette.ColorRole.Window, "#14100d"), (QPalette.ColorRole.WindowText, "#f2ebe4"),
                      (QPalette.ColorRole.Base, "#100c0a"), (QPalette.ColorRole.AlternateBase, "#14100d"),
                      (QPalette.ColorRole.Text, "#f2ebe4"), (QPalette.ColorRole.Button, "#1a1411"),
                      (QPalette.ColorRole.ButtonText, "#f2ebe4"), (QPalette.ColorRole.Highlight, THEME["a1"]),
                      (QPalette.ColorRole.HighlightedText, "#ffffff"), (QPalette.ColorRole.ToolTipBase, "#1a1411"),
                      (QPalette.ColorRole.ToolTipText, "#f2ebe4"), (QPalette.ColorRole.PlaceholderText, "#8d8279")):
        pal.setColor(role, QColor(col))
    app.setPalette(pal)
    f = QFont()
    f.setFamilies(["Inter", "Segoe UI Variable", "Segoe UI", "SF Pro Text", "Helvetica Neue", "Arial"])
    f.setPointSize(10)
    app.setFont(f)
    app.setStyleSheet(build_qss())


def make_app_icon() -> QIcon:
    """Logo drawn in code so the window/taskbar icon needs no data file (works inside the .exe)."""
    icon = QIcon()
    for size in (256, 128, 64, 32, 16):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0.5, 0.5, size - 1, size - 1), size * 0.225, size * 0.225)
        g = QLinearGradient(0, 0, size, size)
        g.setColorAt(0, QColor("#ff6a2c"))
        g.setColorAt(1, QColor("#ffc442"))
        p.fillPath(path, QBrush(g))
        sheen = QLinearGradient(0, 0, 0, size * 0.5)
        sheen.setColorAt(0, QColor(255, 255, 255, 80))
        sheen.setColorAt(1, QColor(255, 255, 255, 0))
        p.setClipPath(path)
        p.fillRect(QRectF(0, 0, size, size * 0.5), QBrush(sheen))
        p.setClipping(False)
        f = QFont("Segoe UI", 1)
        f.setBold(True)
        f.setPixelSize(int(size * 0.44))
        p.setFont(f)
        p.setPen(QColor("white"))
        p.drawText(QRectF(0, 0, size, size), int(Qt.AlignmentFlag.AlignCenter.value), "CK")
        p.end()
        icon.addPixmap(pm)
    return icon


def main():
    if os.name == "nt":
        try:  # own taskbar identity, so the taskbar shows our icon instead of python's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CorridorKey.GUI.2")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setWindowIcon(make_app_icon())
    apply_theme(app)
    win = MainWindow()
    win.show()
    for a in sys.argv[1:]:
        win.add_path(Path(a))
    win._refresh()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
