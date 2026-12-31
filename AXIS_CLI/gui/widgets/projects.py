from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, Signal

from gui import data, paint, theme
from gui.theme import qcolor
from gui.widgets.panel import Panel

ROW_H = 27


class ProjectsPanel(Panel):
    title = "Projects"
    index = 3
    command = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.snap = None
        self._rows = []
        self._hover = -1
        self.setMouseTracking(True)

    def set_snapshot(self, snap):
        self.snap = snap
        self.update()

    def mouseMoveEvent(self, e):
        h = next((i for i, (rect, _) in enumerate(self._rows) if rect.contains(e.position())), -1)
        if h != self._hover:
            self._hover = h
            self.setCursor(Qt.PointingHandCursor if h >= 0 else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, e):
        self._hover = -1
        self.update()

    def mousePressEvent(self, e):
        for rect, proj in self._rows:
            if e.button() == Qt.LeftButton and rect.contains(e.position()):
                self.command.emit(f"project open {proj['number']}")
                return

    def paint_content(self, p, r):
        self._rows = []
        snap = self.snap
        if not snap or not snap["projects"]:
            paint.text(p, r.left(), r.top() + 6, "No projects yet.", theme.DIM, theme.ui(10))
            paint.text(p, r.left(), r.top() + 28, "Try:  project create Smart Lamp", theme.CYAN, theme.mono(9))
            return
        projects = snap["projects"]
        peak = max([x["hours"] for x in projects] + [0.001])
        heat_h = 7 * 12 + 34
        feed_n = 3 if r.height() > 330 else 0
        avail = r.height() - heat_h - feed_n * 15 - (8 if feed_n else 0)
        max_rows = max(1, int(avail // ROW_H))
        shown = projects[:max_rows]
        y = r.top()
        for i, pr in enumerate(shown):
            row = QRectF(r.left() - 4, y, r.width() + 8, ROW_H - 3)
            self._rows.append((row, pr))
            active = pr["slug"] == snap["current"]
            if active or i == self._hover:
                p.setPen(Qt.NoPen)
                p.setBrush(qcolor(theme.SURFACE2, 255 if active else 160))
                p.drawRoundedRect(row, 6, 6)
            if active:
                p.setBrush(qcolor(theme.CYAN))
                p.drawRoundedRect(QRectF(row.left(), row.top() + 5, 2.5, row.height() - 10), 1, 1)
            paint.text(p, row.left() + 10, y + 5, f"{pr['number']:02d}", theme.FAINT, theme.mono(8))
            nf = theme.ui(9.5, active)
            paint.text(p, row.left() + 32, y + 4, paint.elide(p, pr["name"], row.width() - 150, nf),
                       theme.TEXT if active else theme.DIM, nf)
            bx = row.right() - 112
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(theme.GRID))
            p.drawRoundedRect(QRectF(bx, y + 11, 54, 4), 2, 2)
            frac = pr["hours"] / peak if peak else 0
            if frac > 0:
                p.setBrush(qcolor(theme.CYAN if active else theme.DIM))
                p.drawRoundedRect(QRectF(bx, y + 11, max(3, 54 * frac), 4), 2, 2)
            paint.text(p, bx + 56, y + 5, f"{pr['hours']:g}h", theme.DIM, theme.mono(8), Qt.AlignRight, 48)
            y += ROW_H
        if len(projects) > len(shown):
            paint.text(p, r.left() + 32, y + 1, f"+ {len(projects) - len(shown)} more", theme.FAINT, theme.mono(8))
            y += 16

        # vital signs of the active project, when there is room
        hy = r.bottom() - heat_h - feed_n * 15 - (8 if feed_n else 0) + 6
        active = next((x for x in projects if x["slug"] == snap["current"]), None)
        if active and hy - y > 84:
            by = y + 8
            p.setPen(paint.pen(theme.BORDER, 1))
            p.drawLine(QPointF(r.left(), by), QPointF(r.right(), by))
            col_w = r.width() / 3
            for i, (num, lab) in enumerate(((f"{active['hours']:g}", "HOURS"), (str(snap["file_count"]), "FILES"),
                                            (str(active["components"]), "PARTS"))):
                paint.text(p, r.left() + col_w * i, by + 8, num, theme.CYAN, theme.mono(17, True), Qt.AlignHCenter, col_w)
                paint.text(p, r.left() + col_w * i, by + 34, lab, theme.FAINT, theme.ui(6.5, True, 1.4), Qt.AlignHCenter, col_w)
            paint.text(p, r.left(), by + 50, f"{active['name']} · {active['mk']}", theme.DIM, theme.ui(8),
                       Qt.AlignHCenter, r.width())

        # activity heatmap: 12 weeks x 7 days, brightness = number of logged actions that day
        paint.text(p, r.left(), hy, "ACTIVITY · 12 WEEKS", theme.FAINT, theme.ui(6.5, True, 1.4))
        cols, peak_n = data.heatmap_grid(snap["heatmap"])
        gap = 2.5
        cell = min(13.0, (r.width() - gap * (len(cols) - 1)) / max(len(cols), 1))
        for ci, col in enumerate(cols):
            for ri, n in enumerate(col):
                if n is None:
                    continue
                x, yy = r.left() + ci * (cell + gap), hy + 16 + ri * (cell + gap)
                p.setPen(Qt.NoPen)
                if n == 0:
                    p.setBrush(qcolor(theme.GRID))
                else:
                    p.setBrush(qcolor(theme.CYAN, int(70 + 185 * min(1.0, n / max(peak_n, 1)))))
                p.drawRoundedRect(QRectF(x, yy, cell, cell), 2.5, 2.5)
        total = sum(x["hours"] for x in projects)
        paint.text(p, r.left(), hy, f"Σ {total:g} h · {len(projects)} projects", theme.DIM, theme.mono(7.5),
                   Qt.AlignRight, r.width())

        if feed_n:
            fy = r.bottom() - feed_n * 15 + 2
            for ts, name, hrs, note in snap["recent"][:feed_n]:
                try:
                    when = datetime.strptime(ts, "%Y-%m-%d %H:%M").strftime("%d %b %H:%M")
                except ValueError:
                    when = ts
                line = f"{when}  {note}"
                lf = theme.mono(7.5)
                paint.text(p, r.left(), fy, paint.elide(p, line, r.width(), lf), theme.FAINT, lf)
                fy += 15
