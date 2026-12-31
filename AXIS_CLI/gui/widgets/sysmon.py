from PySide6.QtCore import QPointF, QRectF, Qt

from gui import paint, theme
from gui.stats import Ring, human_rate
from gui.widgets.panel import Panel


class SystemPanel(Panel):
    title = "System"
    index = 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cpu_hist, self.mem_hist = Ring(90), Ring(90)
        self.sample = None

    def set_sample(self, s):
        self.sample = s
        self.cpu_hist.push(s.cpu)
        self.mem_hist.push(s.mem)
        self.update()

    def paint_content(self, p, r):
        s = self.sample
        gauges = (("CPU", s.cpu if s else 0), ("MEM", s.mem if s else 0), ("DISK", s.disk if s else 0))
        cell = r.width() / 3
        rad = min(cell / 2 - 10, 34)
        for i, (name, v) in enumerate(gauges):
            c = QPointF(r.left() + cell * (i + 0.5), r.top() + rad + 6)
            paint.ring_gauge(p, c, rad, v / 100.0, paint.pct_color(v), width=4.5)
            paint.text(p, c.x() - rad, c.y() - 9, f"{v:.0f}", theme.TEXT, theme.mono(13, True), Qt.AlignHCenter, rad * 2)
            paint.text(p, c.x() - rad, c.y() + rad - 13, name, theme.DIM, theme.ui(7, True, 1.2), Qt.AlignHCenter, rad * 2)
        y = r.top() + rad * 2 + 22
        spark = QRectF(r.left(), y + 16, r.width(), max(30, r.bottom() - y - 60))
        p.setPen(paint.pen(theme.GRID, 1))
        for k in range(1, 4):
            p.drawLine(QPointF(spark.left(), spark.top() + spark.height() * k / 4),
                       QPointF(spark.right(), spark.top() + spark.height() * k / 4))
        paint.sparkline(p, spark, self.cpu_hist.list(), theme.CYAN)
        paint.sparkline(p, spark, self.mem_hist.list(), theme.GOLD, fill=False)
        paint.text(p, spark.left() + 2, spark.top() - 14, "● CPU", theme.CYAN, theme.ui(6.5, True, 1.2))
        paint.text(p, spark.left() + 44, spark.top() - 14, "● MEM", theme.GOLD, theme.ui(6.5, True, 1.2))
        fy = r.bottom() - 36
        f = theme.mono(8.5)
        up, down = (human_rate(s.net_up), human_rate(s.net_down)) if s else ("-", "-")
        paint.text(p, r.left(), fy, "↑ " + up, theme.DIM, f)
        paint.text(p, r.left(), fy + 16, "↓ " + down, theme.DIM, f)
        if s and s.battery is not None:
            paint.text(p, r.left(), fy, ("⚡ " if s.plugged else "▮ ") + f"{s.battery:.0f}%", theme.DIM, f,
                       Qt.AlignRight, r.width())
