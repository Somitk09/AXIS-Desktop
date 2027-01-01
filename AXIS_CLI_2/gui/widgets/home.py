import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from gui import anim, tasklogic, theme
from gui.widgets.common import TextButton, label
from gui.widgets.tasks import TaskRow
from gui.widgets.thread import ThreadView

SUGGESTIONS = (("New project", "project create "), ("Add a task", "todo "),
               ("Plot a function", "graph sin(x), cos(x)"), ("Research a topic", "research "))


class HomeView(QWidget):
    action = Signal(str, str, str)
    navigate = Signal(str)
    prefill = Signal(str)
    MAX_W = 760

    def __init__(self, parent=None):
        super().__init__(parent)
        self.compact, self.threaded, self.rows = False, False, {}
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        col = QWidget()
        col.setMaximumWidth(self.MAX_W)
        outer.addStretch(1)
        outer.addWidget(col, 100)
        outer.addStretch(1)
        stack = QVBoxLayout(col)
        stack.setContentsMargins(0, 0, 0, 0)

        self.glance = QWidget()
        g = QVBoxLayout(self.glance)
        g.setContentsMargins(0, 40, 0, 0)
        g.setSpacing(0)
        self.greeting = label("Good evening", 36, "semibold")
        self.summary = label("", 16, "regular", theme.DIM)
        g.addWidget(self.greeting)
        g.addSpacing(6)
        g.addWidget(self.summary)
        g.addSpacing(38)
        head = QHBoxLayout()
        head.addWidget(label("Today", 14, "semibold", theme.DIM))
        head.addStretch(1)
        more = TextButton("All tasks", 13)
        more.clicked.connect(lambda: self.navigate.emit("tasks"))
        head.addWidget(more)
        g.addLayout(head)
        g.addSpacing(6)
        self.list = QVBoxLayout()
        self.list.setSpacing(0)
        g.addLayout(self.list)
        self.empty = label("Nothing due. Tell me what's next.", 15, "regular", theme.FAINT)
        self.empty.setContentsMargins(16, 10, 0, 0)
        g.addWidget(self.empty)
        g.addSpacing(34)
        sug = QHBoxLayout()
        sug.setSpacing(22)
        for text, fill in SUGGESTIONS:
            b = TextButton(text, 14, theme.FAINT, theme.TEXT)
            b.clicked.connect(lambda _=None, f=fill: self.prefill.emit(f))
            sug.addWidget(b)
        sug.addStretch(1)
        g.addLayout(sug)
        g.addStretch(1)
        stack.addWidget(self.glance)

        self.thread = ThreadView()
        self.thread.hide()
        stack.addWidget(self.thread, 1)

    def set_compact(self, compact):
        self.compact = compact
        self.thread.set_limit(1 if compact else None)
        if compact:
            self.glance.hide()
            self.thread.show()
        else:
            self.show_thread(self.thread.count() > 0, animate=False)

    def show_thread(self, on, animate=True):
        if self.compact:
            return
        self.threaded = on
        if on:
            if animate and not self.thread.isVisible():
                self.thread.show()
                anim.fade_in(self.thread, 280)
                anim.fade_to(self.glance, 0.0, 160, done=self.glance.hide)
            else:
                self.glance.hide()
                self.thread.show()
        else:
            self.thread.hide()
            self.glance.setGraphicsEffect(None)
            self.glance.show()
            if animate:
                anim.fade_in(self.glance, 300)

    def set_state(self, snap, name):
        self.greeting.setText(tasklogic.greeting(datetime.datetime.now().hour, name))
        self.summary.setText(tasklogic.summary(snap["todos"], snap["current_name"]))
        items = snap["todos"]["open"]
        due = [t for t in items if t["urgency"] in ("overdue", "today")]
        today = (due or items)[:4]
        keys = {t["id"] for t in today}
        for k in list(self.rows):
            if k not in keys:
                self.rows.pop(k).leave()
        for i, t in enumerate(today):
            row = self.rows.get(t["id"])
            if row is None:
                row = TaskRow(t, compact=True)
                row.toggled.connect(lambda task, done: self.action.emit(*tasklogic.toggle_action(task, done)))
                row.deleted.connect(lambda task: self.action.emit(*tasklogic.delete_action(task)))
                self.rows[t["id"]] = row
                self.list.addWidget(row)
                anim.reveal(row, 300, delay=80 + 60 * i)
            else:
                row.update_task(t)
        self.empty.setVisible(not today)
