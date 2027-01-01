"""The command box. A single quiet pill; the orb sits inside it and is the only thing that glows.
While AXIS is working a short light travels around the outline."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QLineEdit, QWidget

from gui import icons, theme
from gui.anim import AnimatedFloat, lerp_color
from gui.theme import qcolor
from gui.widgets.orb import OrbWidget

HEIGHT = 60


class CommandEdit(QLineEdit):
    escaped = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.history, self._pos, self.words, self._matches, self._idx = [], 0, [], [], -1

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


class CommandPill(QWidget):
    submitted = Signal(str)
    escaped = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(HEIGHT)
        self.orb = OrbWidget(self)
        self.edit = CommandEdit(self)
        self.edit.setPlaceholderText("Ask AXIS anything")
        self.edit.setFrame(False)
        self.edit.setStyleSheet(
            f"QLineEdit {{ background: transparent; border: none; color: {theme.TEXT};"
            f" font-family: '{theme.ui_family()}'; font-size: 16px; selection-background-color: #3b3f4d; }}")
        self.edit.returnPressed.connect(self._submit)
        self.edit.escaped.connect(self.escaped)
        self.focus = AnimatedFloat(0.0, 220, parent=self)
        self.hint = AnimatedFloat(0.0, 160, parent=self)
        self.hover = AnimatedFloat(0.0, 160, parent=self)
        self.edit.textChanged.connect(lambda t: self.hint.to(1.0 if t.strip() else 0.0, 160))
        for a in (self.focus, self.hint, self.hover):
            a.changed.connect(lambda _: self.update())
        self.edit.installEventFilter(self)
        self.setAttribute(Qt.WA_Hover)
        self.busy = False
        self.sweep = 0.0

    def eventFilter(self, obj, ev):
        if obj is self.edit and ev.type() in (ev.Type.FocusIn, ev.Type.FocusOut):
            self.focus.to(1.0 if ev.type() == ev.Type.FocusIn else 0.0)
        return super().eventFilter(obj, ev)

    def enterEvent(self, e):
        self.hover.to(1.0)

    def leaveEvent(self, e):
        self.hover.to(0.0)

    def mousePressEvent(self, e):
        self.edit.setFocus()

    def set_busy(self, busy):
        self.busy = busy
        self.update()

    def tick(self, dt):
        self.orb.tick(dt)
        if self.busy:
            self.sweep = (self.sweep + dt * 0.45) % 1.0

    def set_text(self, text):
        self.edit.setText(text)
        self.edit.setFocus()
        self.edit.setCursorPosition(len(text))

    def _submit(self):
        text = self.edit.text().strip()
        if text:
            self.edit.remember(text)
            self.edit.clear()
            self.submitted.emit(text)

    def resizeEvent(self, e):
        self.orb.move(2, (self.height() - self.orb.height()) // 2)
        self.edit.setGeometry(70, 10, self.width() - 70 - 56, self.height() - 20)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, r.height() / 2, r.height() / 2)
        p.fillPath(path, qcolor(theme.SURFACE_HI if self.hover.value > 0.5 else theme.SURFACE))

        col = self.orb.color()                       # the orb lights the box from within (clipped to the pill)
        p.save()
        p.setClipPath(path)
        g = QRadialGradient(QPointF(self.orb.x() + self.orb.width() / 2, self.height() / 2), 210)
        g.setColorAt(0, qcolor(col, 34 + 20 * self.focus.value))
        g.setColorAt(1, qcolor(col, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawRect(self.rect())
        p.restore()

        p.setPen(QPen(lerp_color(theme.LINE, "#6b6f80", self.focus.value), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        if self.busy:                                # a short light circling the outline
            pen = QPen(qcolor(col, 230), 2.0)
            pen.setCapStyle(Qt.RoundCap)
            length = path.length()
            pen.setDashPattern([length * 0.16 / 2.0, length / 2.0])
            pen.setDashOffset(-self.sweep * length / 2.0)
            p.setPen(pen)
            p.drawPath(path)

        if self.hint.value > 0.01:
            icons.draw_icon(p, "enter", QRectF(self.width() - 46, (self.height() - 20) / 2, 20, 20), theme.DIM,
                            1.5, int(255 * self.hint.value))
