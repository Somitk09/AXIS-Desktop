"""The plotter's mathematics (pure Python + numpy, no Qt)."""
import math
import re

import numpy as np

from mathtools.calc import CalcError, safe_eval

CLIP = 1e6
_RANGE = re.compile(r"^(.*?)\s+from\s+(.+?)\s+to\s+(.+)$", re.IGNORECASE)


# ------------------------------------------------------------------- ticks
def nice_step(span, target=8):
    """1-2-5 step so that about `target` ticks cover `span`."""
    if span <= 0 or not math.isfinite(span):
        return 1.0
    raw = span / target
    mag = 10 ** math.floor(math.log10(raw))
    # the nice step closest to the ideal one in log-space (rounding up would leave plots sparse)
    return min((m * mag for m in (1, 2, 5, 10)), key=lambda step: abs(math.log(raw / step)))


def nice_ticks(lo, hi, target=8):
    step = nice_step(hi - lo, target)
    first = math.ceil(lo / step - 1e-9)
    last = math.floor(hi / step + 1e-9)
    return [round(i * step, 12) for i in range(first, last + 1)], step


def format_tick(value, step):
    if value == 0:
        return "0"
    if abs(value) >= 1e5 or abs(value) < 1e-4:
        return f"{value:.1e}"
    decimals = max(0, -math.floor(math.log10(step) + 1e-9))
    text = f"{value:.{decimals}f}"
    return text.replace("-0", "-") if text in ("-0", "-0.0") else text


# -------------------------------------------------------------------- view
class View:
    def __init__(self, xmin=-10.0, xmax=10.0, ymin=-6.0, ymax=6.0, width=400, height=300):
        self.xmin, self.xmax, self.ymin, self.ymax = xmin, xmax, ymin, ymax
        self.w, self.h = width, height

    def to_screen(self, x, y):
        return ((x - self.xmin) / (self.xmax - self.xmin) * self.w,
                self.h - (y - self.ymin) / (self.ymax - self.ymin) * self.h)

    def to_data(self, px, py):
        return (self.xmin + px / self.w * (self.xmax - self.xmin),
                self.ymin + (self.h - py) / self.h * (self.ymax - self.ymin))

    def zoom(self, px, py, factor):
        """Zoom about a screen point; factor < 1 zooms in. The point stays fixed."""
        cx, cy = self.to_data(px, py)
        self.xmin, self.xmax = cx + (self.xmin - cx) * factor, cx + (self.xmax - cx) * factor
        self.ymin, self.ymax = cy + (self.ymin - cy) * factor, cy + (self.ymax - cy) * factor

    def pan(self, dpx, dpy):
        dx = dpx / self.w * (self.xmax - self.xmin)
        dy = dpy / self.h * (self.ymax - self.ymin)
        self.xmin, self.xmax = self.xmin - dx, self.xmax - dx
        self.ymin, self.ymax = self.ymin + dy, self.ymax + dy


# ---------------------------------------------------------------- sampling
def sample(expr, xmin, xmax, n=700):
    """-> (xs, ys) with NaN where undefined/huge and at asymptote jumps, so lines break there."""
    xs = np.linspace(xmin, xmax, n)
    with np.errstate(all="ignore"):
        ys = np.broadcast_to(np.asarray(safe_eval(expr, {"x": xs}, vectorized=True), dtype=float), xs.shape).copy()
    ys[~np.isfinite(ys) | (np.abs(ys) > CLIP)] = np.nan
    finite = ys[~np.isnan(ys)]
    if finite.size > 8:
        lo, hi = np.percentile(finite, [5, 95])
        central = max(hi - lo, 1e-9)
        dy = np.abs(np.diff(ys))
        flips = np.sign(ys[:-1]) != np.sign(ys[1:])
        with np.errstate(invalid="ignore"):
            jump = flips & (dy > central)
        ys[1:][jump] = np.nan
    return xs, ys


def auto_y_range(ys_list, pad=0.12):
    vals = np.concatenate([y[~np.isnan(y)] for y in ys_list if y.size] or [np.array([])])
    if vals.size == 0:
        return -1.0, 1.0
    lo, hi = np.percentile(vals, [2, 98])
    if hi - lo < 1e-9:
        lo, hi = lo - 1, hi + 1
    span = hi - lo
    return float(lo - span * pad), float(hi + span * pad)


def evaluate(expr, x):
    try:
        v = float(safe_eval(expr, {"x": x}))
        return v if math.isfinite(v) else None
    except (CalcError, ValueError, OverflowError, TypeError):
        return None


def derivative(expr, x, h=1e-5):
    """Central difference f'(x) ~ [f(x+h) - f(x-h)] / 2h."""
    a, b = evaluate(expr, x + h), evaluate(expr, x - h)
    return None if a is None or b is None else (a - b) / (2 * h)


def roots(expr, xmin, xmax, n=1200, limit=12):
    """Zero crossings by sign change, refined with 60 bisection steps."""
    xs, ys = sample(expr, xmin, xmax, n)
    found = []
    for i in range(len(xs) - 1):
        a, b = ys[i], ys[i + 1]
        if np.isnan(a) or np.isnan(b):
            continue
        if a == 0:
            found.append(float(xs[i]))
        elif a * b < 0:
            lo, hi = float(xs[i]), float(xs[i + 1])
            flo = evaluate(expr, lo)
            for _ in range(60):
                mid = (lo + hi) / 2
                fm = evaluate(expr, mid)
                if fm is None or flo is None:
                    break
                if flo * fm <= 0:
                    hi = mid
                else:
                    lo, flo = mid, fm
            found.append((lo + hi) / 2)
        if len(found) >= limit:
            break
    out = []
    for r in sorted(found):
        if not out or abs(r - out[-1]) > 1e-7:
            out.append(r)
    return out


def extrema(expr, xmin, xmax, n=1200, limit=10):
    """Local min/max where the numerical derivative changes sign. -> [(x, y, 'min'|'max')]"""
    xs, ys = sample(expr, xmin, xmax, n)
    out = []
    for i in range(1, len(xs) - 1):
        a, b, c = ys[i - 1], ys[i], ys[i + 1]
        if np.isnan(a) or np.isnan(b) or np.isnan(c):
            continue
        if (b > a and b >= c) or (b < a and b <= c):
            # parabolic interpolation through three samples for a sub-sample estimate
            denom = a - 2 * b + c
            shift = 0.5 * (a - c) / denom if denom else 0.0
            x0 = float(xs[i] + shift * (xs[1] - xs[0]))
            y0 = evaluate(expr, x0)
            if y0 is not None:
                out.append((x0, y0, "max" if b > a else "min"))
        if len(out) >= limit:
            break
    return out


# ----------------------------------------------------------------- commands
def split_top_level(text):
    parts, depth, cur = [], 0, []
    for ch in text:
        depth += (ch == "(") - (ch == ")")
        if ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur).strip())
    return [p for p in parts if p]


def parse_graph(text):
    """'sin(x), x^2 from -5 to 5' -> (['sin(x)', 'x^2'], (-5.0, 5.0) | None). Raises CalcError."""
    rng = None
    m = _RANGE.match(text.strip())
    if m:
        text = m.group(1)
        rng = (float(safe_eval(m.group(2))), float(safe_eval(m.group(3))))
        if not rng[0] < rng[1]:
            raise CalcError("range start must be less than range end")
    exprs = [re.sub(r"^\s*(y|f\(x\))\s*=\s*", "", p, flags=re.IGNORECASE) for p in split_top_level(text)]
    if not exprs:
        raise CalcError("give me something to graph")
    if len(exprs) > 6:
        raise CalcError("at most 6 functions")
    return exprs, rng
