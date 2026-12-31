"""The 'core': a reactor-like figure built from parametric curves.
    ring k:  r(theta) = R_k * (1 + A * sin(n_k * theta + w_k * t))      (rosettes that breathe)
plus a radar sweep (conical gradient) and rotating arc segments. State changes amplitude, speed and hue.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QConicalGradient, QPainter, QPainterPath, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

from gui import paint, theme
from gui.theme import qcolor

STATES = {   # amplitude, speed, color, label
    "idle": (0.035, 0.55, theme.CYAN, "STANDING BY"),
    "busy": (0.075, 2.4, theme.CYAN, "PROCESSING"),
    "ask": (0.05, 1.0, theme.GOLD, "AWAITING YOU"),
    "ok": (0.05, 1.2, theme.GREEN, "DONE"),
    "error": (0.09, 1.6, theme.RED, "SOMETHING WENT WRONG"),
}


class OrbWidget(QWidget):
    def __init__(self, mini=False, parent=None):
        super().__init__(parent)
        self.mini = mini
        self.t = 0.0
        self.state = "idle"
        self._amp, self._speed = STATES["idle"][0], STATES["idle"][1]
        self._pulse = None        # seconds since a success/ask pulse began
        self._flash = 0.0         # seconds remaining of a state tint
        self.setMinimumSize(36, 36)

    def set_state(self, state, hold=None):
        if state not in STATES:
            return
        if state in ("ok", "ask", "error") and state != self.state:
            self._pulse = 0.0
        self.state = state
        self._flash = hold or 0.0
        self.update()

    def tick(self, dt):
        """Advance the animation by dt seconds (called by the scheduler at the current fps)."""
        amp, speed, _, _ = STATES[self.state]
        k = min(1.0, dt * 6)                     # ease toward the state's parameters
        self._amp += (amp - self._amp) * k
        self._speed += (speed - self._speed) * k
        self.t += dt * self._speed
        if self._pulse is not None:
            self._pulse += dt
            if self._pulse > 0.9:
                self._pulse = None
        if self._flash > 0:
            self._flash -= dt
            if self._flash <= 0 and self.state in ("ok", "error"):
                self.state = "idle"
        self.update()

    # ------------------------------------------------------------------ caches
    def _geometry(self):
        w, h = self.width(), self.height()
        label_h = 0 if self.mini else 22
        return w, h, label_h, w / 2, (h - label_h) / 2, min(w, h - label_h) / 2 - 3

    def _rebuild_cache(self, color):
        """Static layers (core glow, tick ring) and the radar-sweep wedge are drawn ONCE, then reused."""
        w, h, label_h, cx, cy, R = self._geometry()
        dpr = self.devicePixelRatioF()
        self._static = QPixmap(int(w * dpr), int(h * dpr))
        self._static.setDevicePixelRatio(dpr)
        self._static.fill(Qt.transparent)
        q = QPainter(self._static)
        q.setRenderHint(QPainter.Antialiasing)
        g = QRadialGradient(QPointF(cx, cy), R)
        g.setColorAt(0, qcolor(color, 70))
        g.setColorAt(0.55, qcolor(color, 16))
        g.setColorAt(1, qcolor(color, 0))
        q.setPen(Qt.NoPen)
        q.setBrush(QBrush(g))
        q.drawEllipse(QPointF(cx, cy), R, R)
        if not self.mini:
            q.setPen(paint.pen(theme.FAINT, 1, 200, Qt.FlatCap))
            for i in range(72):
                a = i * math.tau / 72
                inner = R * (0.93 if i % 6 else 0.89)
                q.drawLine(QPointF(cx + math.cos(a) * inner, cy + math.sin(a) * inner),
                           QPointF(cx + math.cos(a) * R * 0.97, cy + math.sin(a) * R * 0.97))
        q.end()
        self._sweep = None
        if not self.mini:
            size = int(R * 2 * 0.98) + 2
            self._sweep = QPixmap(int(size * dpr), int(size * dpr))
            self._sweep.setDevicePixelRatio(dpr)
            self._sweep.fill(Qt.transparent)
            q = QPainter(self._sweep)
            q.setRenderHint(QPainter.Antialiasing)
            cg = QConicalGradient(QPointF(size / 2, size / 2), 0)
            cg.setColorAt(0.0, qcolor(color, 85))
            cg.setColorAt(0.25, qcolor(color, 0))
            cg.setColorAt(1.0, qcolor(color, 0))
            q.setPen(Qt.NoPen)
            q.setBrush(QBrush(cg))
            q.drawEllipse(QPointF(size / 2, size / 2), size / 2 - 1, size / 2 - 1)
            q.end()
        self._cache_key = (w, h, color, dpr)

    def resizeEvent(self, e):
        self._cache_key = None

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h, label_h, cx, cy, R = self._geometry()
        color = STATES[self.state][2]
        if getattr(self, "_cache_key", None) != (w, h, color, self.devicePixelRatioF()):
            self._rebuild_cache(color)
        t = self.t
        p.drawPixmap(0, 0, self._static)

        if self._sweep is not None:  # rotate the pre-rendered wedge instead of filling a gradient each frame
            p.save()
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.translate(cx, cy)
            p.rotate(-math.degrees(t * 0.8))
            half = self._sweep.width() / self._sweep.devicePixelRatio() / 2
            p.drawPixmap(QPointF(-half, -half), self._sweep)
            p.restore()

        # breathing rosettes r(theta) = R_k (1 + A sin(n theta + phase)), all rings stroked as ONE path
        rings = ((0.84, 3, 1.0), (0.64, 5, -1.3), (0.44, 7, 1.7)) if not self.mini else ((0.80, 3, 1.0), (0.52, 5, -1.3))
        steps = 72 if not self.mini else 44
        path = QPainterPath()
        for scale, n, rate in rings:
            for i in range(steps + 1):
                th = i * math.tau / steps
                r = R * scale * (1 + self._amp * math.sin(n * th + rate * t))
                pt = QPointF(cx + r * math.cos(th), cy + r * math.sin(th))
                path.moveTo(pt) if i == 0 else path.lineTo(pt)
        paint.glow_path(p, path, color, 1.25 if not self.mini else 1.1, 0.9, wide=False)

        # rotating arc segments: cyan pair as one path, the gold one separately
        arcR = R * (0.97 if not self.mini else 0.95)
        rect = QRectF(cx - arcR, cy - arcR, arcR * 2, arcR * 2)
        main, accent = QPainterPath(), QPainterPath()
        for i, (span, rate) in enumerate(((70, 40), (40, -65), (24, 95))):
            start = (t * rate * 6 + i * 120) % 360
            target = accent if i == 1 else main
            target.arcMoveTo(rect, start)
            target.arcTo(rect, start, span)
        paint.glow_path(p, main, color, 1.6 if not self.mini else 1.3, 0.7, wide=False)
        paint.glow_path(p, accent, theme.GOLD, 1.6 if not self.mini else 1.3, 0.7, wide=False)

        if self._pulse is not None:  # expanding pulse ring on state changes
            k = self._pulse / 0.9
            pr = R * (0.4 + 0.75 * k)
            p.setPen(paint.pen(color, 1.5, int(190 * (1 - k))))
            p.drawEllipse(QPointF(cx, cy), pr, pr)

        p.setPen(Qt.NoPen)
        p.setBrush(qcolor(color, 235))
        p.drawEllipse(QPointF(cx, cy), R * 0.07, R * 0.07)
        if not self.mini:
            paint.text(p, 0, h - label_h + 2, STATES[self.state][3], color, theme.ui(7.5, True, 2.4), Qt.AlignHCenter, w)
