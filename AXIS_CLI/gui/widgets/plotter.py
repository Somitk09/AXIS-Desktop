"""Function Lab: a native plotter. Pan (drag), zoom (wheel, about the cursor), double-click to reset.
Hover shows f(x), the numerical derivative f'(x) and the tangent line; roots and local extrema of the
first function are marked."""
import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPainterPath
from PySide6.QtWidgets import QLineEdit

from gui import paint, plotmath, theme
from gui.theme import qcolor
from gui.widgets.panel import HEADER, Panel
from mathtools.calc import CalcError

INPUT_H = 28


class PlotPanel(Panel):
    title = "Function Lab"
    index = 2
    status = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.view = plotmath.View(-10, 10, -4, 4, 300, 200)
        self.exprs, self.series, self.markers = [], [], ([], [])
        self.hover = None
        self._drag = None
        self.error = ""
        self.setMouseTracking(True)
        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText("f(x) =   sin(x), x^2/10 - 2     from -5 to 5")
        self.edit.setStyleSheet(
            f"QLineEdit {{ background: {theme.SURFACE2}; border: 1px solid {theme.BORDER}; border-radius: 7px;"
            f" color: {theme.TEXT}; padding: 0 10px; font-family: '{theme.mono_family()}'; font-size: 11px;"
            f" selection-background-color: {theme.CYAN}; }}"
            f"QLineEdit:focus {{ border: 1px solid {theme.CYAN}; }}")
        self.edit.returnPressed.connect(lambda: self.plot_text(self.edit.text()))
        self._marker_timer = QTimer(self)
        self._marker_timer.setSingleShot(True)
        self._marker_timer.setInterval(120)
        self._marker_timer.timeout.connect(self._compute_markers)
        self.set_functions(["sin(x)", "x^2/10 - 2"], fit_y=True)

    # ------------------------------------------------------------------ geometry
    def canvas(self):
        r = self.content_rect()
        return QRectF(r.left(), r.top(), r.width(), r.height() - INPUT_H - 8)

    def resizeEvent(self, e):
        c = self.canvas()
        self.view.w, self.view.h = max(c.width(), 1), max(c.height(), 1)
        self.edit.setGeometry(14, int(c.bottom() + 8), self.width() - 28, INPUT_H)
        self._resample()

    # --------------------------------------------------------------------- data
    def plot_text(self, text):
        try:
            exprs, rng = plotmath.parse_graph(text)
            self.set_functions(exprs, rng, fit_y=True)
            self.error = ""
        except CalcError as exc:
            self.error = str(exc)
            self.update()

    def set_functions(self, exprs, rng=None, fit_y=False):
        self.exprs = list(exprs)
        if rng:
            self.view.xmin, self.view.xmax = rng
        self.error = ""
        self._resample(fit_y=fit_y)
        self.edit.setText(", ".join(self.exprs))

    def _resample(self, fit_y=False):
        n = int(min(1200, max(200, self.view.w * 1.5)))
        series = []
        try:
            for i, ex in enumerate(self.exprs):
                xs, ys = plotmath.sample(ex, self.view.xmin, self.view.xmax, n)
                series.append((ex, theme.SERIES[i % len(theme.SERIES)], xs, ys))
        except CalcError as exc:
            self.error = str(exc)
            series = []
        self.series = series
        if fit_y and series:
            self.view.ymin, self.view.ymax = plotmath.auto_y_range([s[3] for s in series])
        self._marker_timer.start()
        self.update()

    def _compute_markers(self):
        if not self.exprs:
            self.markers = ([], [])
            return
        try:
            r = plotmath.roots(self.exprs[0], self.view.xmin, self.view.xmax)
            e = plotmath.extrema(self.exprs[0], self.view.xmin, self.view.xmax)
        except CalcError:
            r, e = [], []
        lo, hi = self.view.ymin, self.view.ymax
        self.markers = (r, [m for m in e if lo <= m[1] <= hi])
        self.update()

    # ---------------------------------------------------------------------- mouse
    def _in_canvas(self, pos):
        return self.canvas().contains(pos)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self._in_canvas(e.position()):
            self._drag = e.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        c = self.canvas()
        pos = e.position()
        if self._drag is not None:
            d = pos - self._drag
            self._drag = pos
            self.view.pan(d.x(), d.y())
            self._resample()
        self.hover = QPointF(pos.x() - c.left(), pos.y() - c.top()) if c.contains(pos) else None
        self.update()

    def mouseReleaseEvent(self, e):
        self._drag = None
        self.setCursor(Qt.ArrowCursor)

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def wheelEvent(self, e):
        c = self.canvas()
        if not c.contains(e.position()):
            return
        factor = 0.88 if e.angleDelta().y() > 0 else 1 / 0.88
        self.view.zoom(e.position().x() - c.left(), e.position().y() - c.top(), factor)
        self._resample()

    def mouseDoubleClickEvent(self, e):
        if self._in_canvas(e.position()):
            self.view.xmin, self.view.xmax = -10.0, 10.0
            self._resample(fit_y=True)

    # --------------------------------------------------------------------- paint
    def paint_content(self, p, r):
        c = self.canvas()
        v = self.view
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(c, 8, 8)
        p.setClipPath(clip)
        p.fillRect(c, qcolor(theme.BG, 150))
        p.translate(c.topLeft())

        xt, xstep = plotmath.nice_ticks(v.xmin, v.xmax, max(4, int(v.w / 64)))
        yt, ystep = plotmath.nice_ticks(v.ymin, v.ymax, max(3, int(v.h / 44)))
        lab = theme.mono(7)
        for x in xt:
            sx, _ = v.to_screen(x, 0)
            p.setPen(paint.pen(theme.GRID if x else theme.FAINT, 1))
            p.drawLine(QPointF(sx, 0), QPointF(sx, v.h))
            paint.text(p, sx + 3, v.h - 13, plotmath.format_tick(x, xstep), theme.FAINT, lab)
        for y in yt:
            _, sy = v.to_screen(0, y)
            p.setPen(paint.pen(theme.GRID if y else theme.FAINT, 1))
            p.drawLine(QPointF(0, sy), QPointF(v.w, sy))
            paint.text(p, 4, sy - 11, plotmath.format_tick(y, ystep), theme.FAINT, lab)

        for expr, color, xs, ys in self.series:
            with np.errstate(all="ignore"):
                sx = (xs - v.xmin) / (v.xmax - v.xmin) * v.w
                sy = v.h - (ys - v.ymin) / (v.ymax - v.ymin) * v.h
            sy = np.clip(sy, -4000, 4000)
            path, pen_up = QPainterPath(), True
            for a, b in zip(sx, sy):
                if np.isnan(b):
                    pen_up = True
                elif pen_up:
                    path.moveTo(a, b)
                    pen_up = False
                else:
                    path.lineTo(a, b)
            paint.glow_path(p, path, color, 1.6)

        roots, ext = self.markers
        mono7 = theme.mono(7)
        for x in roots[:10]:
            sx, sy = v.to_screen(x, 0)
            p.setPen(paint.pen(theme.CYAN, 1.3))
            p.setBrush(qcolor(theme.BG))
            p.drawEllipse(QPointF(sx, sy), 3.5, 3.5)
        for x, y, kind in ext[:8]:
            sx, sy = v.to_screen(x, y)
            p.setPen(paint.pen(theme.GOLD, 1.3))
            p.setBrush(qcolor(theme.GOLD, 70))
            d = 4.0
            p.drawPolygon([QPointF(sx, sy - d), QPointF(sx + d, sy), QPointF(sx, sy + d), QPointF(sx - d, sy)])
            paint.text(p, sx + 6, sy - 16 if kind == "max" else sy + 3, f"{y:.2f}", theme.GOLD, mono7)

        readout = ""
        if self.hover is not None and self.series:
            hx, _ = v.to_data(self.hover.x(), self.hover.y())
            p.setPen(paint.pen(theme.FAINT, 1, 255, Qt.FlatCap))
            p.drawLine(QPointF(self.hover.x(), 0), QPointF(self.hover.x(), v.h))
            for i, (expr, color, _, _) in enumerate(self.series):
                y = plotmath.evaluate(expr, hx)
                if y is None:
                    continue
                sx, sy = v.to_screen(hx, y)
                if not -50 < sy < v.h + 50:
                    continue
                p.setPen(paint.pen(color, 1.4))
                p.setBrush(qcolor(theme.BG))
                p.drawEllipse(QPointF(sx, sy), 4, 4)
                if i == 0:
                    m = plotmath.derivative(expr, hx)
                    readout = f"x = {hx:8.3f}    f = {y:9.4f}"
                    if m is not None:
                        readout += f"    f' = {m:8.4f}"
                        span = (v.xmax - v.xmin) * 0.07           # tangent: y0 + m (x - x0)
                        a, b = v.to_screen(hx - span, y - m * span), v.to_screen(hx + span, y + m * span)
                        p.setPen(paint.pen(theme.GOLD, 1.2, 230, Qt.FlatCap))
                        p.drawLine(QPointF(*a), QPointF(*b))
        p.restore()

        if self.error:
            paint.text(p, c.left() + 8, c.top() + 6, self.error, theme.RED, theme.mono(8.5))
        else:
            lx = c.left() + 8
            for expr, color, _, _ in self.series:
                s = paint.elide(p, "f = " + expr, 150)
                paint.text(p, lx, c.top() + 5, "● ", color, theme.mono(8))
                paint.text(p, lx + 12, c.top() + 5, expr, theme.DIM, theme.mono(8))
                lx += 24 + p.fontMetrics().horizontalAdvance(expr) + 6
        paint.text(p, c.left() + 8, c.top() + 21, readout or "scroll to zoom · drag to pan · double-click resets",
                   theme.CYAN if readout else theme.FAINT, theme.mono(7.5))
