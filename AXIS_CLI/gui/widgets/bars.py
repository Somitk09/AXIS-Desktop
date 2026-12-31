import time

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from gui import formatting, paint, theme
from gui.theme import qcolor
from gui.widgets.chips import ChipBar
from gui.widgets.console import make_browser
from gui.widgets.orb import OrbWidget


class GlyphButton(QWidget):
    clicked = Signal()

    def __init__(self, kind, tip, toggle=False, parent=None):
        super().__init__(parent)
        self.kind, self.toggle, self.on, self._hover = kind, toggle, False, False
        self.setFixedSize(30, 26)
        self.setToolTip(tip)
        self.setCursor(Qt.PointingHandCursor)

    def set_on(self, on):
        self.on = on
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self.toggle:
                self.on = not self.on
            self.clicked.emit()
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(theme.RED if self.kind == "close" else theme.SURFACE2, 120 if self.kind == "close" else 255))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 6, 6)
        color = theme.GOLD if self.on else (theme.TEXT if self._hover else theme.DIM)
        p.setPen(paint.pen(color, 1.4))
        p.setBrush(Qt.NoBrush)
        cx, cy = self.width() / 2, self.height() / 2
        k = self.kind
        if k == "pin":
            p.setBrush(qcolor(color) if self.on else Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy - 2.5), 3.2, 3.2)
            p.drawLine(QPointF(cx, cy + 0.7), QPointF(cx, cy + 6))
        elif k == "mode":   # chevrons: up = collapse to the bar, down = open the dashboard
            d = -1 if self.on else 1
            for off in (-3.5, 1.5):
                p.drawLine(QPointF(cx - 4, cy + off - d * 1.5), QPointF(cx, cy + off + d * 1.5))
                p.drawLine(QPointF(cx, cy + off + d * 1.5), QPointF(cx + 4, cy + off - d * 1.5))
        elif k == "full":
            for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                x, y = cx + sx * 5, cy + sy * 4
                p.drawLine(QPointF(x, y), QPointF(x - sx * 3, y))
                p.drawLine(QPointF(x, y), QPointF(x, y - sy * 3))
        elif k == "close":
            p.drawLine(QPointF(cx - 4, cy - 4), QPointF(cx + 4, cy + 4))
            p.drawLine(QPointF(cx + 4, cy - 4), QPointF(cx - 4, cy + 4))


class TitleBar(QWidget):
    modeToggled = Signal()
    pinToggled = Signal(bool)
    fullscreenToggled = Signal()
    hideRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(34)
        self.project = ""
        self.clock = time.strftime("%H:%M")
        self.state_color = theme.CYAN
        self.btn_pin = GlyphButton("pin", "Keep on top", toggle=True, parent=self)
        self.btn_mode = GlyphButton("mode", "Compact bar / dashboard", toggle=True, parent=self)
        self.btn_full = GlyphButton("full", "Fullscreen (F11)", parent=self)
        self.btn_close = GlyphButton("close", "Hide to tray (Esc)", parent=self)
        self.btn_pin.clicked.connect(lambda: self.pinToggled.emit(self.btn_pin.on))
        self.btn_mode.clicked.connect(self.modeToggled)
        self.btn_full.clicked.connect(self.fullscreenToggled)
        self.btn_close.clicked.connect(self.hideRequested)

    def set_project(self, text):
        self.project = text
        self.update()

    def set_clock(self, text):
        self.clock = text
        self.update()

    def resizeEvent(self, e):
        x = self.width() - 8
        for b in (self.btn_close, self.btn_full, self.btn_mode, self.btn_pin):
            x -= b.width() + 2
            b.move(x, (self.height() - b.height()) // 2)
        self._buttons_left = x

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e):
        self.modeToggled.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor(self.state_color))
        p.drawEllipse(QPointF(18, self.height() / 2), 3.2, 3.2)
        paint.text(p, 30, 8, "AXIS", theme.TEXT, theme.ui(10, True, 4.0))
        x = 92
        if self.project:
            f = theme.ui(7.5, True, 1.2)
            p.setFont(f)
            w = min(p.fontMetrics().horizontalAdvance(self.project) + 20, max(self._buttons_left - x - 80, 60))
            p.setPen(paint.pen(theme.BORDER, 1))
            p.setBrush(qcolor(theme.SURFACE2, 200))
            p.drawRoundedRect(QRectF(x, 7, w, 20), 10, 10)
            paint.text(p, x, 7, paint.elide(p, self.project, w - 16, f), theme.DIM, f, Qt.AlignHCenter, w)
        paint.text(p, self._buttons_left - 62, 8, self.clock, theme.DIM, theme.mono(9.5), Qt.AlignRight, 56)


class CommandEdit(QLineEdit):
    escaped = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.history, self._pos, self.words, self._matches = [], 0, [], []

    def remember(self, text):
        if text and (not self.history or self.history[-1] != text):
            self.history.append(text)
        self._pos = len(self.history)

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Up and self.history:
            self._pos = max(0, self._pos - 1)
            self.setText(self.history[self._pos])
        elif k == Qt.Key_Down and self.history:
            self._pos = min(len(self.history), self._pos + 1)
            self.setText(self.history[self._pos] if self._pos < len(self.history) else "")
        elif k == Qt.Key_Tab:
            self._complete()
        elif k == Qt.Key_Escape:
            self.escaped.emit()
        else:
            self._matches = []
            super().keyPressEvent(e)

    def focusNextPrevChild(self, nxt):
        return False  # Tab belongs to completion

    def _complete(self):
        text = self.text()
        if " " in text.strip():
            return
        if not self._matches:
            self._matches = sorted(w for w in self.words if w.startswith(text.lower())) if text else []
            self._idx = -1
        if self._matches:
            self._idx = (self._idx + 1) % len(self._matches)
            self.setText(self._matches[self._idx] + " ")


class InputBar(QWidget):
    submitted = Signal(str)
    escaped = Signal()
    listenRequested = Signal()
    speakRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(58)
        self.orb = OrbWidget(mini=True, parent=self)
        self.orb.setFixedSize(40, 40)
        self.edit = CommandEdit(self)
        self.edit.setPlaceholderText("Ask AXIS anything…   try: “make me a pdf”   ·   “graph sin(x)”   ·   “research mqtt”")
        self.edit.setStyleSheet(
            f"QLineEdit {{ background: transparent; border: none; color: {theme.TEXT}; font-family: '{theme.ui_family()}';"
            f" font-size: 15px; selection-background-color: {theme.CYAN}; selection-color: {theme.BG}; }}")
        self.edit.returnPressed.connect(self._submit)
        self.edit.escaped.connect(self.escaped)
        self.edit.installEventFilter(self)
        self.mic = QPushButton("Talk", self)
        self.mic.setToolTip("Speak a command")
        self.mic.setCursor(Qt.PointingHandCursor)
        self.mic.setStyleSheet(self._button_style())
        self.mic.clicked.connect(self.listenRequested)
        self.speak = QPushButton("Speak", self)
        self.speak.setToolTip("Read the latest answer aloud")
        self.speak.setCursor(Qt.PointingHandCursor)
        self.speak.setStyleSheet(self._button_style())
        self.speak.clicked.connect(self.speakRequested)

    @staticmethod
    def _button_style():
        return (f"QPushButton {{ color: {theme.DIM}; background: transparent; border: 1px solid {theme.BORDER};"
                " border-radius: 7px; padding: 4px 8px; }"
                f"QPushButton:hover {{ color: {theme.TEXT}; border-color: {theme.CYAN}; }}")

    def eventFilter(self, obj, ev):
        if obj is self.edit and ev.type() in (ev.Type.FocusIn, ev.Type.FocusOut):
            self.update()
        return super().eventFilter(obj, ev)

    def _submit(self):
        text = self.edit.text().strip()
        if text:
            self.edit.remember(text)
            self.edit.clear()
            self.submitted.emit(text)

    def resizeEvent(self, e):
        self.orb.move(12, (self.height() - 40) // 2)
        self.mic.setGeometry(self.width() - 118, 14, 52, 30)
        self.speak.setGeometry(self.width() - 60, 14, 52, 30)
        self.edit.setGeometry(64, 8, self.width() - 64 - 128, self.height() - 16)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        focus = self.edit.hasFocus()
        p.setPen(paint.pen(theme.CYAN if focus else theme.BORDER, 1.2 if focus else 1, 255 if focus else 255))
        p.setBrush(qcolor(theme.SURFACE2, 235))
        p.drawRoundedRect(r, 14, 14)
        if focus:
            p.setPen(paint.pen(theme.CYAN, 4, 22))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-1, -1, 1, 1), 15, 15)
        paint.text(p, 0, (self.height() - 18) / 2, "⏎", theme.FAINT, theme.mono(11), Qt.AlignRight, self.width() - 18)


class ResponseCard(QWidget):
    """Compact mode's answer area: the last exchange plus clickable answers."""
    reply = Signal(str)
    MAX_H = 300

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(8)
        self.view = make_browser(self)
        self.chips = ChipBar(self)
        self.chips.chosen.connect(self.reply)
        lay.addWidget(self.view)
        lay.addWidget(self.chips)
        self.setVisible(False)

    has_content = False

    def show_exchange(self, command, result, options=()):
        self.has_content = True
        self.view.setHtml(formatting.render_exchange(command, result))
        self.chips.set_options(list(options))

    def wanted_height(self):
        if not self.has_content:
            return 0
        doc = self.view.document()
        doc.setTextWidth(max(self.view.viewport().width(), 300))
        h = int(doc.size().height()) + 24 + (44 if self.chips.isVisible() else 0)
        return min(max(h, 64), self.MAX_H)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(paint.pen(theme.BORDER, 1))
        p.setBrush(qcolor(theme.SURFACE, 225))
        p.drawRoundedRect(r, 12, 12)
