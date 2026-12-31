"""2D rigid-ball physics for the sandbox panel (pure Python, no Qt).

Explicit, unit-testable maths:
    projectile:   x(t) = x0 + vx t          y(t) = y0 + vy t + g t^2 / 2     (y grows downward)
    integration:  semi-implicit Euler in fixed 1/240 s substeps
    bounce:       v_n' = -e v_n  (restitution e), tangential velocity damped by floor friction
    ball-ball:    equal masses, impulse along the contact normal
Balls fall asleep when slow, so an idle sandbox costs zero CPU.
"""
import math
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

G = 1500.0            # px / s^2
RESTITUTION = 0.55    # ball-ball and floor
WALL_RESTITUTION = 0.5
FLOOR_FRICTION = 2.2  # 1/s, exponential decay of vx while touching the floor
REST_SPEED = 14.0     # px/s below which a ball may sleep
SLEEP_AFTER = 0.35    # s of being slow before sleeping
MAX_THROW = 2600.0    # px/s
SUBSTEP = 1.0 / 240.0
SINK_TIME = 0.28      # s for the 'swallowed by the bin' animation
VELOCITY_WINDOW = 0.10


@dataclass
class Ball:
    id: int
    x: float
    y: float
    r: float
    label: str = ""
    payload: Any = None
    vx: float = 0.0
    vy: float = 0.0
    grabbed: bool = False
    awake: bool = True
    still: float = 0.0
    state: str = "free"   # free | sinking | gone
    sink: float = 0.0     # 0..1 while sinking


class World:
    def __init__(self, width, height, bin_w=78.0, bin_h=84.0, wall=6.0, gravity=G):
        self.g = gravity
        self.wall = wall
        self.bin_w, self.bin_h = bin_w, bin_h
        self.balls: List[Ball] = []
        self._samples: List[Tuple[float, float, float]] = []
        self.set_size(width, height)

    # ------------------------------------------------------------------ geometry
    def set_size(self, width, height):
        self.w, self.h = float(width), float(height)
        self.bin_x = self.w - self.bin_w - 14.0
        self.bin_y = self.h - self.bin_h
        for b in self.balls:
            b.x = min(max(b.x, b.r), self.w - b.r)
            b.y = min(max(b.y, b.r), self.h - b.r)
            b.awake = True

    @property
    def mouth(self):
        """(x_left, x_right, y_top) of the bin's opening (interior span between its walls)."""
        return self.bin_x + self.wall, self.bin_x + self.bin_w - self.wall, self.bin_y

    def _wall_rects(self):
        by = self.bin_y
        return ((self.bin_x, by, self.bin_x + self.wall, self.h),
                (self.bin_x + self.bin_w - self.wall, by, self.bin_x + self.bin_w, self.h))

    # --------------------------------------------------------------------- state
    def add(self, ball):
        self.balls.append(ball)
        return ball

    def remove(self, ball):
        if ball in self.balls:
            self.balls.remove(ball)
        self._wake_all()

    def _wake_all(self):
        for b in self.balls:
            if b.state == "free":
                b.awake, b.still = True, 0.0

    def active(self):
        return any(b.grabbed or b.awake or b.state == "sinking" for b in self.balls)

    # ------------------------------------------------------------------ throwing
    def grab(self, ball, t):
        ball.grabbed, ball.vx, ball.vy, ball.awake = True, 0.0, 0.0, True
        self._samples = [(t, ball.x, ball.y)]
        self._wake_all()

    def drag_to(self, ball, x, y, t):
        ball.x = min(max(x, ball.r), self.w - ball.r)
        ball.y = min(max(y, ball.r), self.h - ball.r)
        self._samples.append((t, ball.x, ball.y))
        self._samples = [s for s in self._samples if t - s[0] <= VELOCITY_WINDOW]

    def throw_velocity(self):
        """Velocity the ball would have if released now (px/s), from the recent drag samples."""
        if len(self._samples) < 2:
            return 0.0, 0.0
        t0, x0, y0 = self._samples[0]
        t1, x1, y1 = self._samples[-1]
        dt = t1 - t0
        if dt < 0.004:
            return 0.0, 0.0
        vx, vy = (x1 - x0) / dt, (y1 - y0) / dt
        speed = math.hypot(vx, vy)
        if speed > MAX_THROW:
            vx, vy = vx * MAX_THROW / speed, vy * MAX_THROW / speed
        return vx, vy

    def release(self, ball):
        ball.vx, ball.vy = self.throw_velocity()
        ball.grabbed, ball.awake, ball.still = False, True, 0.0
        self._samples = []

    # ---------------------------------------------------------------- prediction
    def predict(self, x, y, vx, vy, r=14.0, dt=0.02, max_t=3.0):
        """Analytic projectile path (no bounces) until it lands/leaves. -> (points, will_dunk)."""
        left, right, top = self.mouth
        pts, dunk, t = [(x, y)], False, 0.0
        while t < max_t:
            t += dt
            px, py = x + vx * t, y + vy * t + 0.5 * self.g * t * t
            if px < r or px > self.w - r or py > self.h - r:
                pts.append((min(max(px, r), self.w - r), min(py, self.h - r)))
                break
            pts.append((px, py))
            if left < px < right and py >= top:
                dunk = True
                break
        return pts, dunk

    # --------------------------------------------------------------- simulation
    def step(self, dt):
        """Advance dt seconds. Returns events: [('trashed', ball), ...]"""
        events = []
        n = max(1, int(math.ceil(dt / SUBSTEP)))
        h = dt / n
        for _ in range(n):
            self._substep(h, events)
        for b in self.balls:
            if b.state == "free" and b.awake and not b.grabbed:
                if math.hypot(b.vx, b.vy) < REST_SPEED and self._supported(b):
                    b.still += dt
                    if b.still >= SLEEP_AFTER:
                        b.vx = b.vy = 0.0
                        b.awake = False
                else:
                    b.still = 0.0
        return events

    def _supported(self, b):
        if b.y + b.r >= self.h - 1.0:
            return True
        return any(o is not b and o.state == "free" and math.hypot(o.x - b.x, o.y - b.y) <= o.r + b.r + 1.5
                   and o.y > b.y for o in self.balls)

    def _substep(self, h, events):
        for b in self.balls:
            if b.state == "sinking":
                b.sink += h / SINK_TIME
                if b.sink >= 1.0:
                    b.state = "gone"
                    events.append(("trashed", b))
                continue
            if b.state != "free" or b.grabbed or not b.awake:
                continue
            b.vy += self.g * h
            b.x += b.vx * h
            b.y += b.vy * h
            self._collide_bounds(b, h)
            self._collide_bin(b)
        for i, a in enumerate(self.balls):
            if a.state != "free":
                continue
            for c in self.balls[i + 1:]:
                if c.state == "free":
                    self._collide_balls(a, c)
        left, right, top = self.mouth
        for b in self.balls:  # a released ball inside the bin's mouth gets swallowed
            if b.state == "free" and not b.grabbed and left < b.x < right and b.y >= top + b.r * 0.2:
                b.state, b.vx, b.vy, b.sink = "sinking", 0.0, 0.0, 0.0
                self._wake_all()
        self.balls = [b for b in self.balls if b.state != "gone"]

    def _collide_bounds(self, b, h):
        if b.y + b.r > self.h:
            b.y = self.h - b.r
            if b.vy > 0:
                b.vy = -b.vy * RESTITUTION if b.vy > 40 else 0.0
            b.vx *= max(0.0, 1.0 - FLOOR_FRICTION * h)
        if b.y - b.r < 0:
            b.y, b.vy = b.r, abs(b.vy) * WALL_RESTITUTION
        if b.x - b.r < 0:
            b.x, b.vx = b.r, abs(b.vx) * WALL_RESTITUTION
        elif b.x + b.r > self.w:
            b.x, b.vx = self.w - b.r, -abs(b.vx) * WALL_RESTITUTION

    def _collide_bin(self, b):
        for x0, y0, x1, y1 in self._wall_rects():
            cx, cy = min(max(b.x, x0), x1), min(max(b.y, y0), y1)
            dx, dy = b.x - cx, b.y - cy
            d2 = dx * dx + dy * dy
            if d2 >= b.r * b.r:
                continue
            if d2 == 0:  # centre inside the wall: push out sideways
                dx, dy, d = (-1.0 if b.x < (x0 + x1) / 2 else 1.0), 0.0, 0.0
            else:
                d = math.sqrt(d2)
                dx, dy = dx / d, dy / d
            b.x, b.y = cx + dx * b.r, cy + dy * b.r
            vn = b.vx * dx + b.vy * dy
            if vn < 0:
                b.vx -= (1 + WALL_RESTITUTION) * vn * dx
                b.vy -= (1 + WALL_RESTITUTION) * vn * dy

    @staticmethod
    def _collide_balls(a, c):
        dx, dy = c.x - a.x, c.y - a.y
        dist = math.hypot(dx, dy)
        min_d = a.r + c.r
        if dist >= min_d or dist == 0:
            return
        nx, ny = dx / dist, dy / dist
        overlap = (min_d - dist) / 2
        for ball, sgn in ((a, -1), (c, 1)):
            if not ball.grabbed:
                ball.x += sgn * nx * overlap
                ball.y += sgn * ny * overlap
        rel = (c.vx - a.vx) * nx + (c.vy - a.vy) * ny
        if rel < 0:
            j = -(1 + RESTITUTION) * rel / 2
            if not a.grabbed:
                a.vx -= j * nx
                a.vy -= j * ny
            if not c.grabbed:
                c.vx += j * nx
                c.vy += j * ny
        a.awake = c.awake = True
        a.still = c.still = 0.0
