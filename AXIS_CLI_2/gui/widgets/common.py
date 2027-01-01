from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QLabel, QWidget
from PySide6.QtGui import QPen

from gui import icons, theme
from gui.anim import AnimatedFloat, lerp_color
from gui.theme import qcolor


def label(text, size=13, weight="regular", color=theme.TEXT, wrap=False, mono=False):
    lb = QLabel(text)
    lb.setFont(theme.mono(size, weight) if mono else theme.ui(size, weight))
    lb.setStyleSheet(f"color: {color}; background: transparent;")
    lb.setWordWrap(wrap)
    lb.setAttribute(Qt.WA_TransparentForMouseEvents)
    return lb


class TextButton(QWidget):
    """A quiet text link/button that brightens on hover."""
    clicked = Signal()

    def __init__(self, text, size=13, color=theme.DIM, hover=theme.TEXT, weight="medium", parent=None):
        super().__init__(parent)
        self.text, self.size, self.weight = text, size, weight
        self.color, self.hover_color = color, hover
        self.h = AnimatedFloat(0.0, 140, parent=self)
        self.h.changed.connect(lambda _: self.update())
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setFont(theme.ui(size, weight))
        self.setFixedSize(self.fontMetrics().horizontalAdvance(text) + 4, int(size * 1.9))

    def set_text(self, text):
        self.text = text
        self.setFixedWidth(self.fontMetrics().horizontalAdvance(text) + 4)
        self.update()

    def enterEvent(self, e):
        self.h.to(1.0)

    def leaveEvent(self, e):
        self.h.to(0.0)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(theme.ui(self.size, self.weight))
        p.setPen(lerp_color(self.color, self.hover_color, self.h.value))
        p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignLeft, self.text)


class IconButton(QWidget):
    clicked = Signal()

    def __init__(self, name, tip="", size=28, icon=15, toggle=False, parent=None):
        super().__init__(parent)
        self.name, self.toggle, self.on, self.icon_px = name, toggle, False, icon
        self.setFixedSize(size, size)
        self.setToolTip(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.h = AnimatedFloat(0.0, 140, parent=self)
        self.h.changed.connect(lambda _: self.update())

    def set_on(self, on):
        self.on = on
        self.update()

    def enterEvent(self, e):
        self.h.to(1.0)

    def leaveEvent(self, e):
        self.h.to(0.0)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self.toggle:
                self.on = not self.on
            self.clicked.emit()
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.h.value > 0.01:
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(theme.SURFACE_HI, 255 * self.h.value))
            p.drawRoundedRect(QRectF(self.rect()), 8, 8)
        color = theme.TEXT if self.on else lerp_color(theme.FAINT, theme.TEXT, self.h.value)
        c = QRectF(self.rect()).center()
        s = self.icon_px
        icons.draw_icon(p, self.name, QRectF(c.x() - s / 2, c.y() - s / 2, s, s), color, 1.5)


class Toast(QWidget):
    """A small snackbar that rises from the bottom, offers one action (Undo), and quietly leaves."""
    action = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.text, self.action_text = "", ""
        self.t = AnimatedFloat(0.0, 260, parent=self)
        self.t.changed.connect(self._moved)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.t.to(0.0, 220))
        self._action_rect = QRectF()
        self.hide()

    def show_message(self, text, action_text="", ms=5200):
        self.text, self.action_text = text, action_text
        self.setFont(theme.ui(13.5, "regular"))
        fm = self.fontMetrics()
        w = fm.horizontalAdvance(text) + 44 + (fm.horizontalAdvance(action_text) + 28 if action_text else 0)
        self.setFixedSize(min(int(w), max(self.parent().width() - 40, 200)), 44)
        self.show()
        self.raise_()
        self.t.set(0.0)
        self.t.to(1.0, 280)
        self.timer.start(ms)
        self._place()

    def _place(self):
        par = self.parent()
        lift = (1 - self.t.value) * 16
        self.move(int((par.width() - self.width()) / 2), int(par.height() - self.height() - 28 + lift))

    def _moved(self, v):
        self._place()
        if v <= 0.001:
            self.hide()
        self.update()

    def mousePressEvent(self, e):
        if self.action_text and self._action_rect.contains(e.position()):
            self.timer.stop()
            self.t.to(0.0, 160)
            self.action.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setOpacity(self.t.value)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(qcolor(theme.LINE), 1))
        p.setBrush(qcolor("#202127"))
        p.drawRoundedRect(r, 22, 22)
        p.setFont(self.font())
        fm = p.fontMetrics()
        aw = fm.horizontalAdvance(self.action_text) + 28 if self.action_text else 0
        avail = self.width() - 40 - aw
        p.setPen(qcolor(theme.TEXT))
        p.drawText(QRectF(20, 0, avail, self.height()), Qt.AlignVCenter, fm.elidedText(self.text, Qt.ElideRight, int(avail)))
        if self.action_text:
            self._action_rect = QRectF(self.width() - aw - 8, 6, aw, self.height() - 12)
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(theme.TEXT, 22))
            p.drawRoundedRect(self._action_rect, 15, 15)
            p.setFont(theme.ui(13.5, "semibold"))
            p.setPen(qcolor(theme.TEXT))
            p.drawText(self._action_rect, Qt.AlignCenter, self.action_text)
