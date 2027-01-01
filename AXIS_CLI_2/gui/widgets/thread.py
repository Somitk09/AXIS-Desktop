"""The conversation: plain text blocks, no bubbles. New answers rise in; AXIS's questions arrive with answer chips."""
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from gui import anim, formatting, theme
from gui.anim import AnimatedFloat
from gui.theme import qcolor


class Chip(QWidget):
    clicked = Signal()

    def __init__(self, text, primary=False, delay=0, parent=None):
        super().__init__(parent)
        self.text, self.primary = text if len(text) <= 34 else text[:32] + "…", primary
        self.setFont(theme.ui(13.5, "medium"))
        self.setFixedSize(self.fontMetrics().horizontalAdvance(self.text) + 32, 34)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.h = AnimatedFloat(0.0, 140, parent=self)
        self.appear = AnimatedFloat(0.0, 300, parent=self)       # fades itself in: no nested graphics effects
        for a in (self.h, self.appear):
            a.changed.connect(lambda _: self.update())
        QTimer.singleShot(delay, lambda: self.appear.to(1.0))

    def enterEvent(self, e):
        self.h.to(1.0)

    def leaveEvent(self, e):
        self.h.to(0.0)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self.appear.value)
        p.translate(0, (1 - self.appear.value) * 6)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.primary:
            p.setBrush(qcolor(theme.TEXT, 255 - 40 * self.h.value))
            p.setPen(Qt.NoPen)
            text_color = theme.BG
        else:
            p.setBrush(qcolor(theme.TEXT, 18 * self.h.value))
            p.setPen(QPen(qcolor(theme.LINE if self.h.value < 0.5 else "#4a4d5a"), 1))
            text_color = theme.TEXT
        p.drawRoundedRect(r, 17, 17)
        p.setFont(self.font())
        p.setPen(qcolor(text_color))
        p.drawText(self.rect(), Qt.AlignCenter, self.text)


class ChipRow(QWidget):
    chosen = Signal(str)

    def __init__(self, options, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(8)
        self.chips = []
        for i, (reply, label) in enumerate(options):
            c = Chip(label, primary=(reply in ("yes", "1")), delay=160 + 80 * i)     # staggered arrival
            c.clicked.connect(lambda r=reply: self.chosen.emit(r))
            lay.addWidget(c)
            self.chips.append(c)
        lay.addStretch(1)


class Exchange(QWidget):
    reply = Signal(str)

    def __init__(self, command, result, options=(), parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 22)
        lay.setSpacing(7)
        cmd = QLabel(command)
        cmd.setFont(theme.ui(13, "medium"))
        cmd.setStyleSheet(f"color: {theme.FAINT}; background: transparent;")
        cmd.setWordWrap(True)
        cmd.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body = QLabel()
        body.setFont(theme.mono(13))
        body.setTextFormat(Qt.RichText)
        body.setText(formatting.render_result(result))
        body.setWordWrap(True)
        body.setOpenExternalLinks(True)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        body.setStyleSheet("background: transparent;")
        lay.addWidget(cmd)
        lay.addWidget(body)
        self.chips = None
        if options:
            self.chips = ChipRow(options)
            self.chips.chosen.connect(self.reply)
            lay.addWidget(self.chips)

    def retire_chips(self):
        if self.chips:
            anim.collapse(self.chips, 160, self.chips.deleteLater)
            self.chips = None


class ThreadView(QScrollArea):
    reply = Signal(str)
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet(
            "QScrollArea { background: transparent; border: none; } QWidget#threadBody { background: transparent; }"
            "QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }"
            "QScrollBar::handle:vertical { background: #2c2e38; border-radius: 3px; min-height: 30px; }"
            "QScrollBar::handle:vertical:hover { background: #3b3e4b; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }")
        self.body = QWidget()
        self.body.setObjectName("threadBody")
        self.lay = QVBoxLayout(self.body)
        self.lay.setContentsMargins(2, 6, 10, 0)
        self.lay.setSpacing(0)
        self.lay.addStretch(1)
        self.setWidget(self.body)
        self.items = []
        self.limit = None

    def count(self):
        return len(self.items)

    def add(self, command, result, options=()):
        if self.items:
            self.items[-1].retire_chips()
        ex = Exchange(command, result, options)
        ex.reply.connect(self.reply)
        self.lay.insertWidget(self.lay.count() - 1, ex)
        self.items.append(ex)
        anim.reveal(ex, 300, done=self.changed.emit)
        QTimer.singleShot(40, self._to_bottom)
        self._trim()
        self.changed.emit()

    def set_limit(self, n):
        self.limit = n
        self._trim()

    def _trim(self):
        while self.limit and len(self.items) > self.limit:
            old = self.items.pop(0)
            old.hide()
            old.deleteLater()

    def clear(self):
        for ex in self.items:
            ex.hide()
            ex.deleteLater()
        self.items = []
        self.changed.emit()

    def _to_bottom(self):
        bar = self.verticalScrollBar()
        anim.tween(self, bar.value(), bar.maximum(), 260, lambda v: bar.setValue(int(v)))

    def wanted_height(self, width):
        total = 6
        for ex in self.items:
            ex.layout().activate()
            total += ex.sizeHint().height() if ex.maximumHeight() > 10000 else ex.maximumHeight()
        return total
