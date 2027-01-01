"""Lab: a quiet function plotter. Curves draw themselves in; hover reads f(x) and f'(x) with the tangent."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from gui import plotmath, theme
from gui.anim import AnimatedFloat, OUT
from gui.theme import qcolor
from gui.widgets.common import label
from gui.widgets.tasks import AddField
from mathtools.calc import CalcError

SERIES = [theme.BLUE, theme.AMBER, theme.GREEN, theme.AX_X, "#c3a6ff", theme.DIM]


class PlotCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.view = plotmath.View(-10, 10, -4, 4, 400, 300)
        self.exprs, self.series, self.markers, self.error = [], [], ([], []), ""
        self.hover, self._drag = None, None
        self.draw = AnimatedFloat(1.0, 700, OUT, self)
        self.draw.changed.connect(lambda _: self.update())
        self.setMouseTracking(True)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._markers)
        self.setMinimumHeight(260)

    def resizeEvent(self, e):
        self.view.w, self.view.h = max(self.width() - 2, 1), max(self.height() - 2, 1)
        self._resample()

    def set_functions(self, exprs, rng=None, fit_y=False):
        self.exprs = list(exprs)
        if rng:
            self.view.xmin, self.view.xmax = rng
        self._resample(fit_y)
        self.draw.set(0.0)
        self.draw.to(1.0, 800)

    def _resample(self, fit_y=False):
        n = int(min(1400, max(240, self.view.w * 1.4)))
        self.error, series = "", []
        try:
            for i, ex in enumerate(self.exprs):
                xs, ys = plotmath.sample(ex, self.view.xmin, self.view.xmax, n)
                series.append((ex, SERIES[i % len(SERIES)], xs, ys))
        except CalcError as exc:
            self.error, series = str(exc), []
        self.series = series
        if fit_y and series:
            self.view.ymin, self.view.ymax = plotmath.auto_y_range([s[3] for s in series])
        self._timer.start()
        self.update()

    def _markers(self):
        if not self.exprs:
            self.markers = ([], [])
            return
        try:
            r = plotmath.roots(self.exprs[0], self.view.xmin, self.view.xmax)
            ex = plotmath.extrema(self.exprs[0], self.view.xmin, self.view.xmax)
        except CalcError:
            r, ex = [], []
        self.markers = (r, [m for m in ex if self.view.ymin <= m[1] <= self.view.ymax])
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            d = e.position() - self._drag
            self._drag = e.position()
            self.view.pan(d.x(), d.y())
            self._resample()
        self.hover = e.position()
        self.update()

    def mouseReleaseEvent(self, e):
        self._drag = None
        self.setCursor(Qt.ArrowCursor)

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def wheelEvent(self, e):
        self.view.zoom(e.position().x(), e.position().y(), 0.88 if e.angleDelta().y() > 0 else 1 / 0.88)
        self._resample()

    def mouseDoubleClickEvent(self, e):
        self.view.xmin, self.view.xmax = -10.0, 10.0
        self._resample(fit_y=True)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        v = self.view
        frame = QPainterPath()
        frame.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        p.fillPath(frame, qcolor(theme.SURFACE))
        p.save()
        p.setClipPath(frame)
        xt, xs = plotmath.nice_ticks(v.xmin, v.xmax, max(4, int(v.w / 80)))
        yt, ys = plotmath.nice_ticks(v.ymin, v.ymax, max(3, int(v.h / 56)))
        p.setFont(theme.mono(10.5))
        for x in xt:
            sx, _ = v.to_screen(x, 0)
            p.setPen(QPen(qcolor("#4a4d5a" if x == 0 else "#1e2027"), 1))
            p.drawLine(QPointF(sx, 0), QPointF(sx, v.h))
            p.setPen(qcolor(theme.FAINT))
            p.drawText(QPointF(sx + 5, v.h - 8), plotmath.format_tick(x, xs))
        for y in yt:
            _, sy = v.to_screen(0, y)
            p.setPen(QPen(qcolor("#4a4d5a" if y == 0 else "#1e2027"), 1))
            p.drawLine(QPointF(0, sy), QPointF(v.w, sy))
            p.setPen(qcolor(theme.FAINT))
            p.drawText(QPointF(8, sy - 5), plotmath.format_tick(y, ys))

        p.setClipRect(QRectF(0, 0, v.w * self.draw.value, v.h), Qt.IntersectClip)    # curves are revealed left to right
        for expr, color, xs_, ys_ in self.series:
            with np.errstate(all="ignore"):
                sx = (xs_ - v.xmin) / (v.xmax - v.xmin) * v.w
                sy = np.clip(v.h - (ys_ - v.ymin) / (v.ymax - v.ymin) * v.h, -4000, 4000)
            path, up = QPainterPath(), True
            for a, b in zip(sx, sy):
                if np.isnan(b):
                    up = True
                elif up:
                    path.moveTo(a, b)
                    up = False
                else:
                    path.lineTo(a, b)
            pen = QPen(qcolor(color), 2.0)
            pen.setJoinStyle(Qt.RoundJoin)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.setClipPath(frame)

        roots, ext = self.markers
        for x in roots[:10]:
            sx, sy = v.to_screen(x, 0)
            p.setPen(QPen(qcolor(theme.DIM), 1.3))
            p.setBrush(qcolor(theme.SURFACE))
            p.drawEllipse(QPointF(sx, sy), 3.8, 3.8)
        for x, y, kind in ext[:8]:
            sx, sy = v.to_screen(x, y)
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(theme.AMBER))
            p.drawEllipse(QPointF(sx, sy), 3.2, 3.2)
            p.setFont(theme.mono(10.5))
            p.setPen(qcolor(theme.AMBER, 200))
            p.drawText(QPointF(sx + 8, sy - 7 if kind == "max" else sy + 16), f"{y:.2f}")

        readout = None
        if self.hover is not None and self.series and self.draw.value > 0.99:
            hx, _ = v.to_data(self.hover.x(), self.hover.y())
            p.setPen(QPen(qcolor("#3a3d49"), 1))
            p.drawLine(QPointF(self.hover.x(), 0), QPointF(self.hover.x(), v.h))
            for i, (expr, color, _, _) in enumerate(self.series):
                y = plotmath.evaluate(expr, hx)
                if y is None:
                    continue
                sx, sy = v.to_screen(hx, y)
                if not -40 < sy < v.h + 40:
                    continue
                p.setPen(QPen(qcolor(color), 2))
                p.setBrush(qcolor(theme.SURFACE))
                p.drawEllipse(QPointF(sx, sy), 4.6, 4.6)
                if i == 0:
                    m = plotmath.derivative(expr, hx)
                    readout = f"x {hx:.3f}    f {y:.4f}" + (f"    f′ {m:.4f}" if m is not None else "")
                    if m is not None:
                        span = (v.xmax - v.xmin) * 0.06            # tangent line y0 + m (x - x0)
                        a, b = v.to_screen(hx - span, y - m * span), v.to_screen(hx + span, y + m * span)
                        p.setPen(QPen(qcolor(theme.TEXT, 150), 1.3))
                        p.drawLine(QPointF(*a), QPointF(*b))
        p.restore()

        lx = 18.0
        p.setFont(theme.ui(13, "medium"))
        for expr, color, _, _ in self.series:
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(color))
            p.drawEllipse(QPointF(lx + 4, 24), 4, 4)
            p.setPen(qcolor(theme.DIM))
            p.drawText(QPointF(lx + 16, 29), expr)
            lx += 30 + p.fontMetrics().horizontalAdvance(expr)
        if self.error:
            p.setPen(qcolor(theme.RED))
            p.setFont(theme.ui(13))
            p.drawText(QPointF(18, 29), self.error)
        if readout:
            p.setFont(theme.mono(12))
            tw = p.fontMetrics().horizontalAdvance(readout) + 24
            r = QRectF(self.width() - tw - 14, 10, tw, 30)
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor("#202127"))
            p.drawRoundedRect(r, 15, 15)
            p.setPen(qcolor(theme.TEXT))
            p.drawText(r, Qt.AlignCenter, readout)


class LabView(QWidget):
    MAX_W = 1000

    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        col = QWidget()
        col.setMaximumWidth(self.MAX_W)
        outer.addStretch(1)
        outer.addWidget(col, 100)
        outer.addStretch(1)
        lay = QVBoxLayout(col)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(label("Lab", 30, "semibold"))
        lay.addSpacing(4)
        lay.addWidget(label("Plot functions. Scroll to zoom, drag to pan, hover to read a value.", 14, "regular", theme.DIM))
        lay.addSpacing(20)
        self.field = AddField("f(x) =   sin(x), x^2/10 - 2     from -5 to 5", icon="lab")
        self.field.submitted.connect(self.plot_text)
        lay.addWidget(self.field)
        lay.addSpacing(14)
        self.canvas = PlotCanvas()
        lay.addWidget(self.canvas, 1)
        lay.addSpacing(12)
        self.plot_text("sin(x), x^2/10 - 2", first=True)

    def plot_text(self, text, first=False):
        try:
            exprs, rng = plotmath.parse_graph(text)
        except CalcError as exc:
            self.canvas.error = str(exc)
            self.canvas.update()
            return
        self.canvas.set_functions(exprs, rng, fit_y=True)
        if not first:
            self.field.edit.clear()
