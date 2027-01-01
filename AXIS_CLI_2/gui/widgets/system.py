from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from gui import theme
from gui.anim import AnimatedFloat, OUT
from gui.stats import Ring, human_rate
from gui.theme import qcolor
from gui.widgets.common import label


def level_color(v):
    return theme.GREEN if v < 60 else theme.AMBER if v < 85 else theme.RED


class Meter(QWidget):
    """One number, one thin bar. Values glide instead of jumping."""

    def __init__(self, name, parent=None):
        super().__init__(parent)
        self.name = name
        self.value = AnimatedFloat(0.0, 700, OUT, self)
        self.value.changed.connect(lambda _: self.update())
        self.setFixedHeight(112)

    def set_value(self, v):
        self.value.to(v)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        v = self.value.value
        p.setFont(theme.ui(13, "medium"))
        p.setPen(qcolor(theme.DIM))
        p.drawText(QPointF(0, 16), self.name)
        p.setFont(theme.ui(40, "semibold"))
        p.setPen(qcolor(theme.TEXT))
        p.drawText(QPointF(-2, 66), f"{v:.0f}")
        w = p.fontMetrics().horizontalAdvance(f"{v:.0f}")
        p.setFont(theme.ui(16, "regular"))
        p.setPen(qcolor(theme.FAINT))
        p.drawText(QPointF(w + 4, 66), "%")
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor("#20222a"))
        p.drawRoundedRect(QRectF(0, 86, self.width(), 4), 2, 2)
        p.setBrush(qcolor(level_color(v)))
        p.drawRoundedRect(QRectF(0, 86, max(4.0, self.width() * min(v, 100) / 100), 4), 2, 2)


class History(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.cpu, self.mem = Ring(90), Ring(90)
        self.setMinimumHeight(180)

    def push(self, cpu, mem):
        self.cpu.push(cpu)
        self.mem.push(mem)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        frame = QPainterPath()
        frame.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        p.fillPath(frame, qcolor(theme.SURFACE))
        r = QRectF(20, 36, self.width() - 40, self.height() - 60)
        p.setFont(theme.mono(10.5))
        for frac, text in ((0, "100"), (0.5, "50"), (1, "0")):
            y = r.top() + r.height() * frac
            p.setPen(QPen(qcolor("#1e2027"), 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(qcolor(theme.FAINT))
            p.drawText(QPointF(r.right() - 24, y - 4), text)
        for ring, color in ((self.mem, theme.AMBER), (self.cpu, theme.BLUE)):
            vals = ring.list()
            if len(vals) < 2:
                continue
            n = len(vals)
            pts = [QPointF(r.left() + r.width() * i / (n - 1), r.bottom() - r.height() * min(max(v, 0), 100) / 100)
                   for i, v in enumerate(vals)]
            path = QPainterPath(pts[0])
            for a, b in zip(pts, pts[1:]):                       # smooth: midpoint quadratic curve
                path.quadTo(a, QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2))
            path.lineTo(pts[-1])
            if color == theme.BLUE:
                area = QPainterPath(path)
                area.lineTo(r.right(), r.bottom())
                area.lineTo(r.left(), r.bottom())
                area.closeSubpath()
                g = QLinearGradient(0, r.top(), 0, r.bottom())
                g.setColorAt(0, qcolor(color, 46))
                g.setColorAt(1, qcolor(color, 0))
                p.fillPath(area, g)
            pen = QPen(qcolor(color), 2.0)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.setFont(theme.ui(13, "medium"))
        for i, (name, color) in enumerate((("Processor", theme.BLUE), ("Memory", theme.AMBER))):
            x = 20 + i * 108
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(color))
            p.drawEllipse(QPointF(x + 4, 20), 4, 4)
            p.setPen(qcolor(theme.DIM))
            p.drawText(QPointF(x + 16, 25), name)


class SystemView(QWidget):
    MAX_W = 900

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
        lay.addWidget(label("System", 30, "semibold"))
        lay.addSpacing(4)
        lay.addWidget(label("This computer, live.", 14, "regular", theme.DIM))
        lay.addSpacing(26)
        row = QHBoxLayout()
        row.setSpacing(36)
        self.cpu, self.mem, self.disk = Meter("Processor"), Meter("Memory"), Meter("Disk")
        for m in (self.cpu, self.mem, self.disk):
            row.addWidget(m)
        lay.addLayout(row)
        lay.addSpacing(18)
        self.history = History()
        lay.addWidget(self.history, 1)
        lay.addSpacing(16)
        self.net = label("", 14, "regular", theme.DIM)
        lay.addWidget(self.net)
        lay.addSpacing(12)

    def set_sample(self, s):
        self.cpu.set_value(s.cpu)
        self.mem.set_value(s.mem)
        self.disk.set_value(s.disk)
        self.history.push(s.cpu, s.mem)
        bits = [f"↑ {human_rate(s.net_up)}", f"↓ {human_rate(s.net_down)}"]
        if s.battery is not None:
            bits.append(f"Battery {s.battery:.0f}%" + (" · charging" if s.plugged else ""))
        self.net.setText("      ".join(bits))
