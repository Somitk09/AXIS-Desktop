import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainterPath

from gui import paint, theme
from gui.theme import qcolor
from gui.widgets.chips import ChipBar
from gui.widgets.panel import Panel
from nlu.engine import ASK, AUTO

DECISION_COLORS = {"auto": theme.GREEN, "ask": theme.GOLD, "options": theme.VIOLET, "clarify": theme.GOLD,
                   "unknown": theme.RED}
DECISION_LABELS = {"auto": "RAN AUTOMATICALLY", "ask": "ASKED FIRST", "options": "OFFERED OPTIONS",
                   "clarify": "NEEDED A DETAIL", "unknown": "NOT SURE"}


class NluPanel(Panel):
    title = "Understanding"
    index = 5
    reply = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.last = None
        self.learned = 0
        self.prompt = None
        self.chips = ChipBar(self)
        self.chips.chosen.connect(self.reply)

    def set_state(self, last, learned, prompt):
        self.last, self.learned, self.prompt = last, learned, prompt
        self.chips.set_options(prompt["options"] if prompt else [])
        self.update()

    def resizeEvent(self, e):
        self.chips.setGeometry(14, self.height() - 44, self.width() - 28, 28)

    def paint_content(self, p, r):
        cx, cy = r.center().x(), r.top() + 66
        rad = 44
        v = self.last["confidence"] if self.last else 0.0
        color = DECISION_COLORS.get(self.last["decision"], theme.DIM) if self.last else theme.FAINT
        # semicircular confidence gauge with the ASK / AUTO thresholds marked
        rect = QRectF(cx - rad, cy - rad, rad * 2, rad * 2)
        p.setBrush(Qt.NoBrush)
        p.setPen(paint.pen(theme.GRID, 6))
        p.drawArc(rect, 200 * 16, -220 * 16)
        if v > 0.004:
            path = QPainterPath()
            path.arcMoveTo(rect, 200)
            path.arcTo(rect, 200, -220 * min(v, 1.0))
            paint.glow_path(p, path, color, 5.0, 0.9)
        for frac, label in ((ASK, "ASK"), (AUTO, "AUTO")):
            a = math.radians(200 - 220 * frac)
            p.setPen(paint.pen(theme.TEXT, 1.4, 200, Qt.FlatCap))
            p.drawLine(QPointF(cx + math.cos(a) * (rad - 8), cy - math.sin(a) * (rad - 8)),
                       QPointF(cx + math.cos(a) * (rad + 6), cy - math.sin(a) * (rad + 6)))
            paint.text(p, cx + math.cos(a) * (rad + 19) - 14, cy - math.sin(a) * (rad + 19) - 6, label,
                       theme.FAINT, theme.ui(6.5, True, 1), Qt.AlignHCenter, 28)
        paint.text(p, cx - 40, cy - 17, f"{v * 100:.0f}%" if self.last else "–", theme.TEXT, theme.mono(19, True),
                   Qt.AlignHCenter, 80)
        paint.text(p, r.left(), cy + 27, DECISION_LABELS.get(self.last["decision"], "WAITING") if self.last else "WAITING",
                   color, theme.ui(7.5, True, 1.6), Qt.AlignHCenter, r.width())

        y = cy + 52
        if self.last:
            paint.text(p, r.left(), y, "“" + paint.elide(p, self.last["phrase"], r.width() - 12) + "”", theme.DIM,
                       theme.ui(9.5), Qt.AlignHCenter, r.width())
            cmd = self.last.get("command") or "(needs a detail)"
            paint.text(p, r.left(), y + 20, "→ " + paint.elide(p, cmd, r.width() - 24), theme.CYAN, theme.mono(9),
                       Qt.AlignHCenter, r.width())
        else:
            paint.text(p, r.left(), y, "Say it your way. When I'm unsure I'll ask,", theme.DIM, theme.ui(9),
                       Qt.AlignHCenter, r.width())
            paint.text(p, r.left(), y + 16, "and learn from your answer.", theme.DIM, theme.ui(9),
                       Qt.AlignHCenter, r.width())
        if not self.prompt:
            paint.text(p, r.left(), r.bottom() - 18, f"{self.learned} phrasings learned", theme.FAINT, theme.mono(8),
                       Qt.AlignHCenter, r.width())
