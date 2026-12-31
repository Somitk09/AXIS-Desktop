"""Frame-rate policy: how often the GUI may repaint animated things.

The point of an always-on assistant is that it costs ~nothing when you aren't looking:
  hidden                      0 fps  (every timer stopped)
  visible, another app focus  3 fps
  focused, you walked away    5 fps  (1 fps after a minute: the orb effectively sleeps)
  focused, in use            20 fps
  working on a command       30 fps  (the only state that needs smooth motion)
"""
from dataclasses import dataclass


@dataclass
class PowerPolicy:
    active_fps: int = 30      # busy
    use_fps: int = 20         # focused and recently used
    idle_fps: int = 5
    background_fps: int = 3
    sleep_fps: int = 1
    sleep_after: float = 60.0
    idle_after: float = 6.0   # seconds without input before a focused window drops to idle_fps

    def fps(self, visible, focused, idle_for, busy=False):
        if not visible:
            return 0
        if busy:
            return self.active_fps
        if not focused:
            return self.background_fps
        if idle_for >= self.sleep_after:
            return self.sleep_fps
        return self.use_fps if idle_for < self.idle_after else self.idle_fps

    def interval_ms(self, **kwargs):
        f = self.fps(**kwargs)
        return 0 if f == 0 else int(round(1000 / f))
