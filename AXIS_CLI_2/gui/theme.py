"""Design tokens. Near-monochrome graphite; the only colour in the interface comes from the three axis
hues of the AXIS mark (x red, y green, z blue), used sparingly. Glow exists in exactly one place: the orb."""
from PySide6.QtGui import QColor, QFont, QFontDatabase

BG = "#0c0d10"
SURFACE = "#15161b"
SURFACE_HI = "#1c1d23"
LINE = "#262831"
TEXT = "#ececf0"
DIM = "#9a9ca7"
FAINT = "#5d5f6a"
ACCENT = TEXT                     # selection and focus are just brighter text, not a new colour

AX_X = "#e8707a"
AX_Y = "#7dd58f"
AX_Z = "#74a5ff"
RED, AMBER, GREEN, BLUE = "#ef7b7b", "#e8b867", "#79d49a", "#74a5ff"
ORB = "#7fd6ff"

EXT_COLORS = {"py": AMBER, "md": BLUE, "txt": DIM, "pdf": RED, "docx": BLUE, "ino": GREEN, "json": DIM,
              "html": AMBER, "css": BLUE, "js": AMBER, "obj": AX_X, "stl": AX_X}

_UI = ("SF Pro Text", ".AppleSystemUIFont", "Inter", "Helvetica Neue", "Segoe UI", "Cantarell", "DejaVu Sans", "Arial")
_MONO = ("SF Mono", "Menlo", "JetBrains Mono", "Consolas", "DejaVu Sans Mono", "Liberation Mono", "Courier New")
_cache = {}
WEIGHTS = {"regular": QFont.Weight.Normal, "medium": QFont.Weight.Medium, "semibold": QFont.Weight.DemiBold,
           "bold": QFont.Weight.Bold}


def qcolor(value, alpha=255):
    c = QColor(value)
    c.setAlpha(int(alpha))
    return c


def _pick(candidates):
    families = set(QFontDatabase.families())
    for f in candidates:
        if f in families:
            return f
    return candidates[-1]


def ui_family():
    return _pick(_UI)


def mono_family():
    return _pick(_MONO)


def ui(size=13, weight="regular"):
    key = ("u", size, weight)
    if key not in _cache:
        f = QFont(ui_family())
        f.setPixelSize(int(size))
        f.setWeight(WEIGHTS[weight])
        _cache[key] = f
    return QFont(_cache[key])


def mono(size=12, weight="regular"):
    key = ("m", size, weight)
    if key not in _cache:
        f = QFont(mono_family())
        f.setPixelSize(int(size))
        f.setWeight(WEIGHTS[weight])
        f.setStyleHint(QFont.Monospace)
        _cache[key] = f
    return QFont(_cache[key])
