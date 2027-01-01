"""Measures AXIS GUI cost per state. Run:  QT_QPA_PLATFORM=offscreen python3 tests/gui_bench.py
CPU% = process CPU seconds / wall seconds on one core. Offscreen has no GPU compositor, so a real desktop
pays a little extra for compositing; this measures AXIS's own (Python + Qt painting) cost."""
import os
import sys
import tempfile
import time
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
tmp = tempfile.mkdtemp()
os.environ.update({"AXIS_PROJECTS_DIR": tmp + "/p", "AXIS_NLU_DB": tmp + "/n.db", "AXIS_NO_OPEN": "1"})
import psutil
from PySide6.QtCore import QRect, QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

app = QApplication([])
import core.logger
import core.parser  # noqa
mock.patch.object(core.logger, "log_event", lambda *a, **k: None).start()
from gui.backend import Backend
from gui.window import MainWindow

backend = Backend()
win = MainWindow(backend, QSettings(tmp + "/s.ini", QSettings.IniFormat), tray=False, user_name="Bench")
win.set_mode("full", animate=False)
win.setGeometry(QRect(0, 0, 1240, 800))
win.show()
for cmd in ("project create Smart Lamp", "new py a", "new md b", "todo one !high due today", "todo two", "todo three"):
    win.submit(cmd, silent=True)
    while backend.busy:
        QTest.qWait(10)
QTest.qWait(2200)                                   # let the intro animations finish
proc = psutil.Process()


def measure(label, seconds=4.0, focused=True, away=0, visible=True, mode="full", view="home", busy=False):
    win.set_mode(mode, animate=False)
    if mode == "full":
        win.setGeometry(QRect(0, 0, 1240, 800))
        win.go(view, animate=False)
    (win.show if visible else win.hide)()
    win.isActiveWindow = lambda: focused
    win._last_input = time.monotonic() - away
    if busy:
        win.pill.set_busy(True)
        win.logo.set_busy(True)
    win._apply_power()
    t_end = time.monotonic() + 0.6
    while time.monotonic() < t_end:
        QTest.qWait(20)
    c0, t0 = time.process_time(), time.monotonic()
    while time.monotonic() - t0 < seconds:
        QTest.qWait(20)
        if away == 0:
            win._last_input = time.monotonic()
    cpu = (time.process_time() - c0) / (time.monotonic() - t0) * 100
    fps = round(1000 / win.anim.interval()) if win.anim.isActive() else 0
    print(f"{label:<46} {fps:>3} fps   CPU {cpu:5.1f}%")
    if busy:
        win.pill.set_busy(False)
        win.logo.set_busy(False)


print(f"memory after startup: {proc.memory_info().rss / 1e6:.0f} MB RSS\n")
measure("Home, in use")
measure("Home, AXIS working (orb + light on axes)", busy=True)
measure("Home, stepped away (20 s)", away=20)
measure("Home, gone for over a minute", away=120)
measure("Home, another app focused", focused=False, away=20)
measure("System view, in use (live stats at 1 Hz)", view="system")
measure("Compact bar, in use", mode="compact")
measure("Compact bar, stepped away", mode="compact", away=20)
measure("Hidden to the tray", visible=False, away=20)

win.set_mode("full", animate=False)
win.setGeometry(QRect(0, 0, 1240, 800))
win.go("home", animate=False)
win.show()
QTest.qWait(300)
t = time.perf_counter()
for _ in range(60):
    win.pill.tick(1 / 30)
    app.processEvents()
print(f"\nper animation frame (orb tick + repaint): {(time.perf_counter() - t) / 60 * 1000:.2f} ms")
t = time.perf_counter()
for _ in range(20):
    win.grab()
print(f"full-window repaint (worst case):         {(time.perf_counter() - t) / 20 * 1000:.1f} ms")
print(f"memory at end: {proc.memory_info().rss / 1e6:.0f} MB RSS")
backend.shutdown()
