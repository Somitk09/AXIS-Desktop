"""AXIS main window: frameless, translucent, always-on-top capable.

Two modes in one window:
  compact    a slim command bar (plus a response card when there is an answer): summon it anywhere
  dashboard  the full instrument cluster
"""
import math
import shutil
import time
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QEvent, QPoint, QPropertyAnimation, QRect, QRectF, QSettings, Qt, QTimer,
                            QThread, Signal)
from PySide6.QtGui import QAction, QCursor, QGuiApplication, QIcon, QPainter, QPixmap, QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QMenu, QSystemTrayIcon, QVBoxLayout, QWidget)

from gui import data, formatting, paint, plotmath, theme
from gui.backend import Backend
from gui.power import PowerPolicy
from gui.stats import SystemSampler
from gui.theme import qcolor
from gui.trashbin import TrashBin, TrashError
from gui.widgets.bars import InputBar, ResponseCard, TitleBar
from gui.widgets.console import ConsolePanel
from gui.widgets.nlu_panel import NluPanel
from gui.widgets.orb import OrbWidget, STATES
from gui.widgets.plotter import PlotPanel
from gui.widgets.projects import ProjectsPanel
from gui.widgets.sandbox import SandboxPanel
from gui.widgets.sysmon import SystemPanel
from gui.voice import Listener, speak
from mathtools.calc import CalcError
from workspace import config, creator
from workspace.registry import Registry

MARGIN = 14
EDGE = 7
COMPACT_W = 720
DASH_W, DASH_H = 1320, 820
ERROR_KIND = ("error",)


def make_icon(size=64):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    orb = OrbWidget(mini=True)
    orb.resize(size, size)
    orb.t = 0.6
    orb.render(pm)
    return QIcon(pm)


class MainWindow(QWidget):
    summonRequested = Signal()

    def __init__(self, backend=None, settings=None, tray=True):
        super().__init__()
        self.settings = settings or QSettings("AXIS", "AXIS")
        self.backend = backend
        self.policy = PowerPolicy()
        self.sampler = SystemSampler()
        self.mode = "dashboard"
        self._built = False
        self._fullscreen = False
        self._last_input = time.monotonic()
        self._last_frame = time.monotonic()
        self._last_trash = None
        self._last_answer = ""
        self.pinned = self.settings.value("pinned", False, type=bool)
        self.autohide = self.settings.value("autohide", True, type=bool)
        self.opacity = float(self.settings.value("opacity", 0.94))
        self.tray = None
        self._anim_geo = None

        self.setWindowTitle("AXIS")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self._apply_flags()

        # ------------------------------------------------------------ widgets
        self.titlebar = TitleBar(self)
        self.inputbar = InputBar(self)
        self.card = ResponseCard(self)
        self.system = SystemPanel()
        self.plot = PlotPanel()
        self.orb = OrbWidget()
        self.nlu = NluPanel()
        self.console = ConsolePanel()
        self.projects = ProjectsPanel()
        self.sandbox = SandboxPanel()
        self.projects.setMinimumHeight(330)
        self.plot.setMinimumHeight(250)
        self.console.setMinimumHeight(200)
        self.system.setFixedHeight(262)
        self.nlu.setFixedHeight(262)
        self.sandbox.setFixedHeight(252)
        self.orb.setMinimumWidth(240)

        self.dash = QWidget(self)
        cols = QHBoxLayout(self.dash)
        cols.setContentsMargins(0, 0, 0, 0)
        cols.setSpacing(12)
        left, center, right = QVBoxLayout(), QVBoxLayout(), QVBoxLayout()
        for lay in (left, center, right):
            lay.setSpacing(12)
        left.addWidget(self.system)
        left.addWidget(self.plot, 1)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(self.orb, 5)
        top.addWidget(self.nlu, 4)
        center.addLayout(top)
        center.addWidget(self.console, 1)
        right.addWidget(self.projects, 1)
        right.addWidget(self.sandbox)
        cols.addLayout(left, 32)
        cols.addLayout(center, 46)
        cols.addLayout(right, 32)

        root = QVBoxLayout(self)
        root.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        root.setSpacing(8)
        root.addWidget(self.titlebar)
        root.addWidget(self.inputbar)
        root.addWidget(self.card)
        root.addWidget(self.dash, 1)

        # ------------------------------------------------------------- wiring
        self.inputbar.submitted.connect(self.submit)
        self.inputbar.listenRequested.connect(self._listen)
        self.inputbar.speakRequested.connect(self._speak_last)
        self.inputbar.escaped.connect(self._escape)
        self.card.reply.connect(self.submit)
        self.nlu.reply.connect(self.submit)
        self.projects.command.connect(self.submit)
        self.titlebar.modeToggled.connect(self.toggle_mode)
        self.titlebar.pinToggled.connect(self.set_pinned)
        self.titlebar.fullscreenToggled.connect(self.toggle_fullscreen)
        self.titlebar.hideRequested.connect(self.hide_window)
        self.sandbox.trashRequested.connect(self._on_trash)
        self.sandbox.undoRequested.connect(self._on_undo)
        self.sandbox.openRequested.connect(lambda p: config.open_path(p))
        self.summonRequested.connect(self.summon)
        if backend:
            backend.finished.connect(self._on_finished)
            backend.busyChanged.connect(self._on_busy)

        for seq, fn in (("F11", self.toggle_fullscreen), ("Ctrl+D", self.toggle_mode),
                        ("Ctrl+L", lambda: self.inputbar.edit.setFocus()), ("Ctrl+Q", self.quit)):
            QShortcut(QKeySequence(seq), self, activated=fn)

        # ------------------------------------------------------------- timers
        self.anim = QTimer(self)
        self.anim.setTimerType(Qt.CoarseTimer)
        self.anim.timeout.connect(self._frame)
        self.stats_timer = QTimer(self)
        self.stats_timer.timeout.connect(self._sample_stats)
        self.power_timer = QTimer(self)
        self.power_timer.setInterval(2000)
        self.power_timer.timeout.connect(self._apply_power)
        self.clock_timer = QTimer(self)
        self.clock_timer.setInterval(15000)
        self.clock_timer.timeout.connect(self._tick_clock)
        QApplication.instance().installEventFilter(self)

        self.titlebar.btn_pin.set_on(self.pinned)
        import core.parser  # noqa: F401  (core.parser must load before core.commands: they import each other)
        from core.commands import commandsList
        self.inputbar.edit.words = sorted(commandsList)
        if tray:
            self._setup_tray()
        self._built = True
        self.set_mode(self.settings.value("mode", "dashboard"), animate=False)
        self._tick_clock()
        self.console.add_info("AXIS online. Say it naturally, or type a command. ‘help’ lists what I can do.", theme.DIM)

    # ================================================================ window flags
    def _apply_flags(self):
        flags = Qt.FramelessWindowHint | Qt.Window
        if self.pinned:
            flags |= Qt.WindowStaysOnTopHint
        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        if was_visible:
            self.show()

    def set_pinned(self, on):
        self.pinned = bool(on)
        self.settings.setValue("pinned", self.pinned)
        self.titlebar.btn_pin.set_on(self.pinned)
        self._apply_flags()

    # ================================================================ modes & geometry
    def _screen_geo(self, pos=None):
        screen = QGuiApplication.screenAt(pos) if pos else None
        return (screen or QGuiApplication.primaryScreen()).availableGeometry()

    def _default_geometry(self, mode):
        sg = self._screen_geo(QCursor.pos())
        if mode == "compact":
            w = min(COMPACT_W, sg.width() - 40)
            return QRect(sg.center().x() - w // 2, sg.top() + int(sg.height() * 0.2), w, self._compact_height())
        w, h = min(DASH_W, sg.width() - 40), min(DASH_H, sg.height() - 40)
        return QRect(sg.center().x() - w // 2, sg.center().y() - h // 2, w, h)

    def _clamp(self, rect):
        sg = self._screen_geo(rect.center())
        w, h = min(rect.width(), sg.width()), min(rect.height(), sg.height())
        x = min(max(rect.x(), sg.left() - w + 120), sg.right() - 120)
        y = min(max(rect.y(), sg.top()), sg.bottom() - 60)
        return QRect(x, y, w, h)

    def _compact_height(self):
        extra = self.card.wanted_height()
        return MARGIN * 2 + self.titlebar.height() + 8 + self.inputbar.height() + (8 + extra if extra else 0)

    def _save_geometry(self):
        if self._built and not self._fullscreen and self.isVisible():
            self.settings.setValue(f"geometry/{self.mode}", self.geometry())

    def set_mode(self, mode, animate=True):
        if mode not in ("compact", "dashboard"):
            mode = "dashboard"
        if self._built and mode == self.mode and self.settings.value("mode") == mode and not animate:
            pass
        self._save_geometry()
        self.mode = mode
        self.settings.setValue("mode", mode)
        compact = mode == "compact"
        self.titlebar.btn_mode.set_on(compact)
        self.dash.setVisible(not compact)
        self.card.setVisible(compact and self._card_has_content)
        self.setMinimumSize(*( (420, 0) if compact else (1020, 700) ))
        self.setMaximumHeight(16777215)
        saved = self.settings.value(f"geometry/{mode}")
        target = self._clamp(saved) if isinstance(saved, QRect) else self._default_geometry(mode)
        if compact:
            target.setHeight(self._compact_height())
        self._go(target, animate and self.isVisible())
        if compact:
            self.setMaximumHeight(target.height())
        self._apply_power()
        self.update()

    _card_has_content = False

    def toggle_mode(self):
        self.set_mode("dashboard" if self.mode == "compact" else "compact")

    def _go(self, rect, animate):
        if self._anim_geo:
            self._anim_geo.stop()
        if not animate:
            self.setGeometry(rect)
            return
        self.setMaximumHeight(16777215)
        self._anim_geo = QPropertyAnimation(self, b"geometry", self)
        self._anim_geo.setDuration(220)
        self._anim_geo.setEasingCurve(QEasingCurve.OutCubic)
        self._anim_geo.setStartValue(self.geometry())
        self._anim_geo.setEndValue(rect)
        if self.mode == "compact":
            self._anim_geo.finished.connect(lambda: self.setMaximumHeight(self.height()))
        self._anim_geo.start()

    def _fit_compact(self):
        if self.mode != "compact" or self._fullscreen:
            return
        self.card.setVisible(self._card_has_content)
        h = self._compact_height()
        self.setMaximumHeight(16777215)
        g = self.geometry()
        self._go(QRect(g.x(), g.y(), g.width(), h), self.isVisible())
        self.setMaximumHeight(h)

    def toggle_fullscreen(self):
        if self._fullscreen:
            self._fullscreen = False
            self.showNormal()
            self.set_mode(self.mode, animate=False)
        else:
            self._save_geometry()
            self._fullscreen = True
            if self.mode == "compact":
                self.set_mode("dashboard", animate=False)
            self.showFullScreen()
        self.update()

    # ================================================================ show / hide
    def summon(self):
        """Hotkey / tray: toggle the window. Shows it focused, ready to type."""
        if self.isVisible() and self.isActiveWindow():
            self.hide_window()
            return
        if self.mode == "compact":
            saved = self.settings.value("geometry/compact")
            self.setGeometry(self._clamp(saved) if isinstance(saved, QRect) else self._default_geometry("compact"))
        self.show()
        self.raise_()
        self.activateWindow()
        self.inputbar.edit.setFocus()
        self._touch()

    def hide_window(self):
        self._save_geometry()
        self.hide()

    def _escape(self):
        if self.inputbar.edit.text():
            self.inputbar.edit.clear()
        elif self._fullscreen:
            self.toggle_fullscreen()
        elif self.mode == "dashboard":
            self.set_mode("compact")
        else:
            self.hide_window()

    def showEvent(self, e):
        super().showEvent(e)
        self.power_timer.start()
        self.clock_timer.start()
        self._apply_power()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.power_timer.stop()
        self.clock_timer.stop()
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
                    and not (self.backend and self.backend.busy) and not self.nlu.prompt):
                QTimer.singleShot(250, self._maybe_hide)

    def _maybe_hide(self):
        if self.isVisible() and not self.isActiveWindow() and self.mode == "compact":
            self.hide_window()

    # ================================================================ power / scheduling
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
        want_stats = self.mode == "dashboard"
        if want_stats and not self.stats_timer.isActive():
            self._sample_stats()
            self.stats_timer.start(1000)
        elif not want_stats:
            self.stats_timer.stop()

    def _frame(self):
        now = time.monotonic()
        dt = min(now - self._last_frame, 0.25)
        self._last_frame = now
        if self.mode == "dashboard":
            self.orb.tick(dt)               # the big core is the one in view; the bar's mini orb holds still
        else:
            self.inputbar.orb.tick(dt)

    def _sample_stats(self):
        try:
            self.system.set_sample(self.sampler.sample())
        except Exception:
            pass

    def _tick_clock(self):
        self.titlebar.set_clock(time.strftime("%H:%M"))

    # ================================================================ commands
    def set_orb_state(self, state, hold=None):
        for o in (self.orb, self.inputbar.orb):
            o.set_state(state, hold)
        self.titlebar.state_color = STATES[state][2]
        self.titlebar.update()

    def submit(self, text):
        text = text.strip()
        if not text:
            return
        self._touch()
        if text.lower().startswith("graph ") and self._native_graph(text):
            return
        self.set_orb_state("busy")
        if self.backend:
            self.backend.submit(text)

    def _listen(self):
        self.inputbar.mic.setEnabled(False)
        self._voice_thread = QThread(self)
        self._voice_listener = Listener()
        self._voice_listener.moveToThread(self._voice_thread)
        self._voice_thread.started.connect(self._voice_listener.listen)
        self._voice_listener.finished.connect(self._on_transcription)
        self._voice_listener.finished.connect(self._voice_thread.quit)
        self._voice_listener.finished.connect(self._voice_listener.deleteLater)
        self._voice_thread.finished.connect(self._voice_thread.deleteLater)
        self._voice_thread.start()

    def _on_transcription(self, text, error):
        self.inputbar.mic.setEnabled(True)
        if error:
            self.console.add_info(f"Voice input unavailable: {error}", theme.DIM)
        elif text:
            self.submit(text)

    def _speak_last(self):
        if self._last_answer:
            try:
                speak(self._last_answer)
            except Exception as exc:
                self.console.add_info(f"Speech unavailable: {exc}", theme.DIM)

    def _native_graph(self, text):
        """graph commands are drawn live in the Function Lab instead of saving a PNG."""
        try:
            exprs, rng = plotmath.parse_graph(text[6:])
        except CalcError as exc:
            self._show_exchange(text, f"Math error: {exc}", None)
            self.set_orb_state("error", 1.5)
            return True
        self.plot.set_functions(exprs, rng, fit_y=True)
        self._show_exchange(text, "(plotted in Function Lab)", None)
        if self.mode == "compact":
            self.set_mode("dashboard")
        self.set_orb_state("ok", 1.2)
        return True

    def _show_exchange(self, command, result, prompt):
        self.console.add_exchange(command, result)
        self._card_has_content = True
        self.card.show_exchange(command, result, prompt["options"] if prompt else ())
        self.card.setVisible(self.mode == "compact")  # the window alone decides when the card shows
        self._fit_compact()

    def _on_busy(self, busy):
        self._apply_power()

    def _on_finished(self, text, result, state):
        self._apply_state(state)
        if not text:
            return
        prompt = state.get("prompt") if state else None
        self._last_answer = result
        self._show_exchange(text, result, prompt)
        if prompt:
            self.set_orb_state("ask")
        elif formatting.line_kind(result.split("\n")[-1] if result else "") == "error" or formatting.line_kind(result) == "error":
            self.set_orb_state("error", 1.6)
        else:
            self.set_orb_state("ok", 1.2)
        if result == "Shutting down...":
            QTimer.singleShot(700, self.quit)

    def _apply_state(self, state):
        if not state:
            return
        if state.get("snapshot"):
            self._apply_snapshot(state["snapshot"])
        self.nlu.set_state(state.get("last"), state.get("learned", 0), state.get("prompt"))

    def _apply_snapshot(self, snap):
        self.projects.set_snapshot(snap)
        self.sandbox.set_files(snap["files"])
        label = ""
        if snap["current_name"]:
            label = f"{snap['current_name'].upper()} · {snap['current_mk']} · {snap['current_hours']:g} H"
        self.titlebar.set_project(label)
        words = set(self.inputbar.edit.words)
        self.inputbar.edit.words = sorted(words)

    def refresh_snapshot(self):
        try:
            self._apply_snapshot(data.snapshot())
        except Exception:
            pass

    # ================================================================ sandbox: trash & import
    def _on_trash(self, path):
        root = config.projects_root()
        name = Path(path).name
        try:
            self._last_trash = TrashBin(root).trash(path)
        except TrashError as exc:
            self.sandbox.respawn(path)
            self.sandbox.show_toast(f"Can't bin {name}: {exc}")
            return
        try:
            with Registry(root) as reg:
                proj = reg.current()
                if proj:
                    reg.log(proj, f"Moved {name} to the bin")
        except Exception:
            pass
        self.sandbox.show_toast(f"Moved {name} to the bin", undoable=True)
        self.console.add_info(f"Moved {name} to the bin (undo within the Sandbox, or restore from .trash/).", theme.GOLD)
        self.refresh_snapshot()

    def _on_undo(self):
        try:
            dest = TrashBin(config.projects_root()).restore()
        except TrashError as exc:
            self.sandbox.show_toast(str(exc))
            return
        self.sandbox.show_toast(f"Restored {dest.name}")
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
                    self.sandbox.show_toast("Create a project first: project create <name>")
                    return
                if not src.is_file():
                    self.sandbox.show_toast("Only files can be dropped in")
                    return
                directory = root / proj.folder / creator._subfolder(src.suffix.lstrip(".").lower())
                directory.mkdir(parents=True, exist_ok=True)
                name = creator._unique(directory, src.stem, src.suffix)
                dest = directory / f"{name}{src.suffix}"
                shutil.copy2(src, dest)
                reg.log(proj, f"Imported {dest.name}")
        except OSError as exc:
            self.sandbox.show_toast(f"Couldn't import: {exc.strerror}")
            return
        self.sandbox.show_toast(f"Added {dest.name} to {proj.name}")
        self.refresh_snapshot()

    # ================================================================ tray
    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(make_icon(), self)
        menu = QMenu()
        menu.addAction("Show / hide AXIS", self.summon)
        menu.addAction("Compact bar", lambda: (self.summon() if not self.isVisible() else None, self.set_mode("compact")))
        menu.addAction("Dashboard", lambda: (self.summon() if not self.isVisible() else None, self.set_mode("dashboard")))
        menu.addSeparator()
        for label, attr, fn in (("Always on top", "pinned", self.set_pinned), ("Hide when unfocused (compact)", "autohide",
                                lambda on: (setattr(self, "autohide", on), self.settings.setValue("autohide", on)))):
            act = QAction(label, menu, checkable=True)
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
        self.tray.activated.connect(lambda reason: self.summon() if reason == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    def set_opacity(self, value):
        self.opacity = value
        self.settings.setValue("opacity", value)
        self.update()

    # ================================================================ painting & mouse
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(MARGIN - 6, MARGIN - 6, -(MARGIN - 6), -(MARGIN - 6))
        radius = 0 if self._fullscreen else 18
        alpha = 255 if self._fullscreen else int(255 * self.opacity)
        p.setPen(paint.pen(theme.BORDER, 1))
        p.setBrush(qcolor(theme.BG, alpha))
        p.drawRoundedRect(r if not self._fullscreen else QRectF(self.rect()), radius, radius)
        if self.mode == "dashboard":  # faint dot grid, drawn once into a pixmap and reused
            key = (self.width(), self.height(), self.devicePixelRatioF())
            if getattr(self, "_grid_key", None) != key:
                dpr = self.devicePixelRatioF()
                self._grid = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
                self._grid.setDevicePixelRatio(dpr)
                self._grid.fill(Qt.transparent)
                g = QPainter(self._grid)
                g.setPen(Qt.NoPen)
                g.setBrush(qcolor(theme.TEXT, 9))
                for gx in range(int(r.left()) + 24, int(r.right()), 24):
                    for gy in range(int(r.top()) + 24, int(r.bottom()), 24):
                        g.drawRect(gx, gy, 1, 1)
                g.end()
                self._grid_key = key
            p.drawPixmap(0, 0, self._grid)

    def _edges_at(self, pos):
        if self._fullscreen:
            return Qt.Edge(0)
        e = Qt.Edge(0)
        if pos.x() < EDGE:
            e |= Qt.LeftEdge
        if pos.x() > self.width() - EDGE:
            e |= Qt.RightEdge
        if self.mode == "dashboard":
            if pos.y() < EDGE:
                e |= Qt.TopEdge
            if pos.y() > self.height() - EDGE:
                e |= Qt.BottomEdge
        return e

    def mouseMoveEvent(self, e):
        edges = self._edges_at(e.position().toPoint())
        left_right = bool(edges & (Qt.LeftEdge | Qt.RightEdge))
        top_bottom = bool(edges & (Qt.TopEdge | Qt.BottomEdge))
        if left_right and top_bottom:
            diag = (edges & Qt.LeftEdge and edges & Qt.TopEdge) or (edges & Qt.RightEdge and edges & Qt.BottomEdge)
            self.setCursor(Qt.SizeFDiagCursor if diag else Qt.SizeBDiagCursor)
        elif left_right:
            self.setCursor(Qt.SizeHorCursor)
        elif top_bottom:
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
            self.windowHandle().startSystemMove()  # drag from any empty area

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.mode == "compact":
            QTimer.singleShot(0, self._fit_compact_height_only)

    def _fit_compact_height_only(self):
        pass
