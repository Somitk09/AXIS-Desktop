import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from gui import anim, icons, tasklogic, theme
from gui.anim import AnimatedFloat, POP, lerp_color
from gui.theme import qcolor
from gui.widgets.common import label

URGENCY_COLORS = {"overdue": theme.RED, "today": theme.AMBER, "soon": theme.DIM, "later": theme.FAINT, "none": theme.FAINT}


class TaskRow(QWidget):
    toggled = Signal(dict, bool)
    deleted = Signal(dict)
    HEIGHT = 48

    def __init__(self, task, compact=False, parent=None):
        super().__init__(parent)
        self.task, self.compact = task, compact
        self.setFixedHeight(self.HEIGHT)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_Hover)
        self.hover = AnimatedFloat(0.0, 150, parent=self)
        self.box_hover = AnimatedFloat(0.0, 120, parent=self)
        self.check = AnimatedFloat(1.0 if task["done"] else 0.0, 300, POP, self)
        for a in (self.hover, self.box_hover, self.check):
            a.changed.connect(lambda _: self.update())
        self._leaving, self._toggled_at = False, 0.0
        self._over_box = self._over_trash = False

    def update_task(self, task):
        self.task = task
        if not self.check.running():
            self.check.set(1.0 if task["done"] else 0.0)
        self.update()

    def box_rect(self):
        return QRectF(14, (self.height() - 22) / 2, 22, 22)

    def trash_rect(self):
        return QRectF(self.width() - 40, (self.height() - 28) / 2, 28, 28)

    def enterEvent(self, e):
        self.hover.to(1.0)

    def leaveEvent(self, e):
        self.hover.to(0.0)
        self.box_hover.to(0.0)

    def mouseMoveEvent(self, e):
        pos = e.position()
        over_box = self.box_rect().adjusted(-6, -6, 6, 6).contains(pos)
        self._over_trash = self.trash_rect().contains(pos) and self.hover.value > 0.3
        if over_box != self._over_box:
            self._over_box = over_box
            self.box_hover.to(1.0 if over_box else 0.0)
        self.setCursor(Qt.PointingHandCursor if (over_box or self._over_trash) else Qt.ArrowCursor)

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or self._leaving:
            return
        if self.box_rect().adjusted(-6, -6, 6, 6).contains(e.position()):
            done = not self.task["done"]
            self.check.to(1.0 if done else 0.0, 320)
            self._toggled_at = time.monotonic()
            self.toggled.emit(self.task, done)
            QTimer.singleShot(480, self.leave)               # let the tick finish, then fold away
        elif self.trash_rect().contains(e.position()) and self.hover.value > 0.3:
            self.deleted.emit(self.task)
            self.leave()

    def leave(self):
        """Fold the row away (idempotent); waits out a running check animation first."""
        if self._leaving:
            return
        self._leaving = True
        wait = max(0, int(480 - (time.monotonic() - self._toggled_at) * 1000)) if self._toggled_at else 0
        QTimer.singleShot(wait, lambda: anim.collapse(self, 260, self.deleteLater))

    @property
    def leaving(self):
        return self._leaving

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        t = self.task
        if self.hover.value > 0.01:
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(theme.SURFACE_HI, 255 * self.hover.value))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 2, 0, -2), 12, 12)
        if t["priority"] == 1:                                           # high priority: a small red bar on the edge
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(theme.RED, 220))
            p.drawRoundedRect(QRectF(2, self.height() / 2 - 8, 3, 16), 1.5, 1.5)

        # checkbox: ring -> filled disc with a tick that draws itself
        box = self.box_rect()
        c = box.center()
        k = max(0.0, min(1.0, self.check.value))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(lerp_color(theme.FAINT, theme.DIM, self.box_hover.value), 1.5))
        p.drawEllipse(box.adjusted(1, 1, -1, -1))
        if k > 0.001:
            r = (box.width() / 2 - 0.5) * min(1.12, self.check.value)
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(theme.TEXT, 255 * min(1.0, k * 1.6)))
            p.drawEllipse(c, r, r)
            tick = [QPointF(c.x() - 5.2, c.y() + 0.2), QPointF(c.x() - 1.6, c.y() + 3.8), QPointF(c.x() + 5.4, c.y() - 3.6)]
            prog = max(0.0, min(1.0, (k - 0.25) / 0.6)) * 2.0           # first segment 0..1, second 1..2
            path = QPainterPath(tick[0])
            if prog > 0:
                path.lineTo(tick[0] + (tick[1] - tick[0]) * min(prog, 1.0))
                if prog > 1.0:
                    path.lineTo(tick[1] + (tick[2] - tick[1]) * (prog - 1.0))
                pen = QPen(qcolor(theme.BG), 2.0)
                pen.setCapStyle(Qt.RoundCap)
                pen.setJoinStyle(Qt.RoundJoin)
                p.setPen(pen)
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)

        # text; the project and due labels live in fixed, right-aligned columns so rows line up
        x = 52
        right = self.width() - 16 - 34 * self.hover.value
        meta_font = theme.ui(12.5, "regular")
        DUE_W, PROJ_W = 92, 0 if self.compact else 112
        text_right = right - DUE_W - PROJ_W - 10
        color = lerp_color(theme.TEXT, theme.FAINT, k)
        if t["priority"] == 3 and not t["done"]:
            color = qcolor(theme.DIM)
        p.setFont(theme.ui(14.5, "regular"))
        fm = p.fontMetrics()
        shown = fm.elidedText(t["text"], Qt.ElideRight, int(max(text_right - x, 40)))
        p.setPen(color)
        p.drawText(QRectF(x, 0, text_right - x, self.height()), Qt.AlignVCenter | Qt.AlignLeft, shown)
        if k > 0.02:                                                     # strike-through glides across
            w = fm.horizontalAdvance(shown) * min(1.0, k * 1.4)
            p.setPen(QPen(qcolor(theme.FAINT), 1.2))
            p.drawLine(QPointF(x, self.height() / 2 + 1), QPointF(x + w, self.height() / 2 + 1))
        p.setFont(meta_font)
        if t["project"] and not self.compact:
            p.setPen(qcolor(theme.FAINT))
            shown_p = p.fontMetrics().elidedText(t["project"], Qt.ElideRight, PROJ_W - 8)
            p.drawText(QRectF(right - DUE_W - PROJ_W, 0, PROJ_W - 8, self.height()), Qt.AlignVCenter | Qt.AlignRight, shown_p)
        if t["due"] and not t["done"]:
            p.setPen(qcolor(URGENCY_COLORS.get(t["urgency"], theme.DIM)))
            p.drawText(QRectF(right - DUE_W, 0, DUE_W, self.height()), Qt.AlignVCenter | Qt.AlignRight, t["due_label"])
        if self.hover.value > 0.05:
            icons.draw_icon(p, "trash", self.trash_rect().adjusted(5, 5, -5, -5), theme.DIM, 1.4, int(255 * self.hover.value))


class AddField(QWidget):
    submitted = Signal(str)

    def __init__(self, placeholder, icon="plus", parent=None):
        super().__init__(parent)
        self.icon = icon
        self.setFixedHeight(50)
        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText(placeholder)
        self.edit.setFrame(False)
        self.edit.setStyleSheet(f"QLineEdit {{ background: transparent; border: none; color: {theme.TEXT};"
                                f" font-family: '{theme.ui_family()}'; font-size: 15px; selection-background-color: #3b3f4d; }}")
        self.edit.returnPressed.connect(self._go)
        self.focus = AnimatedFloat(0.0, 200, parent=self)
        self.focus.changed.connect(lambda _: self.update())
        self.edit.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if obj is self.edit and ev.type() in (ev.Type.FocusIn, ev.Type.FocusOut):
            self.focus.to(1.0 if ev.type() == ev.Type.FocusIn else 0.0)
        return super().eventFilter(obj, ev)

    def mousePressEvent(self, e):
        self.edit.setFocus()

    def _go(self):
        text = self.edit.text().strip()
        if text:
            self.edit.clear()
            self.submitted.emit(text)

    def resizeEvent(self, e):
        self.edit.setGeometry(52, 8, self.width() - 66, self.height() - 16)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(lerp_color(theme.LINE, "#5b5f70", self.focus.value), 1))
        p.setBrush(qcolor(theme.SURFACE))
        p.drawRoundedRect(r, 14, 14)
        icons.draw_icon(p, self.icon, QRectF(17, (self.height() - 18) / 2, 18, 18),
                        lerp_color(theme.FAINT, theme.TEXT, self.focus.value), 1.6)


class Segmented(QWidget):
    changed = Signal(int)

    def __init__(self, options, parent=None):
        super().__init__(parent)
        self.options, self.index = options, 0
        self.setFixedSize(6 + sum(len(o) * 7 + 36 for o in options), 34)
        self.pos = AnimatedFloat(0.0, 260, parent=self)
        self.pos.changed.connect(lambda _: self.update())
        self.setCursor(Qt.PointingHandCursor)

    def _cells(self):
        x, out = 3, []
        for o in self.options:
            w = len(o) * 7 + 36
            out.append((x, w))
            x += w
        return out

    def set_index(self, i):
        self.index = i
        self.pos.to(i)

    def mousePressEvent(self, e):
        for i, (x, w) in enumerate(self._cells()):
            if x <= e.position().x() < x + w and i != self.index:
                self.set_index(i)
                self.changed.emit(i)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        cells = self._cells()
        p.setPen(QPen(qcolor(theme.LINE), 1))
        p.setBrush(qcolor(theme.SURFACE))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 17, 17)
        a, b = int(self.pos.value), min(int(self.pos.value) + 1, len(cells) - 1)
        f = self.pos.value - a
        x = cells[a][0] + (cells[b][0] - cells[a][0]) * f
        w = cells[a][1] + (cells[b][1] - cells[a][1]) * f
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor(theme.SURFACE_HI))
        p.drawRoundedRect(QRectF(x, 3, w, self.height() - 6), 14, 14)
        p.setFont(theme.ui(13, "medium"))
        for i, (o, (cx, cw)) in enumerate(zip(self.options, cells)):
            near = 1.0 - min(1.0, abs(self.pos.value - i))
            p.setPen(lerp_color(theme.DIM, theme.TEXT, near))
            p.drawText(QRectF(cx, 0, cw, self.height()), Qt.AlignCenter, o)


class SectionHeader(QWidget):
    def __init__(self, text, count, parent=None):
        super().__init__(parent)
        self.setFixedHeight(40)
        self.text, self.count = text, count

    def set(self, text, count):
        self.text, self.count = text, count
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(theme.ui(13, "semibold"))
        p.setPen(qcolor(theme.DIM))
        p.drawText(QRectF(16, 10, self.width() - 32, 26), Qt.AlignVCenter | Qt.AlignLeft, self.text)
        w = p.fontMetrics().horizontalAdvance(self.text)
        p.setFont(theme.ui(13, "regular"))
        p.setPen(qcolor(theme.FAINT))
        p.drawText(QRectF(16 + w + 10, 10, 60, 26), Qt.AlignVCenter | Qt.AlignLeft, str(self.count))


class TasksView(QWidget):
    action = Signal(str, str, str)       # command, undo command, toast text
    MAX_W = 760

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mode = "open"
        self.data = {"open": [], "done": [], "counts": {"open": 0, "overdue": 0, "done_today": 0}}
        self.rows, self._seen = {}, False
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
        head = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(4)
        self.title = label("Tasks", 30, "semibold")
        self.subtitle = label("", 14, "regular", theme.DIM)
        titles.addWidget(self.title)
        titles.addWidget(self.subtitle)
        head.addLayout(titles)
        head.addStretch(1)
        self.seg = Segmented(["Open", "Done"])
        self.seg.changed.connect(self._mode)
        head.addWidget(self.seg, 0, Qt.AlignTop)
        lay.addLayout(head)
        lay.addSpacing(20)
        self.add = AddField("Add a task   e.g. call the supplier due friday !high")
        self.add.submitted.connect(self._add)
        lay.addWidget(self.add)
        lay.addSpacing(14)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; } QWidget#taskBody { background: transparent; }"
                                  "QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }"
                                  "QScrollBar::handle:vertical { background: #2c2e38; border-radius: 3px; min-height: 30px; }"
                                  "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
                                  "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }")
        body = QWidget()
        body.setObjectName("taskBody")
        self.list = QVBoxLayout(body)
        self.list.setContentsMargins(0, 0, 8, 12)
        self.list.setSpacing(0)
        self.list.addStretch(1)
        self.scroll.setWidget(body)
        lay.addWidget(self.scroll, 1)
        self.empty = label("", 15, "regular", theme.FAINT, wrap=True)
        self.empty.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.empty.setContentsMargins(0, 60, 0, 0)
        self.list.insertWidget(0, self.empty)

    def _add(self, text):
        self.action.emit(f"todo add {text}", "", "Task added")

    def _mode(self, i):
        self.mode = "open" if i == 0 else "done"
        self._sync(animate=True, rebuild=True)

    def set_state(self, snap):
        self.data = snap["todos"]
        c = self.data["counts"]
        bits = [f"{c['open']} open"]
        if c["overdue"]:
            bits.append(f"{c['overdue']} overdue")
        if c["done_today"]:
            bits.append(f"{c['done_today']} done today")
        self.subtitle.setText(" · ".join(bits))
        self._sync(animate=self._seen)
        self._seen = True

    def _on_toggle(self, task, done):
        self.action.emit(*tasklogic.toggle_action(task, done))

    def _on_delete(self, task):
        self.action.emit(*tasklogic.delete_action(task))

    def _sync(self, animate=True, rebuild=False):
        if rebuild:
            for w in list(self.rows.values()):
                w.hide()
                w.deleteLater()
            self.rows = {}
        entries = tasklogic.entries(self.data["open"], self.data["done"], self.mode)
        keys = {k for k, _ in entries}
        self.scroll.setUpdatesEnabled(False)
        for k in list(self.rows):
            if k not in keys:
                w = self.rows.pop(k)
                if isinstance(w, TaskRow):
                    w.leave()
                else:
                    w.hide()
                    w.deleteLater()
        new_count = 0
        for idx, (k, payload) in enumerate(entries):
            w = self.rows.get(k)
            fresh = w is None
            if fresh:
                if k[0] == "h":
                    w = SectionHeader(payload["label"], payload["count"])
                else:
                    w = TaskRow(payload)
                    w.toggled.connect(self._on_toggle)
                    w.deleted.connect(self._on_delete)
                self.rows[k] = w
            elif k[0] == "h":
                w.set(payload["label"], payload["count"])
            else:
                w.update_task(payload)
            self.list.removeWidget(w)
            self.list.insertWidget(idx + 1, w)
            if fresh and animate:
                anim.reveal(w, 280, delay=min(new_count, 10) * 28)
                new_count += 1
            elif fresh:
                new_count += 1
        self.scroll.setUpdatesEnabled(True)
        msg = ""
        if not entries:
            msg = ("All clear. Nothing left to do." if self.mode == "open" else "Nothing completed yet.")
            if self.mode == "open":
                msg += "\nAdd a task above, or tell AXIS: “remind me to order servos by friday”."
        self.empty.setText(msg)
        self.empty.setVisible(bool(msg))
