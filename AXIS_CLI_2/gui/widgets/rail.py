"""The left rail: five icons, a sliding indicator, labels that appear when you point at it."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from gui import icons, theme
from gui.anim import AnimatedFloat, lerp_color
from gui.theme import qcolor

ITEMS = (("home", "Home"), ("tasks", "Tasks"), ("projects", "Projects"), ("lab", "Lab"), ("system", "System"))
COLLAPSED, EXPANDED, ROW = 68, 196, 46


class Rail(QWidget):
    selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_Hover)
        self.setMouseTracking(True)
        self.current = "home"
        self.width_anim = AnimatedFloat(0.0, 240, parent=self)        # 0 = icons only, 1 = with labels
        self.indicator = AnimatedFloat(0.0, 300, parent=self)         # row position of the selection
        self.glow = [AnimatedFloat(0.0, 160, parent=self) for _ in ITEMS]
        self.badge = 0
        for a in (self.width_anim, self.indicator, *self.glow):
            a.changed.connect(lambda _: self.update())
        self.width_anim.changed.connect(self._resize)
        self._hover_index = -1
        self.setFixedWidth(COLLAPSED)

    def _resize(self, v):
        self.setFixedWidth(int(COLLAPSED + (EXPANDED - COLLAPSED) * v))

    def set_current(self, name, animate=True):
        self.current = name
        idx = [n for n, _ in ITEMS].index(name)
        self.indicator.to(idx) if animate else self.indicator.set(idx)

    def set_badge(self, n):
        self.badge = n
        self.update()

    def top_pad(self):
        return 12

    def _row_at(self, y):
        i = int((y - self.top_pad()) // ROW)
        return i if 0 <= i < len(ITEMS) else -1

    def enterEvent(self, e):
        self.width_anim.to(1.0)

    def leaveEvent(self, e):
        self.width_anim.to(0.0)
        self._set_hover(-1)

    def _set_hover(self, i):
        if i != self._hover_index:
            if self._hover_index >= 0:
                self.glow[self._hover_index].to(0.0)
            if i >= 0:
                self.glow[i].to(1.0)
            self._hover_index = i
            self.setCursor(Qt.PointingHandCursor if i >= 0 else Qt.ArrowCursor)

    def mouseMoveEvent(self, e):
        self._set_hover(self._row_at(e.position().y()))

    def mousePressEvent(self, e):
        i = self._row_at(e.position().y())
        if e.button() == Qt.LeftButton and i >= 0:
            self.selected.emit(ITEMS[i][0])

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        wv = self.width_anim.value
        if wv > 0.01:                       # the expanded rail floats over the content on a soft surface
            path = QPainterPath()
            path.addRoundedRect(QRectF(8, 4, self.width() - 12, len(ITEMS) * ROW + 16), 14, 14)
            p.fillPath(path, qcolor("#17181d", 245 * wv))
            p.setPen(qcolor(theme.LINE, 255 * wv))
            p.drawPath(path)
        y0 = self.top_pad()
        iy = y0 + self.indicator.value * ROW                       # selection: a short bar that slides
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor(theme.TEXT))
        p.drawRoundedRect(QRectF(10, iy + 13, 3, ROW - 26), 1.5, 1.5)
        for i, (name, text) in enumerate(ITEMS):
            top = y0 + i * ROW
            sel = 1.0 - min(1.0, abs(self.indicator.value - i))
            g = self.glow[i].value
            if g > 0.01:
                p.setBrush(qcolor(theme.SURFACE_HI, 255 * g * (0.6 + 0.4 * wv)))
                p.drawRoundedRect(QRectF(18, top + 4, self.width() - 30, ROW - 8), 10, 10)
            color = lerp_color(lerp_color(theme.FAINT, theme.DIM, g), theme.TEXT, sel)
            icons.draw_icon(p, name, QRectF(30, top + (ROW - 20) / 2, 20, 20), color, 1.5)
            if wv > 0.05:
                p.setFont(theme.ui(14, "medium" if sel > 0.5 else "regular"))
                p.setPen(qcolor(color, 255 * wv))
                p.drawText(QRectF(64, top, self.width() - 70, ROW), Qt.AlignVCenter, text)
            if name == "tasks" and self.badge:
                p.setPen(Qt.NoPen)
                p.setBrush(qcolor(theme.TEXT))
                p.drawEllipse(QRectF(46, top + 10, 7, 7))
