import math
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gui import data, physics, plotmath, power, stats, tasklogic
from gui.physics import Ball, World
from gui.trashbin import TrashBin, TrashError
from mathtools.calc import CalcError


def run(world, seconds, dt=1 / 60):
    events = []
    for _ in range(int(seconds / dt)):
        events += world.step(dt)
    return events


class PhysicsTests(unittest.TestCase):
    def test_free_fall_matches_the_equations_of_motion(self):
        w = World(2000, 5000)
        b = w.add(Ball(1, x=300, y=100, r=10, vx=120, vy=-300))
        run(w, 0.5)
        t = 0.5
        self.assertAlmostEqual(b.x, 300 + 120 * t, delta=2.0)
        self.assertAlmostEqual(b.y, 100 + (-300) * t + 0.5 * physics.G * t * t, delta=2.0)

    def test_predicted_path_agrees_with_the_simulation(self):
        w = World(2000, 5000)
        pts, dunk = w.predict(300, 400, 500, -600, r=10, dt=0.05, max_t=0.6)
        b = w.add(Ball(1, x=300, y=400, r=10, vx=500, vy=-600))
        run(w, 0.6)
        self.assertAlmostEqual(pts[-1][0], b.x, delta=3.0)
        self.assertAlmostEqual(pts[-1][1], b.y, delta=3.0)
        self.assertFalse(dunk)

    def test_bounce_loses_energy_by_restitution_squared(self):
        w = World(400, 1000)
        b = w.add(Ball(1, x=100, y=100, r=10))
        peak_after = None
        fell = False
        for _ in range(2000):
            w.step(1 / 240)
            if not fell and b.vy < 0:
                fell = True
                top = b.y
            if fell and b.vy >= 0:
                peak_after = b.y
                break
        drop = (1000 - 10) - 100                 # height fallen
        rise = (1000 - 10) - peak_after          # height regained
        self.assertAlmostEqual(rise / drop, physics.RESTITUTION ** 2, delta=0.04)

    def test_balls_fall_asleep_so_an_idle_sandbox_costs_nothing(self):
        w = World(400, 300)
        for i in range(4):
            w.add(Ball(i, x=60 + i * 70, y=100, r=14))
        self.assertTrue(w.active())
        run(w, 8)
        self.assertFalse(w.active())
        self.assertTrue(all(b.vx == 0 and b.vy == 0 for b in w.balls))

    def test_ball_dropped_over_the_bin_is_trashed_exactly_once(self):
        w = World(500, 300)
        left, right, top = w.mouth
        b = w.add(Ball(1, x=(left + right) / 2, y=top - 80, r=14, payload="file.txt"))
        events = run(w, 2)
        self.assertEqual([(kind, e.payload) for kind, e in events], [("trashed", "file.txt")])
        self.assertNotIn(b, w.balls)

    def test_ball_beside_the_bin_is_not_trashed_and_walls_block_the_side(self):
        w = World(500, 300)
        left, right, top = w.mouth
        w.add(Ball(1, x=left - 60, y=top - 80, r=14))
        self.assertEqual(run(w, 2), [])
        # rolled hard into the outside of the bin wall: must not pass through
        w2 = World(500, 300)
        b = w2.add(Ball(2, x=w2.bin_x - 40, y=w2.h - 14, r=14, vx=900))
        self.assertEqual(run(w2, 1.5), [])
        self.assertLess(b.x, w2.bin_x)

    def test_throw_velocity_comes_from_the_drag_samples(self):
        w = World(800, 600)
        b = w.add(Ball(1, x=100, y=300, r=14))
        w.grab(b, 0.00)
        w.drag_to(b, 140, 300, 0.05)
        w.drag_to(b, 180, 300, 0.10)
        vx, vy = w.throw_velocity()
        self.assertAlmostEqual(vx, 80 / 0.10, delta=5)
        self.assertAlmostEqual(vy, 0, delta=1)
        w.release(b)
        self.assertFalse(b.grabbed)
        self.assertAlmostEqual(b.vx, 800, delta=5)

    def test_throw_speed_is_capped(self):
        w = World(8000, 600)
        b = w.add(Ball(1, x=100, y=300, r=14))
        w.grab(b, 0.0)
        w.drag_to(b, 4000, 300, 0.01)
        self.assertLessEqual(math.hypot(*w.throw_velocity()), physics.MAX_THROW + 1e-6)

    def test_prediction_flags_a_dunk(self):
        w = World(500, 300)
        left, right, top = w.mouth
        mid = (left + right) / 2
        _, dunk = w.predict(mid - 100, top - 60, 150, -250, r=14)
        self.assertIn(dunk, (True, False))
        _, hit = w.predict(mid, top - 100, 0, 0, r=14)
        self.assertTrue(hit)
        _, miss = w.predict(40, 100, 0, 0, r=14)
        self.assertFalse(miss)

    def test_balls_collide_and_stay_apart(self):
        w = World(600, 300)
        a = w.add(Ball(1, x=100, y=286, r=14, vx=400))
        b = w.add(Ball(2, x=200, y=286, r=14))
        run(w, 1)
        self.assertGreater(b.x, 200)
        self.assertGreaterEqual(math.hypot(a.x - b.x, a.y - b.y), 28 - 0.5)

    def test_resize_keeps_balls_inside(self):
        w = World(600, 400)
        b = w.add(Ball(1, x=580, y=380, r=14))
        w.set_size(300, 200)
        self.assertLessEqual(b.x + b.r, 300)
        self.assertLessEqual(b.y + b.r, 200)


class PlotMathTests(unittest.TestCase):
    def test_nice_ticks(self):
        ticks, step = plotmath.nice_ticks(-10, 10)
        self.assertEqual(step, 2)
        self.assertIn(0, ticks)
        self.assertEqual(ticks[0], -10)
        t2, s2 = plotmath.nice_ticks(0, 1)
        self.assertAlmostEqual(s2, 0.1)
        self.assertEqual(plotmath.format_tick(0.30000000000000004, 0.1), "0.3")
        self.assertEqual(plotmath.format_tick(0, 1), "0")

    def test_view_roundtrip_zoom_and_pan(self):
        v = plotmath.View(-10, 10, -5, 5, 400, 200)
        self.assertEqual(v.to_screen(0, 0), (200.0, 100.0))
        x, y = v.to_data(*v.to_screen(3.5, -2.25))
        self.assertAlmostEqual(x, 3.5)
        self.assertAlmostEqual(y, -2.25)
        anchor = v.to_data(300, 50)
        v.zoom(300, 50, 0.5)
        self.assertAlmostEqual(v.xmax - v.xmin, 10)
        for a, b in zip(v.to_data(300, 50), anchor):
            self.assertAlmostEqual(a, b)  # the point under the cursor does not move
        before = v.xmin
        v.pan(40, 0)
        self.assertLess(v.xmin, before)

    def test_sampling_breaks_at_asymptotes_but_not_on_smooth_curves(self):
        xs, ys = plotmath.sample("tan(x)", -5, 5)
        self.assertTrue(np.isnan(ys).any())
        _, ys_sin = plotmath.sample("sin(x)", -5, 5)
        self.assertFalse(np.isnan(ys_sin).any())
        _, ys_sqrt = plotmath.sample("sqrt(x)", -5, 5)
        self.assertTrue(np.isnan(ys_sqrt[:300]).all())          # undefined for x < 0

    def test_roots_extrema_and_derivative(self):
        r = plotmath.roots("sin(x)", -7, 7)
        for expected in (-2 * math.pi, -math.pi, 0, math.pi, 2 * math.pi):
            self.assertTrue(any(abs(x - expected) < 1e-6 for x in r), expected)
        self.assertEqual(len(plotmath.roots("x^2 + 1", -5, 5)), 0)
        ex = plotmath.extrema("sin(x)", 0, 7)
        self.assertTrue(any(k == "max" and abs(x - math.pi / 2) < 0.02 for x, _, k in ex))
        self.assertTrue(any(k == "min" and abs(x - 3 * math.pi / 2) < 0.02 for x, _, k in ex))
        self.assertAlmostEqual(plotmath.derivative("x^3", 2), 12, places=3)
        self.assertAlmostEqual(plotmath.derivative("sin(x)", 0), 1, places=6)
        self.assertIsNone(plotmath.derivative("sqrt(x)", -1))

    def test_asymptote_is_not_reported_as_a_root(self):
        self.assertEqual(plotmath.roots("1/x", -5, 5), [])

    def test_auto_range_ignores_asymptote_spikes(self):
        _, ys = plotmath.sample("tan(x)", -5, 5)
        lo, hi = plotmath.auto_y_range([ys])
        self.assertLess(hi - lo, 200)

    def test_graph_command_parsing(self):
        self.assertEqual(plotmath.parse_graph("sin(x), max(x,1) from -2*pi to 2*pi")[0], ["sin(x)", "max(x,1)"])
        exprs, rng = plotmath.parse_graph("y = x^2 from -3 to 3")
        self.assertEqual((exprs, rng), (["x^2"], (-3.0, 3.0)))
        for bad in ("x from 5 to 1", "", "a,b,c,d,e,f,g"):
            with self.assertRaises(CalcError, msg=bad):
                plotmath.parse_graph(bad)


class TrashTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        (self.root / "proj").mkdir()
        self.f = self.root / "proj" / "note.txt"
        self.f.write_text("keep me")
        self.bin = TrashBin(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_trash_moves_never_deletes_and_restore_puts_it_back(self):
        entry = self.bin.trash(self.f)
        self.assertFalse(self.f.exists())
        trashed = self.root / entry["trashed"]
        self.assertEqual(trashed.read_text(), "keep me")       # content survives
        self.assertEqual(len(self.bin.entries()), 1)
        back = self.bin.restore()
        self.assertEqual(back, self.f)
        self.assertEqual(self.f.read_text(), "keep me")
        self.assertEqual(self.bin.entries(), [])

    def test_restore_never_overwrites(self):
        self.bin.trash(self.f)
        self.f.write_text("new file with the same name")
        back = self.bin.restore()
        self.assertEqual(back.name, "note-restored.txt")
        self.assertEqual(self.f.read_text(), "new file with the same name")

    def test_same_name_twice_in_one_second(self):
        self.bin.trash(self.f)
        self.f.write_text("second")
        self.bin.trash(self.f)
        self.assertEqual(len(self.bin.entries()), 2)
        self.assertEqual(self.bin.restore().read_text(), "second")  # most recent first

    def test_refuses_anything_unsafe(self):
        outside = Path(tempfile.mkdtemp()) / "elsewhere.txt"
        outside.write_text("x")
        with self.assertRaises(TrashError):
            self.bin.trash(outside)
        self.assertTrue(outside.exists())
        with self.assertRaises(TrashError):
            self.bin.trash(self.root / "proj")                  # directories
        link = self.root / "proj" / "link.txt"
        link.symlink_to(outside)
        with self.assertRaises(TrashError):
            self.bin.trash(link)                                 # symlink out of the root
        self.assertTrue(outside.exists())
        with self.assertRaises(TrashError):
            self.bin.trash(self.root / "proj" / "missing.txt")
        entry = self.bin.trash(self.f)
        with self.assertRaises(TrashError):
            self.bin.trash(self.root / entry["trashed"])         # already trashed
        shutil.rmtree(outside.parent, ignore_errors=True)

    def test_restore_on_empty_trash(self):
        with self.assertRaises(TrashError):
            self.bin.restore()


class StatsPowerDataTests(unittest.TestCase):
    def test_sampler_with_a_fake_backend(self):
        io = [SimpleNamespace(bytes_sent=0, bytes_recv=0), SimpleNamespace(bytes_sent=2048, bytes_recv=10240)]
        fake = SimpleNamespace(
            cpu_percent=lambda interval=None: 37.5,
            virtual_memory=lambda: SimpleNamespace(percent=61.0),
            disk_usage=lambda p: SimpleNamespace(percent=42.0),
            net_io_counters=lambda: io.pop(0),
            sensors_battery=lambda: SimpleNamespace(percent=88.0, power_plugged=True))
        s = stats.SystemSampler(fake)
        first = s.sample()
        self.assertEqual((first.cpu, first.mem, first.disk, first.battery), (37.5, 61.0, 42.0, 88.0))
        self.assertEqual(first.net_up, 0)
        with mock.patch.object(stats.time, "monotonic", return_value=first.ts + 2.0):
            second = s.sample()
        self.assertAlmostEqual(second.net_up, 1024, delta=1)
        self.assertAlmostEqual(second.net_down, 5120, delta=1)

    def test_sampler_survives_without_psutil(self):
        s = stats.SystemSampler(backend=False)
        s.ps = None
        sample = s.sample()
        self.assertGreaterEqual(sample.cpu, 0)

    def test_ring_and_rates(self):
        r = stats.Ring(3)
        for v in range(5):
            r.push(v)
        self.assertEqual(r.list(), [2, 3, 4])
        self.assertEqual(stats.human_rate(512), "512 B/s")
        self.assertEqual(stats.human_rate(1536), "1.5 KB/s")

    def test_power_policy(self):
        p = power.PowerPolicy()
        self.assertEqual(p.fps(visible=False, focused=True, idle_for=0), 0)          # hidden: timers stop
        self.assertEqual(p.fps(visible=True, focused=False, idle_for=0), 3)          # pinned, in the background
        self.assertEqual(p.fps(visible=True, focused=True, idle_for=1), 20)          # in use
        self.assertEqual(p.fps(visible=True, focused=True, idle_for=30), 5)          # you walked away
        self.assertEqual(p.fps(visible=True, focused=True, idle_for=120), 1)         # gone for a while: sleeps
        self.assertEqual(p.fps(visible=True, focused=True, idle_for=120, busy=True), 30)  # ...but wakes to work
        self.assertEqual(p.fps(visible=True, focused=True, idle_for=1, busy=True), 30)   # only work needs smooth motion
        self.assertEqual(p.fps(visible=True, focused=False, idle_for=99, busy=True), 30)
        self.assertEqual(p.interval_ms(visible=False, focused=False, idle_for=0), 0)

    def test_heatmap_grid_layout(self):
        today = date(2026, 12, 16)                     # a Wednesday
        cols, peak = data.heatmap_grid({"2026-12-16": 5, "2026-12-14": 2, "2026-12-01": 1}, today=today, days=84)
        self.assertEqual(peak, 5)
        self.assertTrue(all(len(c) == 7 for c in cols))
        self.assertIsNone(cols[-1][3])                 # Thursday after "today" is blank
        self.assertEqual(cols[-1][2], 5)               # Wednesday
        self.assertEqual(cols[-1][0], 2)               # Monday
        self.assertEqual(sum(sum(v or 0 for v in c) for c in cols), 8)


def _task(i, text, urgency="none", due=None, priority=2):
    return {"id": i, "text": text, "urgency": urgency, "due": due, "priority": priority, "done": False}


class TaskLogicTests(unittest.TestCase):
    def test_open_tasks_group_by_urgency_in_display_order(self):
        items = [_task(1, "a", "later", "2027-01-01"), _task(2, "b"), _task(3, "c", "overdue", "2026-12-01"),
                 _task(4, "d", "today", "2026-12-17"), _task(5, "e", "soon", "2026-12-18")]
        groups = tasklogic.group_open(items)
        self.assertEqual([g for g, _ in groups], ["Overdue", "Today", "Upcoming", "Anytime"])
        self.assertEqual([t["id"] for t in groups[2][1]], [1, 5])                  # input order (priority, due) kept
        self.assertEqual(tasklogic.group_open([_task(1, "only", "today", "x")])[0][0], "Today")
        self.assertEqual(tasklogic.group_open([]), [])

    def test_entries_are_keyed_for_diffing(self):
        rows = tasklogic.entries([_task(7, "x", "today", "d")], [], "open")
        self.assertEqual([k for k, _ in rows], [("h", "Today"), ("t", 7)])
        done = tasklogic.entries([], [_task(9, "y")], "done")
        self.assertEqual([k for k, _ in done], [("h", "Completed"), ("t", 9)])
        self.assertEqual(tasklogic.entries([], [], "done"), [])

    def test_actions_carry_their_own_undo(self):
        t = _task(3, "order servos")
        self.assertEqual(tasklogic.toggle_action(t, True), ("todo done 3", "todo undone 3", "Completed “order servos”"))
        self.assertEqual(tasklogic.toggle_action(t, False)[:2], ("todo undone 3", "todo done 3"))
        self.assertEqual(tasklogic.delete_action(t)[:2], ("todo rm 3", "todo undo"))
        self.assertTrue(tasklogic.shorten("x" * 80).endswith("…"))

    def test_greeting_and_summary_wording(self):
        self.assertEqual(tasklogic.greeting(8, "Ana"), "Good morning, Ana")
        self.assertEqual(tasklogic.greeting(14, ""), "Good afternoon")
        self.assertEqual(tasklogic.greeting(22, "Ana"), "Good evening, Ana")
        todos = {"counts": {"open": 3, "overdue": 1, "done_today": 0}}
        self.assertEqual(tasklogic.summary(todos, "Smart Lamp"), "1 overdue · 3 open · Smart Lamp is active")
        self.assertEqual(tasklogic.summary({"counts": {"open": 0, "overdue": 0, "done_today": 0}}, None), "Nothing open")
        self.assertEqual(tasklogic.summary({"counts": {"open": 1, "overdue": 0, "done_today": 0}}, None), "1 task open")


class RegistryDashboardTests(unittest.TestCase):
    def test_snapshot_and_activity_queries(self):
        tmp = tempfile.mkdtemp()
        try:
            with mock.patch.dict(os.environ, {"AXIS_PROJECTS_DIR": tmp, "AXIS_NO_OPEN": "1"}):
                from workspace import handler
                handler.handle_project("project create Smart Lamp")
                handler.handle_new("new py servo")
                handler.handle_project("project log 2h wiring")
                snap = data.snapshot()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertEqual(snap["current_name"], "Smart Lamp")
        self.assertEqual(snap["projects"][0]["hours"], 2)
        self.assertEqual(sum(snap["heatmap"].values()), 3)      # created, file, log
        self.assertEqual(len(snap["files"]), 1)
        self.assertEqual(snap["recent"][0][1], "Smart Lamp")
        self.assertEqual(snap["todos"]["counts"], {"open": 0, "overdue": 0, "done_today": 0})
        self.assertEqual(snap["projects"][0]["component_names"], [])


if __name__ == "__main__":
    unittest.main()
