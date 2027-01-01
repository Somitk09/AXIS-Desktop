"""File toss: your project's files as quiet discs. Pick one up, fling it, sink it in the bin.
While aiming, the real projectile path y = y0 + vy t + g t^2 / 2 is previewed (green = it will land in the bin)."""
import math
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from gui import theme
from gui.anim import AnimatedFloat, lerp_color
from gui.physics import Ball, World
from gui.theme import qcolor

BALL_R = 15.0


class FileToss(QWidget):
    trashRequested = Signal(str)
    openRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.world = World(300, 200)
        self.by_path = {}
        self.drag = None
        self.hover = None
        self.trashed = 0
        self._last = time.monotonic()
        self.lit = AnimatedFloat(0.0, 180, parent=self)       # bin brightens when a ball hovers near it
        self.gulp = AnimatedFloat(0.0, 260, parent=self)      # tiny swell when something goes in
        for a in (self.lit, self.gulp):
            a.changed.connect(lambda _: self.update())
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)
        self.setMouseTracking(True)
        self.setMinimumHeight(180)

    def resizeEvent(self, e):
        self.world.set_size(max(self.width(), 160), max(self.height(), 120))
        self._wake()

    def _wake(self):
        if not self.timer.isActive() and self.world.active():
            self._last = time.monotonic()
            self.timer.start()

    def set_files(self, paths):
        paths = [str(p) for p in paths]
        for path in list(self.by_path):
            if path not in paths:
                self.world.remove(self.by_path.pop(path))
        usable = max(self.world.bin_x - BALL_R * 2, 60)
        for i, path in enumerate(paths):
            if path in self.by_path:
                continue
            seed = sum(ord(c) * (k + 1) for k, c in enumerate(Path(path).name))
            ball = Ball(id=hash(path) & 0xFFFFFF, x=BALL_R + (seed * 37 % int(usable - BALL_R)),
                        y=-BALL_R - (i % 5) * 24.0, r=BALL_R, label=(Path(path).suffix.lstrip(".") or "?")[:3],
                        payload=path)
            self.by_path[path] = self.world.add(ball)
        self._wake()
        self.update()

    def respawn(self, path):
        self.set_files(list(self.by_path) + [str(path)])

    def _tick(self):
        now = time.monotonic()
        dt = min(now - self._last, 1 / 30)
        self._last = now
        for kind, ball in self.world.step(dt):
            if kind == "trashed":
                self.by_path.pop(ball.payload, None)
                self.trashed += 1
                self.gulp.set(0.0)
                self.gulp.to(1.0, 260)
                QTimer.singleShot(260, lambda: self.gulp.to(0.0, 320))
                self.trashRequested.emit(ball.payload)
        if not self.world.active():
            self.timer.stop()
        self.update()

    def _near_bin(self):
        left, right, top = self.world.mouth
        return (self.drag is not None and abs(self.drag.x - (left + right) / 2) < 80 and self.drag.y < top + 50)

    def _ball_at(self, pos):
        for b in reversed(self.world.balls):
            if b.state == "free" and math.hypot(b.x - pos.x(), b.y - pos.y()) <= b.r + 4:
                return b
        return None

    def mousePressEvent(self, e):
        b = self._ball_at(e.position()) if e.button() == Qt.LeftButton else None
        if b:
            self.drag = b
            self.world.grab(b, time.monotonic())
            self.setCursor(Qt.ClosedHandCursor)
            self._wake()

    def mouseMoveEvent(self, e):
        if self.drag:
            self.world.drag_to(self.drag, e.position().x(), e.position().y(), time.monotonic())
            self.lit.to(1.0 if self._near_bin() else 0.0)
            self.update()
            return
        h = self._ball_at(e.position())
        if h is not self.hover:
            self.hover = h
            self.setCursor(Qt.OpenHandCursor if h else Qt.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, e):
        if self.drag:
            self.world.release(self.drag)
            self.drag = None
            self.setCursor(Qt.ArrowCursor)
            self.lit.to(0.0)
            self._wake()
            self.update()

    def mouseDoubleClickEvent(self, e):
        b = self._ball_at(e.position())
        if b:
            if self.drag:
                self.world.release(self.drag)
                self.drag = None
            self.openRequested.emit(b.payload)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        w = self.world
        p.setPen(QPen(qcolor(theme.LINE), 1))
        p.drawLine(QPointF(0, w.h - 0.5), QPointF(w.w, w.h - 0.5))
        self._paint_bin(p)
        for b in w.balls:
            self._paint_ball(p, b)
        self._paint_aim(p)
        if not w.balls and self.drag is None:
            p.setFont(theme.ui(14))
            p.setPen(qcolor(theme.FAINT))
            p.drawText(QRectF(0, 0, w.bin_x - 10, w.h - 20), Qt.AlignCenter,
                       "No files yet.\nTry:  new py   ·   new pdf   ·   new md")

    def _paint_bin(self, p):
        w = self.world
        x, y, bw = w.bin_x, w.bin_y, w.bin_w
        swell = 1.0 + 0.06 * math.sin(self.gulp.value * math.pi)
        p.save()
        p.translate(x + bw / 2, w.h)
        p.scale(swell, swell)
        p.translate(-(x + bw / 2), -w.h)
        color = lerp_color(theme.FAINT, theme.TEXT, self.lit.value)
        path = QPainterPath(QPointF(x, y))
        path.lineTo(x + 6, w.h - 1)
        path.lineTo(x + bw - 6, w.h - 1)
        path.lineTo(x + bw, y)
        pen = QPen(color, 1.6)
        pen.setJoinStyle(Qt.RoundJoin)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.setPen(QPen(qcolor(color, 120), 1))
        for k in (0.33, 0.66):
            p.drawLine(QPointF(x + bw * k, y + 18), QPointF(x + bw * k, w.h - 12))
        p.restore()

    def _paint_ball(self, p, b):
        color = theme.EXT_COLORS.get(Path(b.payload).suffix.lstrip(".").lower(), theme.DIM) if b.payload else theme.DIM
        k = 1.0 - b.sink if b.state == "sinking" else 1.0
        if k <= 0:
            return
        p.save()
        p.translate(b.x, b.y + (b.sink * 14 if b.state == "sinking" else 0))
        p.scale(k, k)
        p.setOpacity(k)
        ring = QRectF(-b.r, -b.r, b.r * 2, b.r * 2)
        lift = 1.0 if (b is self.drag or b is self.hover) else 0.0
        p.setPen(QPen(qcolor(color, 200 + 55 * lift), 1.5))
        p.setBrush(qcolor(theme.SURFACE_HI))
        p.drawEllipse(ring)
        p.setFont(theme.mono(10, "medium"))
        p.setPen(qcolor(color))
        p.drawText(ring, Qt.AlignCenter, b.label)
        p.restore()
        if b is self.hover or b is self.drag:
            name = Path(b.payload).name
            p.setFont(theme.ui(12.5))
            tw = min(p.fontMetrics().horizontalAdvance(name) + 20, self.world.w - 8)
            lx = min(max(b.x - tw / 2, 2), self.world.w - tw - 2)
            ly = b.y - b.r - 34 if b.y > 50 else b.y + b.r + 8
            p.setPen(QPen(qcolor(theme.LINE), 1))
            p.setBrush(qcolor("#202127"))
            p.drawRoundedRect(QRectF(lx, ly, tw, 24), 12, 12)
            p.setPen(qcolor(theme.TEXT))
            p.drawText(QRectF(lx, ly, tw, 24), Qt.AlignCenter, p.fontMetrics().elidedText(name, Qt.ElideRight, int(tw - 14)))

    def _paint_aim(self, p):
        if not self.drag:
            return
        w, b = self.world, self.drag
        vx, vy = w.throw_velocity()
        speed = math.hypot(vx, vy)
        if speed < 60:
            return
        pts, dunk = w.predict(b.x, b.y, vx, vy, b.r)
        color = theme.GREEN if dunk else theme.DIM
        p.setPen(Qt.NoPen)
        for i, (px, py) in enumerate(pts[1:], 1):
            if i % 2:
                p.setBrush(qcolor(color, int(200 * (1 - i / (len(pts) + 2)))))
                p.drawEllipse(QPointF(px, py), 2.2, 2.2)
        p.setFont(theme.mono(11))
        p.setPen(qcolor(theme.GREEN if dunk else theme.FAINT))
        ang = math.degrees(math.atan2(-vy, vx))
        p.drawText(QPointF(4, w.h - 10), f"v {speed:4.0f} px/s   θ {ang:3.0f}°" + ("   → in the bin" if dunk else ""))
