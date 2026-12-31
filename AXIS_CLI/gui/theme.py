"""Shared colors and fonts for the AXIS interface."""
from PySide6.QtGui import QColor, QFont, QFontDatabase

BG = "#101113"
SURFACE = "#17181a"
SURFACE2 = "#202124"
BORDER = "#303236"
GRID = "#26272a"
TEXT = "#f2f2f2"
DIM = "#a0a1a4"
FAINT = "#66686c"
CYAN = "#5795ff"
GOLD = DIM
RED = "#d0d0d0"
GREEN = "#e0e0e0"
VIOLET = "#b7b8bb"
SERIES = [CYAN, "#d5d5d5", "#a8a8a8", "#858585", "#eeeeee", "#6d6d6d"]

EXT_COLORS = {"py": DIM, "md": CYAN, "txt": DIM, "pdf": DIM, "docx": DIM, "ino": DIM,
              "json": DIM, "html": DIM, "css": DIM, "js": DIM, "obj": DIM, "stl": DIM}

_MONO = ("JetBrains Mono", "SF Mono", "Menlo", "Consolas", "DejaVu Sans Mono", "Liberation Mono", "Courier New")
_UI = ("Inter", "SF Pro Text", "Helvetica Neue", "Segoe UI", "DejaVu Sans", "Arial")
_cache = {}


def qcolor(value, alpha=255):
    c = QColor(value)
    c.setAlpha(alpha)
    return c


def _pick(candidates):
    families = set(QFontDatabase.families())
    for f in candidates:
        if f in families:
            return f
    return candidates[-1]


def mono(size=10, bold=False, spacing=0.0):
    key = ("m", size, bold, spacing)
    if key not in _cache:
        f = QFont(_pick(_MONO))
        f.setPointSizeF(size)
        f.setBold(bold)
        f.setStyleHint(QFont.Monospace)
        if spacing:
            f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
        _cache[key] = f
    return QFont(_cache[key])


def ui(size=10, bold=False, spacing=0.0):
    key = ("u", size, bold, spacing)
    if key not in _cache:
        f = QFont(_pick(_UI))
        f.setPointSizeF(size)
        f.setBold(bold)
        if spacing:
            f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
        _cache[key] = f
    return QFont(_cache[key])


def mono_family():
    return _pick(_MONO)


def ui_family():
    return _pick(_UI)
