"""The AXIS mark: a 3D coordinate frame seen the way Desmos 3D opens, from a 45 degree azimuth with z up.
Only the three main axes are drawn (with unit ticks); no mesh, no planes.

Projection (orthographic turntable camera):  right = (-sin a, cos a, 0)
                                             up    = (-sin e cos a, -sin e sin a, cos e)
At a = 45 deg and e = arctan(1/sqrt 2) = 35.264 deg this is the true isometric view: all three axes are
foreshortened equally (x falls to the lower left, y to the lower right, z points up).
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from gui import theme
from gui.anim import AnimatedFloat, OUT
from gui.theme import qcolor

AZIMUTH = math.radians(45.0)
ELEVATION = math.atan(1 / math.sqrt(2))          # 35.264 deg: equal foreshortening on all axes
AXES = (("x", (1, 0, 0), theme.AX_X), ("y", (0, 1, 0), theme.AX_Y), ("z", (0, 0, 1), theme.AX_Z))
RANGE = 5                                         # units drawn each side of the origin


def project(point, az=AZIMUTH, el=ELEVATION):
    """3D point (x, y, z) -> screen (sx, sy) with sy pointing UP (flip when drawing)."""
    x, y, z = point
    right = (-math.sin(az), math.cos(az), 0.0)
    up = (-math.sin(el) * math.cos(az), -math.sin(el) * math.sin(az), math.cos(el))
    return (x * right[0] + y * right[1] + z * right[2], x * up[0] + y * up[1] + z * up[2])


def axis_segment(direction, t0, t1, scale, center, az=AZIMUTH, el=ELEVATION):
    """Screen endpoints (y-down, pixels) of the axis between parameters t0..t1 (in units)."""
    out = []
    for t in (t0, t1):
        sx, sy = project(tuple(d * t for d in direction), az, el)
        out.append((center[0] + sx * scale, center[1] - sy * scale))
    return out


def _ease(t):
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def paint_frame(p, center, scale, progress=1.0, alpha=1.0, pulse=None, label_font=None, width=1.4,
                negatives=True, ticks=True):
    """Draw the mark. progress 0..1 grows the axes out of the origin (x, then y, then z)."""
    cx, cy = center
    for i, (name, direction, color) in enumerate(AXES):
        k = _ease((progress - i * 0.14) / 0.62)           # staggered growth
        if k <= 0:
            continue
        if negatives:                                       # negative half: faint and dashed
            neg = axis_segment(direction, 0, -RANGE * k, scale, center)
            pen = QPen(qcolor(color, 255 * 0.45 * alpha), width, Qt.DashLine)
            pen.setDashPattern([2.5, 4.5])
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(*neg[0]), QPointF(*neg[1]))
        pos = axis_segment(direction, 0, RANGE * k, scale, center)
        pen = QPen(qcolor(color, 255 * alpha), width)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(*pos[0]), QPointF(*pos[1]))
        tick_a = _ease((progress - 0.45 - i * 0.05) / 0.45)
        if ticks and tick_a > 0:                            # unit ticks, perpendicular to the axis on screen
            (x0, y0), (x1, y1) = pos
            dx, dy = x1 - x0, y1 - y0
            n = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / n, dx / n
            p.setPen(QPen(qcolor(color, 255 * 0.7 * alpha * tick_a), 1.0))
            for u in range(1, int(RANGE * k) + 1):
                tx, ty = axis_segment(direction, u, u, scale, center)[0]
                p.drawLine(QPointF(tx - nx * 2.6, ty - ny * 2.6), QPointF(tx + nx * 2.6, ty + ny * 2.6))
        if label_font is not None and k > 0.85:
            ex, ey = axis_segment(direction, RANGE + 0.7, RANGE + 0.7, scale, center)[0]
            p.setFont(label_font)
            p.setPen(qcolor(color, 255 * 0.9 * alpha))
            p.drawText(QRectF(ex - 10, ey - 10, 20, 20), Qt.AlignCenter, name)
        if pulse is not None and k > 0.95:                 # a soft light travelling out along the axis
            for tail in range(4):
                u = ((pulse - tail * 0.035 - i * 0.12) % 1.0) * RANGE
                px, py = axis_segment(direction, u, u, scale, center)[0]
                p.setPen(Qt.NoPen)
                p.setBrush(qcolor(color, 255 * alpha * (0.9 - tail * 0.22)))
                p.drawEllipse(QPointF(px, py), 2.6 - tail * 0.4, 2.6 - tail * 0.4)
    p.setPen(Qt.NoPen)
    p.setBrush(qcolor(theme.TEXT, 255 * 0.7 * alpha))
    p.drawEllipse(QPointF(cx, cy), 2.2, 2.2)


class AxesLogo(QWidget):
    """The mark as a large, quiet background watermark. Draws itself in when shown; while AXIS is working,
    a faint light travels outward along the axes."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.progress = AnimatedFloat(0.0, 1500, OUT, self)
        self.opacity = AnimatedFloat(1.0, 400, OUT, self)
        self.progress.changed.connect(lambda _: self.update())
        self.opacity.changed.connect(lambda _: self.update())
        self.pulse = None
        self.busy = False

    def play_intro(self):
        self.progress.set(0.0)
        self.progress.to(1.0, 1500)

    def set_strength(self, v):
        self.opacity.to(v, 400)

    def set_busy(self, busy):
        self.busy = busy
        if not busy:
            self.pulse = None
            self.update()

    def tick(self, dt):
        if self.busy:
            self.pulse = ((self.pulse or 0.0) + dt * 0.55) % 1.0
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        scale = min(self.width(), self.height()) * 0.075
        center = (self.width() * 0.5, self.height() * 0.5 + scale * 0.4)
        paint_frame(p, center, scale, self.progress.value, 0.22 * self.opacity.value, self.pulse,
                    theme.ui(13, "medium"), 1.4)


def mark_pixmap(size, alpha=1.0):
    """The mark as a standalone icon (tray, title bar): three solid axes meeting at the origin."""
    global RANGE
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    saved, RANGE = RANGE, 4
    try:
        scale = size * 0.16
        paint_frame(p, (size / 2, size / 2 + scale * 0.55), scale, 1.0, alpha, None, None, max(1.6, size / 14),
                    negatives=False, ticks=False)
    finally:
        RANGE = saved
    p.end()
    return pm
