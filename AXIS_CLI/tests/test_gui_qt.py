"""Drives the real AXIS window headlessly (Qt 'offscreen' platform)."""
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
    from PySide6.QtCore import QPointF, QRect, QSettings, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:  # pragma: no cover
    HAVE_QT = False

if HAVE_QT:
    import core.logger
    import core.parser  # noqa: F401  (must load before core.commands)
    from gui import formatting
    from gui.backend import Backend, collect_state
    from gui.window import MainWindow
    from nlu import engine as engine_mod
    from nlu import handler as nlu_handler

_app = QApplication.instance() or QApplication([]) if HAVE_QT else None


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
        self.settings = QSettings(self.tmp + "/s.ini", QSettings.IniFormat)
        self.win = MainWindow(self.backend, self.settings, tray=False)
        self.win.set_mode("dashboard", animate=False)
        self.win.setGeometry(QRect(0, 0, 1320, 820))
        self.win.show()
        pump()

    def tearDown(self):
        self.win.hide()
        self.win.deleteLater()
        self._log.stop()
        self._env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cmd(self, text, timeout=8.0):
        self.win.submit(text)
        end = time.time() + timeout
        while self.backend.busy and time.time() < end:
            pump(10)
        pump(30)
        self.assertFalse(self.backend.busy, f"'{text}' never finished")

    def console_text(self):
        return self.win.console.view.toPlainText()

    def project_dir(self, slug="smart_lamp-01"):
        return Path(self.tmp, "projects", slug)


class CommandFlowTests(WindowCase):
    def test_commands_run_on_the_worker_and_land_in_the_console(self):
        self.run_cmd("calc 12 * 8 + sqrt(144)")
        self.assertIn("108", self.console_text())

    def test_errors_are_shown_not_raised(self):
        self.run_cmd("calc 1/0")
        self.assertIn("division by zero", self.console_text())

    def test_project_state_flows_into_the_dashboard(self):
        self.run_cmd("project create Smart Lamp")
        self.run_cmd("new py servo")
        self.run_cmd("project log 2h wiring")
        snap = self.win.projects.snap
        self.assertEqual(snap["current_name"], "Smart Lamp")
        self.assertIn("SMART LAMP", self.win.titlebar.project)
        self.assertIn("2 H", self.win.titlebar.project)
        self.assertEqual(len(self.win.sandbox.by_path), 1)      # the new file became a ball

    def test_native_graph_draws_in_the_function_lab(self):
        self.run_cmd("graph x^2 from -3 to 3")
        self.assertEqual(self.win.plot.exprs, ["x^2"])
        self.assertAlmostEqual(self.win.plot.view.xmin, -3)
        self.assertIn("plotted in Function Lab", self.console_text())
        self.run_cmd("graph x from 5 to 1")                      # bad range: reported, nothing crashes
        self.assertIn("range start", self.console_text())

    def test_graph_from_the_compact_bar_opens_the_dashboard(self):
        self.win.set_mode("compact", animate=False)
        self.win.submit("graph sin(x)")
        self.assertEqual(self.win.mode, "dashboard")

    def test_nlu_questions_become_clickable_chips_and_answers_teach(self):
        self.run_cmd("project create Smart Lamp")
        self.run_cmd("whip up a pdf")
        self.assertIsNotNone(self.win.nlu.prompt)
        self.assertEqual(self.win.nlu.chips._lay.count() >= 2, True)            # a Yes and a No button exist
        self.assertEqual([r for r, _ in self.win.nlu.prompt["options"]], ["yes", "no"])
        self.assertEqual(list(self.project_dir().glob("docs/*.pdf")), [])       # nothing ran yet
        self.win.nlu.chips.chosen.emit("yes")                                    # the user clicks "Yes"
        end = time.time() + 8
        while self.backend.busy and time.time() < end:
            pump(10)
        pump(40)
        self.assertEqual(len(list(self.project_dir().glob("docs/*.pdf"))), 1)
        self.assertIsNone(self.win.nlu.prompt)
        self.assertGreaterEqual(self.win.nlu.learned, 1)

    def test_response_card_is_compact_only(self):
        self.run_cmd("calc 1+1")
        self.assertFalse(self.win.card.isVisible())              # dashboard: answers go to the console
        self.win.set_mode("compact", animate=False)
        self.run_cmd("calc 2+2")
        self.assertTrue(self.win.card.isVisible())
        self.assertLess(self.win.height(), 400)
        self.assertEqual(self.win.maximumHeight(), self.win.height())   # a bar, not a resizable blob


class ModeAndPowerTests(WindowCase):
    def test_modes_swap_views_and_remember_geometry(self):
        self.win.set_mode("compact", animate=False)
        self.assertFalse(self.win.dash.isVisible())
        self.assertLess(self.win.height(), 200)
        self.win.set_mode("dashboard", animate=False)
        self.assertTrue(self.win.dash.isVisible())
        self.assertEqual(self.settings.value("mode"), "dashboard")
        self.assertIsNotNone(self.settings.value("geometry/compact"))

    def test_hidden_window_runs_no_timers(self):
        self.win.show()
        pump()
        self.win.hide()
        pump()
        for t in (self.win.anim, self.win.stats_timer, self.win.power_timer, self.win.clock_timer):
            self.assertFalse(t.isActive())

    def test_frame_rate_follows_activity(self):
        with mock.patch.object(self.win, "isActiveWindow", return_value=True):
            self.win._last_input = time.monotonic()
            self.win._apply_power()
            self.assertEqual(self.win.anim.interval(), 50)                  # in use: 20 fps
            self.win._last_input = time.monotonic() - 20
            self.win._apply_power()
            self.assertEqual(self.win.anim.interval(), 200)                 # walked away: 5 fps
            self.win._last_input = time.monotonic() - 300
            self.win._apply_power()
            self.assertEqual(self.win.anim.interval(), 1000)                # gone for a while: 1 fps
            self.win._touch()                                               # any input wakes it immediately
            self.assertEqual(self.win.anim.interval(), 50)
        with mock.patch.object(self.win, "isActiveWindow", return_value=False):
            self.win._apply_power()
            self.assertEqual(self.win.anim.interval(), 333)                 # visible but unfocused: 3 fps

    def test_compact_mode_does_not_sample_system_stats(self):
        self.win.set_mode("compact", animate=False)
        self.win._apply_power()
        self.assertFalse(self.win.stats_timer.isActive())

    def test_escape_walks_back_out(self):
        self.win.inputbar.edit.setText("half typed")
        self.win._escape()
        self.assertEqual(self.win.inputbar.edit.text(), "")
        self.win._escape()
        self.assertEqual(self.win.mode, "compact")
        self.win._escape()
        self.assertFalse(self.win.isVisible())

    def test_pin_toggle_keeps_the_window_where_it_was(self):
        geo = self.win.geometry()
        self.win.set_pinned(False)
        self.assertFalse(bool(self.win.windowFlags() & Qt.WindowStaysOnTopHint))
        self.win.set_pinned(True)
        self.assertTrue(bool(self.win.windowFlags() & Qt.WindowStaysOnTopHint))
        self.assertEqual(self.win.size(), geo.size())

    def test_tab_completion(self):
        e = self.win.inputbar.edit
        e.setText("pro")
        e._complete()
        self.assertEqual(e.text().strip(), "project")

    def test_renders_something_real(self):
        img = self.win.grab().toImage()
        colors = {img.pixel(x, y) for x in range(0, img.width(), 37) for y in range(0, img.height(), 29)}
        self.assertGreater(len(colors), 15)


class SandboxTests(WindowCase):
    def make_files(self):
        self.run_cmd("project create Smart Lamp")
        self.run_cmd("new py servo")
        self.run_cmd("new md notes")
        return sorted(self.win.sandbox.by_path)

    def test_throwing_a_file_into_the_bin_moves_it_to_a_recoverable_trash(self):
        paths = self.make_files()
        target = next(p for p in paths if p.endswith(".md"))
        sb = self.win.sandbox
        ball = sb.by_path[target]
        left, right, top = sb.world.mouth
        ball.x, ball.y, ball.vx, ball.vy = (left + right) / 2, top - 60, 0.0, 0.0   # held over the bin, let go
        sb._wake()
        end = time.time() + 5
        while Path(target).exists() and time.time() < end:
            pump(20)
        pump(60)
        self.assertFalse(Path(target).exists())
        trashed = list(Path(self.tmp, "projects", ".trash").rglob("*.md"))
        self.assertEqual(len(trashed), 1)
        self.assertEqual(trashed[0].read_text().count("Smart Lamp") >= 1, True)    # content intact
        self.assertTrue(sb.toast and sb.toast[1])                                    # undo is on offer
        self.assertIn("bin", self.console_text())
        self.assertNotIn(target, sb.by_path)
        # the other file is untouched
        self.assertTrue(any(Path(p).exists() for p in sb.by_path))
        # undo puts it back
        self.win._on_undo()
        self.assertTrue(Path(target).exists())
        self.assertIn(target, self.win.sandbox.by_path)

    def test_trashing_is_logged_to_the_project(self):
        paths = self.make_files()
        self.win._on_trash(paths[0])
        self.run_cmd("project show")
        self.assertIn("Moved", self.console_text())

    def test_refuses_files_outside_the_projects_folder(self):
        self.make_files()
        outside = Path(self.tmp) / "precious.txt"
        outside.write_text("do not delete")
        self.win._on_trash(str(outside))
        self.assertTrue(outside.exists())
        self.assertEqual(outside.read_text(), "do not delete")

    def test_press_and_release_on_a_ball_does_not_leave_it_stuck(self):
        paths = self.make_files()
        sb = self.win.sandbox
        for _ in range(60):
            pump(20)
        ball = sb.by_path[paths[0]]
        a = sb.arena()
        pos = QPointF(a.left() + ball.x, a.top() + ball.y).toPoint()
        QTest.mousePress(sb, Qt.LeftButton, Qt.NoModifier, pos)
        self.assertIs(sb.drag, ball)
        QTest.mouseRelease(sb, Qt.LeftButton, Qt.NoModifier, pos)
        self.assertIsNone(sb.drag)
        self.assertFalse(ball.grabbed)

    def test_dropped_files_are_copied_into_the_project_never_moved_or_overwritten(self):
        self.run_cmd("project create Smart Lamp")
        src = Path(self.tmp) / "datasheet.pdf"
        src.write_text("%PDF-fake")
        self.win.import_file(src)
        self.win.import_file(src)
        self.assertTrue(src.exists())                                              # original untouched
        copies = sorted(p.name for p in self.project_dir().glob("docs/*.pdf"))
        self.assertEqual(copies, ["datasheet-2.pdf", "datasheet.pdf"])
        self.assertIn("Imported datasheet.pdf", " ".join(n for _, _, _, n in self.win.projects.snap["recent"]))

    def test_dropping_a_file_with_no_project_is_polite(self):
        src = Path(self.tmp) / "x.txt"
        src.write_text("x")
        self.win.import_file(src)
        self.assertIn("Create a project first", self.win.sandbox.toast[0])


class FormattingTests(unittest.TestCase):
    def test_html_is_escaped_links_work_and_errors_are_flagged(self):
        from gui import formatting
        out = formatting.render_result("<script>alert(1)</script>\nsee https://example.com/a?b=1.\nMath error: nope")
        self.assertNotIn("<script>", out)
        self.assertIn('href="https://example.com/a?b=1"', out)
        self.assertEqual(formatting.line_kind("Math error: x"), "error")
        self.assertEqual(formatting.line_kind("(understood as: calc 1)"), "meta")
        self.assertEqual(formatting.line_kind("108"), "plain")

    def test_indentation_survives(self):
        from gui import formatting
        self.assertIn("&nbsp;&nbsp;Folder", formatting.render_result("  Folder"))


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class NluAccessorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._env = mock.patch.dict(os.environ, {"AXIS_NLU_DB": self.tmp + "/n.db"})
        self._env.start()
        engine_mod.reset_engine()
        nlu_handler.reset_session()

    def tearDown(self):
        self._env.stop()
        nlu_handler.reset_session()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_prompt_and_last_interpretation(self):
        run = lambda c: "ran"
        self.assertIsNone(nlu_handler.current_prompt())
        self.assertIsNone(nlu_handler.last_interpretation())
        nlu_handler.interpret_and_run("whip up a pdf", run)
        prompt = nlu_handler.current_prompt()
        self.assertEqual(prompt["kind"], "confirm")
        self.assertEqual(prompt["options"], [("yes", "Yes"), ("no", "No")])
        last = nlu_handler.last_interpretation()
        self.assertEqual((last["decision"], last["command"]), ("ask", "new pdf"))
        nlu_handler.handle_followup("no", run, "Unknown Command. Type 'help' for guidance.")
        choose = nlu_handler.current_prompt()
        self.assertEqual(choose["kind"], "choose")
        self.assertEqual(choose["options"][-1], ("cancel", "Cancel"))
        nlu_handler.handle_followup("cancel", run, "x")
        self.assertIsNone(nlu_handler.current_prompt())


if __name__ == "__main__":
    unittest.main()
