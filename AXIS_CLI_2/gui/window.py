"""AXIS main window. Frameless and quiet. Two modes in one window:
  compact   just the command box, with the latest answer beneath it (summon it anywhere)
  full      a left rail and one focused view at a time: Home, Tasks, Projects, Lab, System
The 3D axes mark sits behind everything; the orb lives only inside the command box."""
import getpass
import shutil
import time
from collections import deque
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, QRect, QRectF, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCursor, QGuiApplication, QIcon, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from gui import anim, data, logo, plotmath, theme
from gui.power import PowerPolicy
from gui.stats import SystemSampler
from gui.theme import qcolor
from gui.trashbin import TrashBin, TrashError
from gui.widgets.common import IconButton, Toast
from gui.widgets.home import HomeView
from gui.widgets.lab import LabView
from gui.widgets.pill import CommandPill
from gui.widgets.projects import ProjectsView
from gui.widgets.rail import ITEMS, Rail
from gui.widgets.system import SystemView
from gui.widgets.tasks import TasksView
from gui.widgets.viewstack import ViewStack
from mathtools.calc import CalcError
from workspace import config, creator
from workspace.registry import Registry

PAD, EDGE, COLUMN = 24, 7, 760
COMPACT_W, FULL_W, FULL_H = 720, 1240, 800
UNDO_TRASH = "__trash__"
ERRORS = ("Math error", "Project error", "To-do error", "Search error", "Research error", "Summarize error",
          "Unknown Command", "Error")


def tray_icon():
    return QIcon(logo.mark_pixmap(64))


class TitleStrip(QWidget):
    modeToggled = Signal()
    pinToggled = Signal(bool)
    fullscreenToggled = Signal()
    hideRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.compact = False
        self.pin = IconButton("pin", "Keep on top", toggle=True, parent=self)
        self.mode = IconButton("compact", "Compact bar / full window", parent=self)
        self.full = IconButton("full", "Fullscreen (F11)", parent=self)
        self.close_btn = IconButton("close", "Hide to tray (Esc)", parent=self)
        self.pin.clicked.connect(lambda: self.pinToggled.emit(self.pin.on))
        self.mode.clicked.connect(self.modeToggled)
        self.full.clicked.connect(self.fullscreenToggled)
        self.close_btn.clicked.connect(self.hideRequested)
        self._mark = None

    def set_compact(self, compact):
        self.compact = compact
        self.mode.name = "expand" if compact else "compact"
        self.full.setVisible(not compact)
        self.resizeEvent(None)
        self.update()

    def resizeEvent(self, e):
        x = self.width() - 12
        for b in (self.close_btn, self.full, self.mode, self.pin):
            if not b.isHidden():             # (isVisible() is False before the first show, which stranded them at 0,0)
                x -= b.width() + 2
                b.move(x, (self.height() - b.height()) // 2)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e):
        self.modeToggled.emit()

    def paintEvent(self, e):
        if self.compact:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        dpr = self.devicePixelRatioF()
        if self._mark is None:
            self._mark = logo.mark_pixmap(int(26 * dpr))
            self._mark.setDevicePixelRatio(dpr)
        p.drawPixmap(20, (self.height() - 26) // 2, self._mark)
        f = theme.ui(14, "semibold")
        f.setLetterSpacing(f.SpacingType.AbsoluteSpacing, 3.2)
        p.setFont(f)
        p.setPen(qcolor(theme.TEXT))
        p.drawText(52, 0, 120, self.height(), Qt.AlignVCenter, "AXIS")


class MainWindow(QWidget):
    summonRequested = Signal()

    def __init__(self, backend=None, settings=None, tray=True, user_name=None):
        super().__init__()
        self.settings = settings or QSettings("AXIS", "AXIS")
        self.backend = backend
        self.policy, self.sampler = PowerPolicy(), SystemSampler()
        self.mode, self.view_name = "full", "home"
        self._built, self._fullscreen = False, False
        self._last_input = self._last_frame = time.monotonic()
        self._silent, self._prompt, self._undo_cmd = deque(), None, ""
        self._snap, self.tray, self._geo_anim = None, None, None
        self.pinned = self.settings.value("pinned", False, type=bool)
        self.autohide = self.settings.value("autohide", True, type=bool)
        self.opacity = float(self.settings.value("opacity", 0.97))
        self.user_name = (user_name or self.settings.value("name", "")
                          or getpass.getuser().split(".")[0].split("_")[0].capitalize())

        self.setWindowTitle("AXIS")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self._apply_flags()

        self.logo = logo.AxesLogo(self)
        self.titlebar = TitleStrip(self)
        self.stack = ViewStack(self)
        self.home, self.tasks = HomeView(), TasksView()
        self.projects, self.lab, self.system = ProjectsView(), LabView(), SystemView()
        for key, page in (("home", self.home), ("tasks", self.tasks), ("projects", self.projects),
                          ("lab", self.lab), ("system", self.system)):
            self.stack.add(key, page)
        self.pill = CommandPill(self)
        self.rail = Rail(self)
        self.toast = Toast(self)
        self.pill.raise_()
        self.rail.raise_()

        self.pill.submitted.connect(self.submit)
        self.pill.escaped.connect(self._escape)
        self.rail.selected.connect(self.go)
        self.titlebar.modeToggled.connect(self.toggle_mode)
        self.titlebar.pinToggled.connect(self.set_pinned)
        self.titlebar.fullscreenToggled.connect(self.toggle_fullscreen)
        self.titlebar.hideRequested.connect(self.hide_window)
        for view in (self.home, self.tasks):
            view.action.connect(self.run_action)
        self.home.navigate.connect(self.go)
        self.home.prefill.connect(self.pill.set_text)
        self.home.thread.reply.connect(self._on_chip)
        self.home.thread.changed.connect(self._fit_compact)
        self.projects.run.connect(lambda c: self.submit(c, silent=True))
        self.projects.prefill.connect(self.pill.set_text)
        self.projects.trashRequested.connect(self._on_trash)
        self.projects.openRequested.connect(lambda path: config.open_path(path))
        self.toast.action.connect(self._toast_action)
        self.summonRequested.connect(self.summon)
        if backend:
            backend.finished.connect(self._on_finished)
            backend.busyChanged.connect(self._on_busy)

        for i, (key, _) in enumerate(ITEMS, 1):
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, activated=lambda n=key: self.go(n))
        for seq, fn in (("F11", self.toggle_fullscreen), ("Ctrl+D", self.toggle_mode),
                        ("Ctrl+K", lambda: self.pill.edit.setFocus()), ("Ctrl+Q", self.quit)):
            QShortcut(QKeySequence(seq), self, activated=fn)

        self.anim = QTimer(self)
        self.anim.setTimerType(Qt.CoarseTimer)
        self.anim.timeout.connect(self._frame)
        self.stats_timer = QTimer(self)
        self.stats_timer.timeout.connect(self._sample_stats)
        self.power_timer = QTimer(self)
        self.power_timer.setInterval(2000)
        self.power_timer.timeout.connect(self._apply_power)
        QApplication.instance().installEventFilter(self)

        self.titlebar.pin.set_on(self.pinned)
        import core.parser  # noqa: F401  (core.parser must load before core.commands: they import each other)
        from core.commands import commandsList
        self.pill.edit.words = sorted(commandsList)
        if tray:
            self._setup_tray()
        self._built = True
        self.set_mode(self.settings.value("mode", "full"), animate=False)
        view = self.settings.value("view", "home")
        self.go(view if view in dict(ITEMS) else "home", animate=False)

    # =============================================================== flags & modes
    def _apply_flags(self):
        flags = Qt.FramelessWindowHint | Qt.Window | (Qt.WindowStaysOnTopHint if self.pinned else Qt.Widget)
        visible = self.isVisible()
        self.setWindowFlags(flags)
        if visible:
            self.show()

    def set_pinned(self, on):
        self.pinned = bool(on)
        self.settings.setValue("pinned", self.pinned)
        self.titlebar.pin.set_on(self.pinned)
        self._apply_flags()

    def _screen_geo(self, pos=None):
        screen = QGuiApplication.screenAt(pos) if pos else None
        return (screen or QGuiApplication.primaryScreen()).availableGeometry()

    def _default_geometry(self, mode):
        sg = self._screen_geo(QCursor.pos())
        if mode == "compact":
            w = min(COMPACT_W, sg.width() - 40)
            return QRect(sg.center().x() - w // 2, sg.top() + int(sg.height() * 0.2), w, self._compact_height())
        w, h = min(FULL_W, sg.width() - 40), min(FULL_H, sg.height() - 40)
        return QRect(sg.center().x() - w // 2, sg.center().y() - h // 2, w, h)

    def _clamp(self, rect):
        sg = self._screen_geo(rect.center())
        w, h = min(rect.width(), sg.width()), min(rect.height(), sg.height())
        return QRect(min(max(rect.x(), sg.left() - w + 120), sg.right() - 120),
                     min(max(rect.y(), sg.top()), sg.bottom() - 60), w, h)

    def _top(self):
        return 36 if self.mode == "compact" else 46

    def _compact_height(self):
        n = self.home.thread.count()
        body = 0 if n == 0 else min(self.home.thread.wanted_height(self.width()), 380) + 16
        return self._top() + 8 + 60 + body + PAD

    def _save_geometry(self):
        if self._built and not self._fullscreen and self.isVisible():
            self.settings.setValue(f"geometry/{self.mode}", self.geometry())

    def set_mode(self, mode, animate=True):
        mode = mode if mode in ("compact", "full") else "full"
        if self._built and mode == self.mode and self.rail.isHidden() == (mode == "compact") and not self._fullscreen:
            return
        self._save_geometry()
        self.mode = mode
        compact = mode == "compact"
        self.titlebar.set_compact(compact)
        self.home.set_compact(compact)
        self.settings.setValue("mode", mode)
        if compact:
            self.stack.go("home", animate=False)
            for w in (self.rail, self.logo):
                anim.fade_to(w, 0.0, 180, done=w.hide) if animate and self.isVisible() else w.hide()
            self.stack.setVisible(self.home.thread.count() > 0)
            self.setMinimumSize(420, 0)
        else:
            self.stack.show()
            for w in (self.rail, self.logo):
                w.setGraphicsEffect(None)
                w.show()
                if animate and self.isVisible():
                    anim.fade_in(w, 320)
            self.logo.play_intro()
            self.setMinimumSize(900, 620)
            self.stack.go(self.view_name, animate=False)
        saved = self.settings.value(f"geometry/{mode}")
        target = self._clamp(saved) if isinstance(saved, QRect) else self._default_geometry(mode)
        if compact:
            target.setHeight(self._compact_height())
        self._go_geometry(target, animate and self.isVisible())
        self._layout()
        self._apply_power()
        self.update()

    def toggle_mode(self):
        self.set_mode("full" if self.mode == "compact" else "compact")

    def _go_geometry(self, rect, animate):
        if self._geo_anim:
            self._geo_anim.stop()
        self.setMaximumHeight(16777215)
        if not animate:
            self.setGeometry(rect)
        else:
            self._geo_anim = QPropertyAnimation(self, b"geometry", self)
            self._geo_anim.setDuration(300)
            self._geo_anim.setEasingCurve(QEasingCurve.OutCubic)
            self._geo_anim.setStartValue(self.geometry())
            self._geo_anim.setEndValue(rect)
            self._geo_anim.start()
        if self.mode == "compact":
            self.setMaximumHeight(rect.height())

    def _fit_compact(self):
        if self.mode != "compact" or self._fullscreen or not self._built:
            return
        self.stack.setVisible(self.home.thread.count() > 0)
        g = self.geometry()
        self._go_geometry(QRect(g.x(), g.y(), g.width(), self._compact_height()), self.isVisible())

    def toggle_fullscreen(self):
        if self._fullscreen:
            self._fullscreen = False
            self.showNormal()
            self.set_mode(self.mode, animate=False)
        else:
            self._save_geometry()
            self._fullscreen = True
            if self.mode == "compact":
                self.set_mode("full", animate=False)
            self.showFullScreen()
        self.update()

    # ===================================================================== layout
    def _layout(self):
        w, h = self.width(), self.height()
        top, compact = self._top(), self.mode == "compact"
        self.logo.setGeometry(0, 0, w, h)
        self.titlebar.setGeometry(EDGE, EDGE, w - 2 * EDGE, top - EDGE)
        left = PAD if compact else self.rail.width() + 24
        cw = max(w - left - PAD, 200)
        pw = min(COLUMN, cw)
        px = left + (cw - pw) // 2
        self.pill.setGeometry(px, top + 8, pw, 60)
        y = top + 8 + 60 + (16 if compact else 24)
        if compact:
            self.stack.setGeometry(px, y, pw, max(h - y - PAD, 0))
        else:
            self.stack.setGeometry(left, y, cw, max(h - y - PAD, 0))
        self.rail.setGeometry(6, top + 6, self.rail.width(), 5 * 46 + 24)
        self.rail.raise_()
        self.pill.raise_()
        self.toast._place()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._built:
            self._layout()

    # ================================================================== views
    def go(self, name, animate=True):
        if self.mode == "compact":
            return
        self.view_name = name
        self.settings.setValue("view", name)
        self.rail.set_current(name, animate)
        self.stack.go(name, animate and self.isVisible())
        self.logo.set_strength(1.0 if name == "home" else 0.5)
        self._apply_power()

    # =============================================================== show / hide
    def summon(self):
        if self.isVisible() and self.isActiveWindow():
            self.hide_window()
            return
        if self.mode == "compact":
            saved = self.settings.value("geometry/compact")
            self.setGeometry(self._clamp(saved) if isinstance(saved, QRect) else self._default_geometry("compact"))
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        anim.tween(self, 0, 1, 220, self.setWindowOpacity)
        self.pill.edit.setFocus()
        self._touch()

    def hide_window(self):
        self._save_geometry()
        if not self.isVisible():
            return

        def finish():
            self.hide()
            self.setWindowOpacity(1.0)
        anim.tween(self, 1, 0, 140, self.setWindowOpacity, done=finish)

    def _escape(self):
        if self.pill.edit.text():
            self.pill.edit.clear()
        elif self.home.thread.count() and (self.mode == "compact" or self.view_name == "home"):
            self.home.thread.clear()
            self.home.show_thread(False)
            if self.mode == "compact":
                self._fit_compact()
        elif self._fullscreen:
            self.toggle_fullscreen()
        elif self.mode == "full" and self.view_name != "home":
            self.go("home")
        elif self.mode == "full":
            self.set_mode("compact")
        else:
            self.hide_window()

    def showEvent(self, e):
        super().showEvent(e)
        self.power_timer.start()
        self._apply_power()
        if self.mode == "full":
            self.logo.play_intro()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.power_timer.stop()
        self._apply_power()

    def closeEvent(self, e):
        if self.tray and self.tray.isVisible():
            e.ignore()
            self.hide_window()
        else:
            self.quit()

    def quit(self):
        self._save_geometry()
        self.settings.sync()
        if self.backend:
            self.backend.shutdown()
        QApplication.quit()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange:
            self._apply_power()
            if (not self.isActiveWindow() and self.mode == "compact" and self.autohide and not self.pinned
                    and not (self.backend and self.backend.busy) and not self._prompt):
                QTimer.singleShot(250, self._maybe_hide)

    def _maybe_hide(self):
        if self.isVisible() and not self.isActiveWindow() and self.mode == "compact":
            self.hide_window()

    # ====================================================================== power
    def _touch(self):
        self._last_input = time.monotonic()
        if self.anim.interval() > 60 or not self.anim.isActive():
            self._apply_power()

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.Wheel):
            self._last_input = time.monotonic()
            if self.anim.isActive() and self.anim.interval() > 60:
                self._apply_power()
        return False

    def _apply_power(self):
        visible = self.isVisible() and not self.isMinimized()
        busy = bool(self.backend and self.backend.busy)
        interval = self.policy.interval_ms(visible=visible, focused=self.isActiveWindow(),
                                           idle_for=time.monotonic() - self._last_input, busy=busy)
        if interval == 0:
            self.anim.stop()
            self.stats_timer.stop()
            return
        if not self.anim.isActive() or self.anim.interval() != interval:
            self._last_frame = time.monotonic()
            self.anim.start(interval)
        want = self.mode == "full" and self.view_name == "system"      # stats are only sampled while you look at them
        if want and not self.stats_timer.isActive():
            self._sample_stats()
            self.stats_timer.start(1000)
        elif not want:
            self.stats_timer.stop()

    def _frame(self):
        now = time.monotonic()
        dt = min(now - self._last_frame, 0.25)
        self._last_frame = now
        self.pill.tick(dt)
        self.logo.tick(dt)

    def _sample_stats(self):
        try:
            self.system.set_sample(self.sampler.sample())
        except Exception:
            pass

    # ================================================================== commands
    def set_orb(self, state, hold=0.0):
        self.pill.orb.set_state(state, hold)

    def submit(self, text, silent=False, echo=None):
        text = text.strip()
        if not text:
            return
        self._touch()
        low = text.lower()
        if not silent:
            if low.startswith("graph ") and self._native_graph(text):
                return
            if self.mode == "full" and low in ("todo", "todos", "task", "tasks", "todo list", "tasks list"):
                self.go("tasks")
                return
        self._silent.append((silent, echo or text))
        self.set_orb("busy")
        if self.backend:
            self.backend.submit(text)

    def _native_graph(self, text):
        try:
            exprs, rng = plotmath.parse_graph(text[6:])
        except CalcError as exc:
            self._say(text, f"Math error: {exc}")
            self.set_orb("error", 1.6)
            return True
        if self.mode == "compact":
            self.set_mode("full")
        self.lab.canvas.set_functions(exprs, rng, fit_y=True)
        self.lab.field.edit.setText(", ".join(exprs))
        self.go("lab")
        self.set_orb("ok", 1.2)
        return True

    def _say(self, command, result, options=()):
        self.home.thread.add(command, result, options)
        self.home.show_thread(True)
        if self.mode == "full":
            self.go("home")
        else:
            self.stack.setVisible(True)
            self._fit_compact()

    def run_action(self, command, undo, message):
        """A click in a view (tick a task, remove one...): run quietly and confirm with a toast."""
        self._undo_cmd = undo
        self.submit(command, silent=True)
        self.toast.show_message(message, "Undo" if undo else "")

    def _toast_action(self):
        cmd, self._undo_cmd = self._undo_cmd, ""
        if cmd == UNDO_TRASH:
            self._on_undo()
        elif cmd:
            self.submit(cmd, silent=True)

    def _on_chip(self, reply):
        label = next((l for r, l in (self._prompt or {}).get("options", []) if r == reply), reply)
        self.submit(reply, echo=label)

    def _on_busy(self, busy):
        self.pill.set_busy(busy)
        self.logo.set_busy(busy)
        self._apply_power()

    def _on_finished(self, text, result, state):
        self._apply_state(state)
        if not text:
            return
        silent, echo = self._silent.popleft() if self._silent else (False, text)
        failed = result.startswith(ERRORS)
        if silent:
            if failed:
                self.toast.show_message(result.split("\n")[0][:90])
                self.set_orb("error", 1.4)
            else:
                self.set_orb("ok", 0.9)
            return
        prompt = state.get("prompt") if state else None
        self._say(echo, result, prompt["options"] if prompt else ())
        self.set_orb("ask" if prompt else ("error" if failed else "ok"), 0 if prompt else 1.4)
        if result == "Shutting down...":
            QTimer.singleShot(700, self.quit)

    def _apply_state(self, state):
        if not state:
            return
        self._prompt = state.get("prompt")
        snap = state.get("snapshot")
        if snap:
            self._apply_snapshot(snap)

    def _apply_snapshot(self, snap):
        self._snap = snap
        self.projects.set_state(snap)
        self.tasks.set_state(snap)
        self.home.set_state(snap, self.user_name)
        self.rail.set_badge(snap["todos"]["counts"]["open"])

    def refresh_snapshot(self):
        try:
            self._apply_snapshot(data.snapshot())
        except Exception:
            pass

    # ================================================== file bin & drag-and-drop
    def _on_trash(self, path):
        root = config.projects_root()
        name = Path(path).name
        try:
            TrashBin(root).trash(path)
        except TrashError as exc:
            self.projects.toss.respawn(path)
            self.toast.show_message(f"Can't remove {name}: {exc}")
            return
        try:
            with Registry(root) as reg:
                proj = reg.current()
                if proj:
                    reg.log(proj, f"Moved {name} to the bin")
        except Exception:
            pass
        self._undo_cmd = UNDO_TRASH
        self.toast.show_message(f"Moved {name} to the bin", "Undo", 7000)
        self.refresh_snapshot()

    def _on_undo(self):
        try:
            dest = TrashBin(config.projects_root()).restore()
        except TrashError as exc:
            self.toast.show_message(str(exc))
            return
        self.toast.show_message(f"Restored {dest.name}")
        self.refresh_snapshot()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            if url.isLocalFile():
                self.import_file(url.toLocalFile())

    def import_file(self, src):
        """Dropping a file copies it into the active project (never moves or overwrites)."""
        src = Path(src)
        root = config.projects_root()
        try:
            with Registry(root) as reg:
                proj = reg.current()
                if not proj:
                    self.toast.show_message("Create a project first:  project create <name>")
                    return
                if not src.is_file():
                    self.toast.show_message("Only files can be dropped in")
                    return
                directory = root / proj.folder / creator._subfolder(src.suffix.lstrip(".").lower())
                directory.mkdir(parents=True, exist_ok=True)
                dest = directory / f"{creator._unique(directory, src.stem, src.suffix)}{src.suffix}"
                shutil.copy2(src, dest)
                reg.log(proj, f"Imported {dest.name}")
        except OSError as exc:
            self.toast.show_message(f"Couldn't import: {exc.strerror}")
            return
        self.toast.show_message(f"Added {dest.name} to {proj.name}")
        self.refresh_snapshot()

    # ======================================================================= tray
    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(tray_icon(), self)
        menu = QMenu()
        menu.addAction("Show / hide AXIS", self.summon)
        menu.addAction("Compact bar", lambda: (self.summon() if not self.isVisible() else None, self.set_mode("compact")))
        menu.addAction("Full window", lambda: (self.summon() if not self.isVisible() else None, self.set_mode("full")))
        menu.addSeparator()
        for text, attr, fn in (("Always on top", "pinned", self.set_pinned),
                               ("Hide compact bar when unfocused", "autohide",
                                lambda on: (setattr(self, "autohide", on), self.settings.setValue("autohide", on)))):
            act = QAction(text, menu, checkable=True)
            act.setChecked(getattr(self, attr))
            act.toggled.connect(fn)
            menu.addAction(act)
        op = menu.addMenu("Opacity")
        for pct in (100, 94, 85, 70):
            op.addAction(f"{pct}%", lambda v=pct: self.set_opacity(v / 100))
        menu.addSeparator()
        menu.addAction("Quit AXIS", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("AXIS")
        self.tray.activated.connect(lambda r: self.summon() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    def set_opacity(self, value):
        self.opacity = value
        self.settings.setValue("opacity", value)
        self.update()

    # ============================================================ paint & mouse
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(qcolor(theme.LINE))
        p.setBrush(qcolor(theme.BG, 255 if self._fullscreen else 255 * self.opacity))
        p.drawRoundedRect(r, 0 if self._fullscreen else 20, 0 if self._fullscreen else 20)

    def _edges_at(self, pos):
        if self._fullscreen:
            return Qt.Edge(0)
        e = Qt.Edge(0)
        if pos.x() < EDGE:
            e |= Qt.LeftEdge
        if pos.x() > self.width() - EDGE:
            e |= Qt.RightEdge
        if self.mode == "full":
            if pos.y() < EDGE:
                e |= Qt.TopEdge
            if pos.y() > self.height() - EDGE:
                e |= Qt.BottomEdge
        return e

    def mouseMoveEvent(self, e):
        edges = self._edges_at(e.position().toPoint())
        lr, tb = bool(edges & (Qt.LeftEdge | Qt.RightEdge)), bool(edges & (Qt.TopEdge | Qt.BottomEdge))
        if lr and tb:
            diag = (edges & Qt.LeftEdge and edges & Qt.TopEdge) or (edges & Qt.RightEdge and edges & Qt.BottomEdge)
            self.setCursor(Qt.SizeFDiagCursor if diag else Qt.SizeBDiagCursor)
        elif lr:
            self.setCursor(Qt.SizeHorCursor)
        elif tb:
            self.setCursor(Qt.SizeVerCursor)
        else:
            self.unsetCursor()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or not self.windowHandle():
            return
        edges = self._edges_at(e.position().toPoint())
        if edges:
            self.windowHandle().startSystemResize(edges)
        elif not self._fullscreen:
            self.windowHandle().startSystemMove()
