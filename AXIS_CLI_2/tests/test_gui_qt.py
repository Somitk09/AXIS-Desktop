"""Drives the real AXIS window headlessly (Qt 'offscreen' platform)."""
import math
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from PySide6.QtCore import QRect, QSettings, Qt, qInstallMessageHandler
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:  # pragma: no cover
    HAVE_QT = False

if HAVE_QT:
    import core.logger
    import core.parser  # noqa: F401  (must load before core.commands)
    from gui import logo
    from gui.backend import Backend
    from gui.window import MainWindow
    from nlu import engine as engine_mod
    from nlu import handler as nlu_handler
    from workspace.registry import Registry
    from workspace.todos import TodoStore

_app = (QApplication.instance() or QApplication([])) if HAVE_QT else None


def pump(ms=30):
    QTest.qWait(ms)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class WindowCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backend = Backend()

    @classmethod
    def tearDownClass(cls):
        cls.backend.shutdown()

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._env = mock.patch.dict(os.environ, {"AXIS_PROJECTS_DIR": self.tmp + "/projects",
                                                 "AXIS_NLU_DB": self.tmp + "/nlu.db", "AXIS_NO_OPEN": "1"})
        self._env.start()
        self._log = mock.patch.object(core.logger, "log_event", lambda *a, **k: None)
        self._log.start()
        engine_mod.reset_engine()
        nlu_handler.reset_session()
        self.messages = []
        self._old_handler = qInstallMessageHandler(lambda mode, ctx, msg: self.messages.append(msg))
        self.win = MainWindow(self.backend, QSettings(self.tmp + "/s.ini", QSettings.IniFormat), tray=False,
                              user_name="Tester")
        self.win.set_mode("full", animate=False)
        self.win.setGeometry(QRect(0, 0, 1240, 800))
        self.win.show()
        pump(60)

    def tearDown(self):
        self.win.hide()
        self.win.deleteLater()
        qInstallMessageHandler(self._old_handler)
        self._log.stop()
        self._env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cmd(self, text, silent=False, timeout=8.0):
        self.win.submit(text, silent=silent)
        self.wait_backend(timeout)

    def wait_backend(self, timeout=8.0):
        end = time.time() + timeout
        while self.backend.busy and time.time() < end:
            pump(10)
        pump(60)
        self.assertFalse(self.backend.busy, "backend never finished")

    def thread_text(self):
        return "\n".join(ex.findChildren(type(self.win.projects.name))[1].text() for ex in self.win.home.thread.items)

    def project_dir(self, slug="smart_lamp-01"):
        return Path(self.tmp, "projects", slug)

    def todos(self, state="open"):
        with Registry() as reg:
            return TodoStore(reg).list(None, True, state)


class CommandFlowTests(WindowCase):
    def test_answers_appear_in_the_thread_and_home_comes_to_front(self):
        self.win.go("lab", animate=False)
        self.run_cmd("calc 12 * 8 + sqrt(144)")
        self.assertIn("108", self.thread_text())
        self.assertEqual(self.win.view_name, "home")
        self.assertTrue(self.win.home.thread.isVisible())

    def test_errors_are_shown_not_raised(self):
        self.run_cmd("calc 1/0")
        self.assertIn("division by zero", self.thread_text())

    def test_native_graph_opens_the_lab(self):
        self.run_cmd("graph x^2 from -3 to 3")
        self.assertEqual((self.win.view_name, self.win.lab.canvas.exprs), ("lab", ["x^2"]))
        self.assertAlmostEqual(self.win.lab.canvas.view.xmin, -3)
        self.run_cmd("graph x from 5 to 1")                 # a bad range is reported in the thread, nothing crashes
        self.assertIn("range start", self.thread_text())

    def test_bare_todo_navigates_instead_of_printing(self):
        self.run_cmd("todo")
        self.assertEqual(self.win.view_name, "tasks")
        self.assertEqual(self.win.home.thread.count(), 0)

    def test_questions_become_chips_and_answers_teach(self):
        self.run_cmd("project create Smart Lamp", silent=True)
        self.run_cmd("whip up a pdf")
        prompt = self.win._prompt
        self.assertEqual([r for r, _ in prompt["options"]], ["yes", "no"])
        self.assertEqual(len(self.win.home.thread.items[-1].chips.chips), 2)
        self.assertEqual(list(self.project_dir().glob("docs/*.pdf")), [])            # nothing ran yet
        self.win.home.thread.reply.emit("yes")
        self.wait_backend()
        self.assertEqual(len(list(self.project_dir().glob("docs/*.pdf"))), 1)
        self.assertIsNone(self.win._prompt)

    def test_no_nested_effect_painter_warnings(self):
        self.run_cmd("whip up a pdf")          # an answer with chips: the case that used to nest graphics effects
        pump(500)
        self.win.grab()
        bad = [m for m in self.messages if "QPainter" in m or "QWidgetEffect" in m or "paint device" in m]
        self.assertEqual(bad, [])


class TaskInteractionTests(WindowCase):
    def setUp(self):
        super().setUp()
        self.run_cmd("project create Smart Lamp", silent=True)
        self.run_cmd("todo order servos !high due today", silent=True)
        self.run_cmd("todo write the readme", silent=True)
        self.win.go("tasks", animate=False)
        pump(300)

    def row(self, text):
        for key, w in self.win.tasks.rows.items():
            if key[0] == "t" and w.task["text"] == text:
                return w
        self.fail(f"no row for {text}")

    def test_tasks_are_grouped_and_counted(self):
        self.assertEqual(len(self.win.tasks.rows), 4)                           # 2 headers + 2 tasks
        self.assertIn("2 open", self.win.tasks.subtitle.text())
        self.assertEqual(self.win.rail.badge, 2)

    def test_ticking_a_checkbox_completes_the_task_and_offers_undo(self):
        row = self.row("order servos")
        QTest.mouseClick(row, Qt.LeftButton, Qt.NoModifier, row.box_rect().center().toPoint())
        self.wait_backend()
        self.assertEqual([t.text for t in self.todos("open")], ["write the readme"])
        self.assertEqual([t.text for t in self.todos("done")], ["order servos"])
        self.assertIn("Completed", self.win.toast.text)
        self.assertEqual(self.win.toast.action_text, "Undo")
        self.win.toast.action.emit()                                            # press Undo
        self.wait_backend()
        self.assertEqual(len(self.todos("open")), 2)

    def test_the_add_field_creates_a_task(self):
        self.win.tasks.add.edit.setText("call the supplier due friday !high")
        self.win.tasks.add._go()
        self.wait_backend()
        added = [t for t in self.todos("open") if t.text == "call the supplier"]
        self.assertEqual((len(added), added[0].priority), (1, 1))
        self.assertIsNotNone(added[0].due)

    def test_removing_a_task_can_be_undone(self):
        row = self.row("write the readme")
        row.deleted.emit(row.task)
        self.wait_backend()
        self.assertEqual([t.text for t in self.todos("open")], ["order servos"])
        self.win.toast.action.emit()
        self.wait_backend()
        self.assertEqual(len(self.todos("open")), 2)

    def test_switching_tabs_quickly_never_raises(self):
        errors = []
        old = sys.excepthook
        sys.excepthook = lambda *a: errors.append(a)
        try:
            for i in (1, 0, 1, 0):
                self.win.tasks.seg.set_index(i)
                self.win.tasks.seg.changed.emit(i)
                pump(40)                                                        # deliberately mid-animation
            pump(500)
        finally:
            sys.excepthook = old
        self.assertEqual(errors, [])

    def test_done_tab_lists_completed_tasks(self):
        self.run_cmd("todo done 1", silent=True)
        pump(200)
        self.win.tasks.seg.set_index(1)
        self.win.tasks.seg.changed.emit(1)
        pump(300)
        texts = [w.task["text"] for k, w in self.win.tasks.rows.items() if k[0] == "t"]
        self.assertEqual(texts, ["order servos"])

    def test_home_shows_what_is_due_today(self):
        self.assertEqual([r.task["text"] for r in self.win.home.rows.values()], ["order servos"])
        self.assertIn("Tester", self.win.home.greeting.text())


class ModeAndViewTests(WindowCase):
    def test_views_switch_and_the_rail_follows(self):
        for name in ("tasks", "projects", "lab", "system", "home"):
            self.win.go(name, animate=False)
            self.assertEqual((self.win.view_name, self.win.stack.current, self.win.rail.current), (name, name, name))

    def test_compact_is_a_bar_that_grows_with_its_answer(self):
        self.win.set_mode("compact", animate=False)
        self.assertTrue(self.win.rail.isHidden() and self.win.logo.isHidden())
        bare = self.win.height()
        self.assertLess(bare, 160)
        self.run_cmd("calc 2+2")
        pump(1100)                                                              # let the answer and the resize settle
        self.assertGreater(self.win.height(), bare)
        self.assertLess(self.win.height(), 480)
        self.assertEqual(self.win.maximumHeight(), self.win.height())
        self.run_cmd("calc 3+3")
        self.assertEqual(self.win.home.thread.count(), 1)                      # compact keeps only the latest answer

    def test_graph_from_the_compact_bar_opens_the_full_window(self):
        self.win.set_mode("compact", animate=False)
        self.win.submit("graph sin(x)")
        self.assertEqual((self.win.mode, self.win.view_name), ("full", "lab"))

    def test_escape_walks_back_out(self):
        self.run_cmd("calc 1+1")
        self.win.pill.edit.setText("half typed")
        self.win._escape()
        self.assertEqual(self.win.pill.edit.text(), "")
        self.win._escape()
        self.assertEqual(self.win.home.thread.count(), 0)                       # answer cleared, greeting returns
        self.win.go("tasks", animate=False)
        self.win._escape()
        self.assertEqual(self.win.view_name, "home")
        self.win._escape()
        self.assertEqual(self.win.mode, "compact")
        self.win._escape()
        pump(300)
        self.assertFalse(self.win.isVisible())

    def test_tab_completion_and_history(self):
        e = self.win.pill.edit
        e.setText("pro")
        e._complete()
        self.assertEqual(e.text().strip(), "project")
        e.remember("calc 1+1")
        e.clear()
        QTest.keyClick(e, Qt.Key_Up)
        self.assertEqual(e.text(), "calc 1+1")

    def test_renders_something_real(self):
        img = self.win.grab().toImage()
        colors = {img.pixel(x, y) for x in range(0, img.width(), 37) for y in range(0, img.height(), 29)}
        self.assertGreater(len(colors), 10)


class PowerTests(WindowCase):
    def test_hidden_window_runs_no_timers(self):
        self.win.hide()
        pump(250)
        for t in (self.win.anim, self.win.stats_timer, self.win.power_timer):
            self.assertFalse(t.isActive())

    def test_frame_rate_follows_activity(self):
        with mock.patch.object(self.win, "isActiveWindow", return_value=True):
            self.win._last_input = time.monotonic()
            self.win._apply_power()
            self.assertEqual(self.win.anim.interval(), 50)                     # in use: 20 fps
            self.win._last_input = time.monotonic() - 20
            self.win._apply_power()
            self.assertEqual(self.win.anim.interval(), 200)                    # stepped away: 5 fps
            self.win._last_input = time.monotonic() - 300
            self.win._apply_power()
            self.assertEqual(self.win.anim.interval(), 1000)                   # gone a while: 1 fps
            self.win._touch()
            self.assertEqual(self.win.anim.interval(), 50)                     # any input wakes it
        with mock.patch.object(self.win, "isActiveWindow", return_value=False):
            self.win._last_input = time.monotonic()
            self.win._apply_power()
            self.assertEqual(self.win.anim.interval(), 333)                    # visible but unfocused: 3 fps

    def test_system_stats_are_only_sampled_while_you_look_at_them(self):
        self.win.go("home", animate=False)
        self.win._apply_power()
        self.assertFalse(self.win.stats_timer.isActive())
        self.win.go("system", animate=False)
        self.assertTrue(self.win.stats_timer.isActive())
        self.win.go("tasks", animate=False)
        self.assertFalse(self.win.stats_timer.isActive())


class FileBinTests(WindowCase):
    def setUp(self):
        super().setUp()
        self.run_cmd("project create Smart Lamp", silent=True)
        self.run_cmd("new py servo", silent=True)
        self.run_cmd("new md notes", silent=True)
        self.win.go("projects", animate=False)
        pump(200)
        self.toss = self.win.projects.toss

    def test_flinging_a_file_into_the_bin_moves_it_to_a_recoverable_trash(self):
        target = next(p for p in self.toss.by_path if p.endswith(".md"))
        ball = self.toss.by_path[target]
        left, right, top = self.toss.world.mouth
        ball.x, ball.y, ball.vx, ball.vy = (left + right) / 2, top - 60, 0.0, 0.0
        self.toss._wake()
        end = time.time() + 5
        while Path(target).exists() and time.time() < end:
            pump(20)
        pump(80)
        self.assertFalse(Path(target).exists())
        trashed = list(Path(self.tmp, "projects", ".trash").rglob("*.md"))
        self.assertEqual(len(trashed), 1)
        self.assertIn("Smart Lamp", trashed[0].read_text())                       # content intact
        self.assertEqual((self.win.toast.action_text, "bin" in self.win.toast.text), ("Undo", True))
        self.win.toast.action.emit()                                              # Undo restores it
        pump(100)
        self.assertTrue(Path(target).exists())

    def test_refuses_files_outside_the_projects_folder(self):
        outside = Path(self.tmp) / "precious.txt"
        outside.write_text("do not delete")
        self.win._on_trash(str(outside))
        self.assertEqual(outside.read_text(), "do not delete")
        self.assertIn("Can't remove", self.win.toast.text)

    def test_dropped_files_are_copied_never_moved_or_overwritten(self):
        src = Path(self.tmp) / "datasheet.pdf"
        src.write_text("%PDF-fake")
        self.win.import_file(src)
        self.win.import_file(src)
        self.assertTrue(src.exists())
        self.assertEqual(sorted(p.name for p in self.project_dir().glob("docs/*.pdf")),
                         ["datasheet-2.pdf", "datasheet.pdf"])

    def test_dropping_a_file_with_no_project_is_polite(self):
        with Registry() as reg:
            reg.forget(reg.current())
        src = Path(self.tmp) / "x.txt"
        src.write_text("x")
        self.win.import_file(src)
        self.assertIn("Create a project first", self.win.toast.text)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class LogoTests(unittest.TestCase):
    def test_the_mark_is_a_true_isometric_view_from_45_degrees(self):
        self.assertAlmostEqual(math.degrees(logo.AZIMUTH), 45.0)
        lengths = []
        for name, direction, _ in logo.AXES:
            a, b = logo.axis_segment(direction, 0, 1, 100, (0, 0))
            lengths.append(math.hypot(b[0] - a[0], b[1] - a[1]))
        self.assertAlmostEqual(lengths[0], lengths[1], places=6)                  # equal foreshortening on all axes
        self.assertAlmostEqual(lengths[1], lengths[2], places=6)

    def test_axes_point_where_desmos_puts_them(self):
        x = logo.axis_segment((1, 0, 0), 0, 1, 100, (0, 0))[1]
        y = logo.axis_segment((0, 1, 0), 0, 1, 100, (0, 0))[1]
        z = logo.axis_segment((0, 0, 1), 0, 1, 100, (0, 0))[1]
        self.assertLess(x[0], 0)                                                    # x to the lower left
        self.assertGreater(x[1], 0)
        self.assertAlmostEqual(y[0], -x[0])                                         # y mirrors it to the lower right
        self.assertAlmostEqual(y[1], x[1])
        self.assertAlmostEqual(z[0], 0)                                             # z straight up (screen y is down)
        self.assertLess(z[1], 0)

    def test_it_draws_itself_in_and_icons_are_not_blank(self):
        def ink(progress):
            pm = QPixmap(300, 300)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            logo.paint_frame(p, (150, 150), 30, progress, 1.0)
            p.end()
            img = pm.toImage()
            return sum(1 for x in range(0, 300, 3) for y in range(0, 300, 3) if img.pixelColor(x, y).alpha() > 0)
        self.assertLess(ink(0.2), ink(0.6))
        self.assertLess(ink(0.6), ink(1.0))
        icon = logo.mark_pixmap(64).toImage()
        self.assertTrue(any(icon.pixelColor(x, y).alpha() > 0 for x in range(64) for y in range(64)))


if __name__ == "__main__":
    unittest.main()
