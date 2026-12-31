"""Sandbox: your active project's files as balls. Pick one up, fling it, and sink it in the bin.
While you aim, the exact projectile path y = y0 + vy t + g t^2 / 2 is previewed (green = it will dunk)."""
import math
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainterPath

from gui import paint, physics, theme
from gui.physics import Ball, World
from gui.theme import qcolor
from gui.widgets.panel import HEADER, Panel

BALL_R = 14.0


class SandboxPanel(Panel):
    title = "Sandbox"
    index = 4
    trashRequested = Signal(str)
    openRequested = Signal(str)
    undoRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.world = World(300, 180)
        self.by_path = {}
        self.drag = None
        self.hover = None
        self.toast = None            # (text, undoable)
        self._undo_rect = QRectF()
        self.trashed = 0
        self._last = time.monotonic()
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)
        self.setMouseTracking(True)

    # ------------------------------------------------------------------ geometry
    def arena(self):
        return QRectF(14, HEADER + 2, self.width() - 28, self.height() - HEADER - 14)

    def resizeEvent(self, e):
        a = self.arena()
        self.world.set_size(max(a.width(), 120), max(a.height(), 80))
        self._wake()

    def _wake(self):
        if not self.timer.isActive() and self.world.active():
            self._last = time.monotonic()
            self.timer.start()

    # --------------------------------------------------------------------- files
    def set_files(self, paths):
        paths = [str(p) for p in paths]
        for path in list(self.by_path):
            if path not in paths:
                self.world.remove(self.by_path.pop(path))
        a = self.arena()
        usable = max(self.world.bin_x - BALL_R * 2, 60)
        for i, path in enumerate(paths):
            if path in self.by_path:
                continue
            seed = sum(ord(c) * (k + 1) for k, c in enumerate(Path(path).name))
            x = BALL_R + (seed * 37 % int(usable - BALL_R))
            ball = Ball(id=hash(path) & 0xFFFFFF, x=x, y=-BALL_R - (i % 5) * 22.0, r=BALL_R,
                        label=(Path(path).suffix.lstrip(".") or "?")[:3].upper(), payload=path)
            self.by_path[path] = self.world.add(ball)
        self._wake()
        self.update()

    def respawn(self, path):
        self.set_files(list(self.by_path) + [str(path)])

    def show_toast(self, text, undoable=False, seconds=7):
        self.toast = (text, undoable)
        QTimer.singleShot(int(seconds * 1000), self._expire_toast)
        self.update()

    def _expire_toast(self):
        self.toast = None
        self.update()

    # ------------------------------------------------------------------- physics
    def _tick(self):
        now = time.monotonic()
        dt = min(now - self._last, 1 / 30)
        self._last = now
        for kind, ball in self.world.step(dt):
            if kind == "trashed":
                self.by_path.pop(ball.payload, None)
                self.trashed += 1
                self.trashRequested.emit(ball.payload)
        if not self.world.active():
            self.timer.stop()
        self.update()

    def _to_world(self, pos):
        a = self.arena()
        return pos.x() - a.left(), pos.y() - a.top()

    def _ball_at(self, pos):
        x, y = self._to_world(pos)
        for b in reversed(self.world.balls):
            if b.state == "free" and math.hypot(b.x - x, b.y - y) <= b.r + 4:
                return b
        return None

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self.toast and self.toast[1] and self._undo_rect.contains(e.position()):
            self.undoRequested.emit()
            self.toast = None
            self.update()
            return
        b = self._ball_at(e.position())
        if b:
            self.drag = b
            self.world.grab(b, time.monotonic())
            self.setCursor(Qt.ClosedHandCursor)
            self._wake()
            self.update()

    def mouseMoveEvent(self, e):
        if self.drag:
            x, y = self._to_world(e.position())
            self.world.drag_to(self.drag, x, y, time.monotonic())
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
            self._wake()
            self.update()

    def mouseDoubleClickEvent(self, e):
        b = self._ball_at(e.position())
        if b:
            if self.drag:
                self.world.release(self.drag)
                self.drag = None
            self.openRequested.emit(b.payload)

    # --------------------------------------------------------------------- paint
    def paint_content(self, p, r):
        a = self.arena()
        w = self.world
        p.save()
        p.translate(a.topLeft())
        # floor + faint grid
        p.setPen(paint.pen(theme.GRID, 1))
        for gx in range(0, int(w.w), 28):
            p.drawLine(QPointF(gx, 0), QPointF(gx, w.h))
        p.setPen(paint.pen(theme.FAINT, 1, 255, Qt.FlatCap))
        p.drawLine(QPointF(0, w.h - 0.5), QPointF(w.w, w.h - 0.5))
        self._paint_bin(p)
        for b in w.balls:
            self._paint_ball(p, b)
        self._paint_aim(p)
        p.restore()

        if self.drag is None and not w.balls:
            paint.text(p, a.left(), a.center().y() - 16, "No files in this project yet.", theme.DIM, theme.ui(9.5),
                       Qt.AlignHCenter, a.width() - w.bin_w)
            paint.text(p, a.left(), a.center().y() + 2, "new py · new pdf · new md", theme.CYAN, theme.mono(8.5),
                       Qt.AlignHCenter, a.width() - w.bin_w)
        paint.text(p, a.left() + 2, a.top() + 2, "y(t) = y₀ + v·t + ½ g t²", theme.FAINT, theme.mono(7.5))
        paint.text(p, a.left() + 2, a.top() + 15, f"g = {physics.G:.0f} px/s²", theme.FAINT, theme.mono(7.5))
        if self.trashed:
            paint.text(p, a.left(), a.top() + 2, f"binned {self.trashed}", theme.FAINT, theme.mono(7.5),
                       Qt.AlignRight, a.width())
        self._paint_toast(p, a)

    def _paint_bin(self, p):
        w = self.world
        x, y, bw, wall = w.bin_x, w.bin_y, w.bin_w, w.wall
        left, right, top = w.mouth
        near = self.drag is not None and abs(self.drag.x - (left + right) / 2) < 70 and self.drag.y < top + 40
        color = theme.GOLD if near else theme.CYAN
        path = QPainterPath(QPointF(x, y))
        path.lineTo(x + 5, w.h - 1)
        path.lineTo(x + bw - 5, w.h - 1)
        path.lineTo(x + bw, y)
        paint.glow_path(p, path, color, 1.6, 1.0 if near else 0.55)
        p.setPen(paint.pen(color, 1, 70))
        for k in (0.3, 0.5, 0.7):  # slats
            p.drawLine(QPointF(x + bw * k, y + 16), QPointF(x + bw * k, w.h - 10))
        if near:
            p.setPen(paint.pen(theme.GOLD, 1, 200))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF((left + right) / 2, top), 20, 6)
        paint.text(p, x, y - 14, "BIN", color if near else theme.FAINT, theme.ui(6.5, True, 1.6), Qt.AlignHCenter, bw)

    def _paint_ball(self, p, b):
        color = theme.EXT_COLORS.get(Path(b.payload).suffix.lstrip(".").lower(), theme.DIM) if b.payload else theme.DIM
        k = 1.0 - b.sink if b.state == "sinking" else 1.0
        if k <= 0:
            return
        p.save()
        p.translate(b.x, b.y + (b.sink * 12 if b.state == "sinking" else 0))
        p.scale(k, k)
        p.setOpacity(k)
        ring = QRectF(-b.r, -b.r, b.r * 2, b.r * 2)
        if b is self.drag or b is self.hover:
            p.setPen(paint.pen(color, 5, 40))
            p.drawEllipse(ring.adjusted(-2, -2, 2, 2))
        p.setPen(paint.pen(color, 1.6))
        p.setBrush(qcolor(theme.SURFACE2, 245))
        p.drawEllipse(ring)
        paint.text(p, -b.r, -7, b.label, color, theme.mono(7.5, True), Qt.AlignHCenter, b.r * 2)
        p.restore()
        if b is self.hover or b is self.drag:
            name = Path(b.payload).name
            f = theme.mono(8)
            p.setFont(f)
            tw = min(p.fontMetrics().horizontalAdvance(name) + 14, self.world.w - 8)
            lx = min(max(b.x - tw / 2, 2), self.world.w - tw - 2)
            ly = b.y - b.r - 24 if b.y > 40 else b.y + b.r + 6
            p.setPen(paint.pen(theme.FAINT, 1))
            p.setBrush(qcolor(theme.BG, 235))
            p.drawRoundedRect(QRectF(lx, ly, tw, 18), 5, 5)
            paint.text(p, lx, ly, paint.elide(p, name, tw - 10, f), theme.TEXT, f, Qt.AlignHCenter, tw)

    def _paint_aim(self, p):
        if not self.drag:
            return
        w, b = self.world, self.drag
        vx, vy = w.throw_velocity()
        speed = math.hypot(vx, vy)
        if speed < 60:
            return
        pts, dunk = w.predict(b.x, b.y, vx, vy, b.r)
        color = theme.GREEN if dunk else theme.CYAN
        for i, (px, py) in enumerate(pts[1:], 1):
            if i % 2:
                p.setPen(Qt.NoPen)
                p.setBrush(qcolor(color, int(210 * (1 - i / (len(pts) + 2)))))
                p.drawEllipse(QPointF(px, py), 2.2, 2.2)
        ang = math.degrees(math.atan2(-vy, vx))
        paint.text(p, 2, w.h - 16, f"v {speed:5.0f} px/s   θ {ang:4.0f}°" + ("   → DUNK" if dunk else ""),
                   theme.GREEN if dunk else theme.DIM, theme.mono(8, dunk))

    def _paint_toast(self, p, a):
        if not self.toast:
            return
        text, undoable = self.toast
        f = theme.ui(9)
        p.setFont(f)
        tw = p.fontMetrics().horizontalAdvance(text) + 24 + (54 if undoable else 0)
        rect = QRectF(a.left() + 4, a.bottom() - 34, min(tw, a.width() - 8), 26)
        p.setPen(paint.pen(theme.GOLD, 1, 150))
        p.setBrush(qcolor(theme.BG, 245))
        p.drawRoundedRect(rect, 13, 13)
        paint.text(p, rect.left() + 12, rect.top() + 1, paint.elide(p, text, rect.width() - (70 if undoable else 24), f),
                   theme.TEXT, f, Qt.AlignLeft, rect.width() - 24)
        if undoable:
            self._undo_rect = QRectF(rect.right() - 58, rect.top(), 58, rect.height())
            paint.text(p, self._undo_rect.left(), self._undo_rect.top(), "UNDO", theme.GOLD, theme.ui(8, True, 1.4),
                       Qt.AlignHCenter, 52)
