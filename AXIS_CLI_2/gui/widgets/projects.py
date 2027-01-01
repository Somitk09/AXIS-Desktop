from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from gui import data, theme
from gui.anim import AnimatedFloat, OUT, lerp_color
from gui.theme import qcolor
from gui.widgets.common import TextButton, label
from gui.widgets.sandbox import FileToss


class ProjectList(QWidget):
    chosen = Signal(int)
    ROW = 58

    def __init__(self, parent=None):
        super().__init__(parent)
        self.projects, self.current = [], None
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_Hover)
        self.glow = {}
        self._hover = None

    def set_projects(self, projects, current):
        self.projects, self.current = projects, current
        for pr in projects:
            if pr["slug"] not in self.glow:
                a = AnimatedFloat(0.0, 150, parent=self)
                a.changed.connect(lambda _: self.update())
                self.glow[pr["slug"]] = a
        self.setMinimumHeight(max(self.ROW * len(projects), 40))
        self.update()

    def _row_at(self, y):
        i = int(y // self.ROW)
        return self.projects[i] if 0 <= i < len(self.projects) else None

    def mouseMoveEvent(self, e):
        pr = self._row_at(e.position().y())
        slug = pr["slug"] if pr else None
        if slug != self._hover:
            if self._hover in self.glow:
                self.glow[self._hover].to(0.0)
            if slug:
                self.glow[slug].to(1.0)
            self._hover = slug
            self.setCursor(Qt.PointingHandCursor if slug else Qt.ArrowCursor)

    def leaveEvent(self, e):
        if self._hover in self.glow:
            self.glow[self._hover].to(0.0)
        self._hover = None

    def mousePressEvent(self, e):
        pr = self._row_at(e.position().y())
        if e.button() == Qt.LeftButton and pr:
            self.chosen.emit(pr["number"])

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        for i, pr in enumerate(self.projects):
            r = QRectF(0, i * self.ROW + 2, self.width(), self.ROW - 4)
            active = pr["slug"] == self.current
            g = self.glow[pr["slug"]].value
            if active or g > 0.01:
                p.setPen(Qt.NoPen)
                p.setBrush(qcolor(theme.SURFACE_HI, 255 if active else 255 * g))
                p.drawRoundedRect(r, 12, 12)
            p.setFont(theme.ui(15, "medium" if active else "regular"))
            p.setPen(qcolor(theme.TEXT if active else lerp_color(theme.DIM, theme.TEXT, g)))
            p.drawText(QRectF(16, r.top() + 8, r.width() - 80, 22), Qt.AlignVCenter, pr["name"])
            p.setFont(theme.ui(12.5))
            p.setPen(qcolor(theme.FAINT))
            p.drawText(QRectF(16, r.top() + 29, r.width() - 32, 18), Qt.AlignVCenter, f"{pr['mk']}  ·  {pr['hours']:g} h")
            if active:
                p.setPen(Qt.NoPen)
                p.setBrush(qcolor(theme.TEXT))
                p.drawEllipse(QPointF(r.right() - 18, r.center().y()), 3.2, 3.2)


class Stat(QWidget):
    def __init__(self, caption, parent=None):
        super().__init__(parent)
        self.caption, self.decimals = caption, 0
        self.value = AnimatedFloat(0.0, 800, OUT, self)
        self.value.changed.connect(lambda _: self.update())
        self.setFixedSize(130, 74)

    def set_value(self, v, decimals=0):
        self.decimals = decimals
        self.value.to(v)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(theme.ui(32, "semibold"))
        p.setPen(qcolor(theme.TEXT))
        p.drawText(QPointF(0, 40), f"{self.value.value:.{self.decimals}f}")
        p.setFont(theme.ui(13))
        p.setPen(qcolor(theme.DIM))
        p.drawText(QPointF(1, 64), self.caption)


class ChipFlow(QWidget):
    """Component names as quiet pills that wrap onto new lines."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.names = []
        self.setFont(theme.ui(13))

    def set_names(self, names):
        self.names = names
        self.setFixedHeight(self._layout(self.width() or 600)[1])
        self.update()

    def _layout(self, width):
        x = y = 0
        out = []
        fm = self.fontMetrics()
        for n in self.names:
            w = fm.horizontalAdvance(n) + 26
            if x + w > width and x:
                x, y = 0, y + 36
            out.append((n, QRectF(x, y, w, 28)))
            x += w + 8
        return out, (y + 30 if self.names else 0)

    def resizeEvent(self, e):
        self.setFixedHeight(self._layout(self.width())[1])

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(theme.ui(13))
        for n, r in self._layout(self.width())[0]:
            p.setPen(QPen(qcolor(theme.LINE), 1))
            p.setBrush(qcolor(theme.SURFACE))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
            p.setPen(qcolor(theme.DIM))
            p.drawText(r, Qt.AlignCenter, n)


class Heat(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.counts = {}
        self.setFixedHeight(7 * 15 + 4)
        self.reveal = AnimatedFloat(1.0, 900, OUT, self)
        self.reveal.changed.connect(lambda _: self.update())

    def set_counts(self, counts, animate=True):
        self.counts = counts
        if animate:
            self.reveal.set(0.0)
            self.reveal.to(1.0)
        else:
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cols, peak = data.heatmap_grid(self.counts)
        cell, gap = 12, 3
        p.setPen(Qt.NoPen)
        for ci, col in enumerate(cols):
            fade = min(1.0, max(0.0, self.reveal.value * len(cols) - ci))      # columns appear left to right
            for ri, n in enumerate(col):
                if n is None:
                    continue
                color = qcolor("#1d1f26") if n == 0 else qcolor(theme.TEXT, 70 + 185 * min(1.0, n / max(peak, 1)))
                p.setBrush(qcolor(color.name(), color.alpha() * fade))
                p.drawRoundedRect(QRectF(ci * (cell + gap), ri * (cell + gap), cell, cell), 3.5, 3.5)


class ProjectsView(QWidget):
    run = Signal(str)
    prefill = Signal(str)
    trashRequested = Signal(str)
    openRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.slug = None
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        col = QWidget()
        col.setMaximumWidth(1100)
        outer.addStretch(1)
        outer.addWidget(col, 100)
        outer.addStretch(1)
        row = QHBoxLayout(col)
        row.setContentsMargins(0, 6, 0, 0)
        row.setSpacing(36)
        left = QVBoxLayout()
        left.addWidget(label("Projects", 30, "semibold"))
        left.addSpacing(18)
        self.list = ProjectList()
        self.list.chosen.connect(lambda n: self.run.emit(f"project open {n}"))
        left.addWidget(self.list)
        left.addSpacing(6)
        new = TextButton("＋  New project", 14)
        new.clicked.connect(lambda: self.prefill.emit("project create "))
        left.addWidget(new, 0, Qt.AlignLeft)
        left.addStretch(1)
        lw = QWidget()
        lw.setFixedWidth(250)
        lw.setLayout(left)
        row.addWidget(lw)
        right = QVBoxLayout()
        right.setSpacing(0)
        self.name = label("No project yet", 30, "semibold")
        self.sub = label("Create one with  project create <name>", 14, "regular", theme.DIM)
        right.addSpacing(8)
        right.addWidget(self.name)
        right.addSpacing(4)
        right.addWidget(self.sub)
        right.addSpacing(24)
        stats = QHBoxLayout()
        self.hours, self.files, self.parts = Stat("hours"), Stat("files"), Stat("parts")
        for s in (self.hours, self.files, self.parts):
            stats.addWidget(s)
        stats.addStretch(1)
        right.addLayout(stats)
        right.addSpacing(8)
        self.chips = ChipFlow()
        right.addWidget(self.chips)
        right.addSpacing(18)
        right.addWidget(label("Activity", 13, "semibold", theme.DIM))
        right.addSpacing(8)
        self.heat = Heat()
        right.addWidget(self.heat)
        right.addSpacing(22)
        hint = QHBoxLayout()
        hint.addWidget(label("Files", 13, "semibold", theme.DIM))
        hint.addSpacing(10)
        hint.addWidget(label("Drag one into the bin to remove it. You can always undo.", 13, "regular", theme.FAINT))
        hint.addStretch(1)
        right.addLayout(hint)
        right.addSpacing(8)
        self.toss = FileToss()
        self.toss.trashRequested.connect(self.trashRequested)
        self.toss.openRequested.connect(self.openRequested)
        right.addWidget(self.toss, 1)
        right.addSpacing(10)
        row.addLayout(right, 1)

    def set_state(self, snap):
        self.list.set_projects(snap["projects"], snap["current"])
        cur = next((p for p in snap["projects"] if p["slug"] == snap["current"]), None)
        self.toss.set_files(snap["files"])
        if not cur:
            return
        changed = cur["slug"] != self.slug
        self.slug = cur["slug"]
        self.name.setText(cur["name"])
        try:
            started = datetime.strptime(cur["created"], "%Y-%m-%d %H:%M")
            created = f"{started.day} {started.strftime('%b %Y')}"
        except ValueError:
            created = cur["created"]
        self.sub.setText(cur["description"] or f"{cur['mk']}  ·  started {created}")
        self.hours.set_value(cur["hours"], 0 if float(cur["hours"]).is_integer() else 1)
        self.files.set_value(snap["file_count"])
        self.parts.set_value(cur["components"])
        self.chips.set_names(cur["component_names"])
        self.heat.set_counts(snap["heatmap"], animate=changed or not self.heat.counts)
