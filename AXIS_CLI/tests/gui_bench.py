"""Measures AXIS GUI cost per state. Run:  QT_QPA_PLATFORM=offscreen python3 tests/gui_bench.py
CPU% = process CPU seconds / wall seconds, on one core. Offscreen has no GPU compositor, so real
desktops pay a little extra for compositing; this measures AXIS's own (Python + Qt painting) cost."""
import os, sys, tempfile, time
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
tmp = tempfile.mkdtemp()
os.environ.update({"AXIS_PROJECTS_DIR": tmp + "/p", "AXIS_NLU_DB": tmp + "/n.db", "AXIS_NO_OPEN": "1"})
import psutil
from PySide6.QtCore import QRect, QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
app = QApplication([])
import core.parser  # noqa
import core.logger
mock.patch.object(core.logger, "log_event", lambda *a, **k: None).start()
from gui.backend import Backend
from gui.window import MainWindow

backend = Backend()
win = MainWindow(backend, QSettings(tmp + "/s.ini", QSettings.IniFormat), tray=False)
win.set_mode("dashboard", animate=False); win.setGeometry(QRect(0, 0, 1320, 820)); win.show()
for cmd in ("project create Smart Lamp", "new py a", "new py b", "new md c", "new pdf"):
    win.submit(cmd)
    while backend.busy: QTest.qWait(10)
QTest.qWait(1500)
proc = psutil.Process()

def measure(label, seconds=4.0, focused=True, idle=False, visible=True, mode="dashboard", away=20):
    win.set_mode(mode, animate=False)
    if mode == "dashboard": win.setGeometry(QRect(0, 0, 1320, 820))
    (win.show if visible else win.hide)()
    win.isActiveWindow = lambda: focused
    win._last_input = time.monotonic() - (away if idle else 0)
    win._apply_power()
    end0 = time.monotonic() + 0.5
    while time.monotonic() < end0: QTest.qWait(20)
    c0, t0 = time.process_time(), time.monotonic()
    frames_before = win.orb.t
    while time.monotonic() - t0 < seconds:
        QTest.qWait(20)
        if not idle: win._last_input = time.monotonic()
    cpu = (time.process_time() - c0) / (time.monotonic() - t0) * 100
    fps = 0 if not win.anim.isActive() else round(1000 / win.anim.interval())
    print(f"{label:<44} {fps:>3} fps   CPU {cpu:5.1f}%   active timers: anim={win.anim.isActive()} stats={win.stats_timer.isActive()}")
    return cpu

print(f"memory after startup: {proc.memory_info().rss / 1e6:.0f} MB RSS\n")
measure("dashboard, in use (focused)")
measure("dashboard, you stepped away (20 s)", idle=True)
measure("dashboard, gone for over a minute", idle=True, away=120)
measure("dashboard visible, another app focused", focused=False, idle=True)
measure("compact bar, in use", mode="compact")
measure("compact bar, stepped away (20 s)", mode="compact", idle=True)
measure("compact bar, gone for over a minute", mode="compact", idle=True, away=120)
measure("hidden to tray", visible=False, idle=True)

# cost of one frame
win.set_mode("dashboard", animate=False); win.setGeometry(QRect(0, 0, 1320, 820)); win.show(); QTest.qWait(200)
t = time.perf_counter()
for _ in range(60): win.orb.tick(1/30); win.inputbar.orb.tick(1/30); app.processEvents()
print(f"\nper animation frame (tick + repaint of both orbs): {(time.perf_counter()-t)/60*1000:.2f} ms")
t = time.perf_counter()
for _ in range(20): win.grab()
print(f"full-window repaint (worst case, every panel):      {(time.perf_counter()-t)/20*1000:.1f} ms")
print(f"memory at end: {proc.memory_info().rss / 1e6:.0f} MB RSS")
backend.shutdown()
