"""The orb: the only glowing thing in the interface. It lives inside the command box and reflects what AXIS is
doing (standing by, working, waiting on you, done, trouble) with a smooth colour and motion change.
    ring k:  r(theta) = R_k (1 + A sin(n_k theta + w_k t))      breathing rosettes
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from gui import theme
from gui.anim import AnimatedFloat, lerp, lerp_color
from gui.theme import qcolor

STATES = {   # amplitude, speed, colour
    "idle": (0.04, 0.5, theme.ORB),
    "busy": (0.09, 2.6, theme.ORB),
    "ask": (0.06, 1.0, theme.AMBER),
    "ok": (0.05, 1.2, theme.GREEN),
    "error": (0.10, 1.6, theme.RED),
}


class OrbWidget(QWidget):
    """Draws a ~34px orb centred in a larger transparent box so its glow can spill out softly."""

    def __init__(self, parent=None, size=76):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.t = 0.0
        self.state = "idle"
        self._amp, self._speed = STATES["idle"][0], STATES["idle"][1]
        self._from = self._to = theme.ORB
        self._blend = AnimatedFloat(1.0, 420, parent=self)
        self._blend.changed.connect(lambda _: self.update())
        self._pulse = None
        self._hold = 0.0

    def color(self):
        return lerp_color(self._from, self._to, self._blend.value)

    def set_state(self, state, hold=0.0):
        if state not in STATES or (state == self.state and not hold):
            return
        self._from = self.color()
        self._to = STATES[state][2]
        self._blend.set(0.0)
        self._blend.to(1.0)
        if state in ("ok", "ask", "error"):
            self._pulse = 0.0
        self.state, self._hold = state, hold
        self.update()

    def tick(self, dt):
        amp, speed, _ = STATES[self.state]
        k = min(1.0, dt * 5)
        self._amp = lerp(self._amp, amp, k)
        self._speed = lerp(self._speed, speed, k)
        self.t += dt * self._speed
        if self._pulse is not None:
            self._pulse += dt
            if self._pulse > 1.0:
                self._pulse = None
        if self._hold > 0:
            self._hold -= dt
            if self._hold <= 0 and self.state in ("ok", "error"):
                self.set_state("idle")
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        R = 15.0
        col = self.color()
        t = self.t
        breath = 0.5 + 0.5 * math.sin(t * 1.3)

        g = QRadialGradient(QPointF(cx, cy), self.width() / 2)          # soft glow, fading to nothing at the edge
        g.setColorAt(0.0, qcolor(col, 120 + 40 * breath))
        g.setColorAt(0.28, qcolor(col, 46 + 16 * breath))
        g.setColorAt(1.0, qcolor(col, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), self.width() / 2, self.width() / 2)

        p.setBrush(Qt.NoBrush)
        for scale, n, rate, alpha in ((1.0, 3, 1.0, 230), (0.66, 5, -1.4, 170), (0.36, 7, 1.9, 120)):
            path = QPainterPath()
            steps = 56
            for i in range(steps + 1):
                th = i * math.tau / steps
                r = R * scale * (1 + self._amp * math.sin(n * th + rate * t))
                pt = QPointF(cx + r * math.cos(th), cy + r * math.sin(th))
                path.moveTo(pt) if i == 0 else path.lineTo(pt)
            pen = QPen(qcolor(col, alpha), 1.25)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.drawPath(path)

        rect = QRectF(cx - R * 1.32, cy - R * 1.32, R * 2.64, R * 2.64)    # two slow orbiting arcs
        for span, rate, off in ((62, 38, 0), (34, -57, 150)):
            path = QPainterPath()
            start = (t * rate * 6 + off) % 360
            path.arcMoveTo(rect, start)
            path.arcTo(rect, start, span)
            pen = QPen(qcolor(col, 200), 1.4)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawPath(path)

        if self._pulse is not None:                                        # state-change ripple
            k = self._pulse
            p.setPen(QPen(qcolor(col, 190 * (1 - k)), 1.4))
            p.drawEllipse(QPointF(cx, cy), R * (1.0 + 1.1 * k), R * (1.0 + 1.1 * k))
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor(col, 255))
        p.drawEllipse(QPointF(cx, cy), 2.6, 2.6)
