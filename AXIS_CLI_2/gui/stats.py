"""System statistics for the SYSTEM panel. psutil is optional (a minimal fallback keeps it alive)."""
import os
import time
from collections import deque
from dataclasses import dataclass
from typing import Optional

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None


class Ring:
    def __init__(self, size=90):
        self.values = deque(maxlen=size)

    def push(self, v):
        self.values.append(float(v))

    def list(self):
        return list(self.values)


@dataclass
class Sample:
    ts: float
    cpu: float
    mem: float
    disk: float
    net_up: float      # bytes/s
    net_down: float    # bytes/s
    battery: Optional[float] = None
    plugged: Optional[bool] = None


def human_rate(bytes_per_s):
    for unit in ("B/s", "KB/s", "MB/s", "GB/s"):
        if bytes_per_s < 1024 or unit == "GB/s":
            return f"{bytes_per_s:.0f} {unit}" if unit == "B/s" else f"{bytes_per_s:.1f} {unit}"
        bytes_per_s /= 1024


class SystemSampler:
    def __init__(self, backend=None):
        self.ps = backend if backend is not None else psutil
        self._last_net = None
        if self.ps:
            self.ps.cpu_percent(interval=None)  # prime the counter

    def sample(self):
        now = time.monotonic()
        if not self.ps:
            return self._fallback(now)
        cpu = float(self.ps.cpu_percent(interval=None))
        mem = float(self.ps.virtual_memory().percent)
        try:
            disk = float(self.ps.disk_usage(os.path.abspath(os.sep)).percent)
        except OSError:
            disk = 0.0
        up = down = 0.0
        try:
            io = self.ps.net_io_counters()
            if self._last_net:
                dt = max(now - self._last_net[0], 1e-3)
                up = max(0.0, (io.bytes_sent - self._last_net[1]) / dt)
                down = max(0.0, (io.bytes_recv - self._last_net[2]) / dt)
            self._last_net = (now, io.bytes_sent, io.bytes_recv)
        except Exception:
            pass
        battery = plugged = None
        try:
            b = self.ps.sensors_battery()
            if b is not None:
                battery, plugged = float(b.percent), bool(b.power_plugged)
        except Exception:
            pass
        return Sample(now, cpu, mem, disk, up, down, battery, plugged)

    @staticmethod
    def _fallback(now):
        try:
            cpu = min(100.0, os.getloadavg()[0] / (os.cpu_count() or 1) * 100)
        except (AttributeError, OSError):
            cpu = 0.0
        return Sample(now, cpu, 0.0, 0.0, 0.0, 0.0)
