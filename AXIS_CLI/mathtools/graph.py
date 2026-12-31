"""Graphing for AXIS: function plots and quick data charts -> PNG files.

Syntax handled by the command handler:
    graph sin(x), x^2 from -10 to 10
    plot 3 1 4 1 5 9        (line chart of values)
    bar 5 3 8               (bar chart of values)
"""
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from mathtools.calc import CalcError, safe_eval

PROJECT_ROOT = str(Path(__file__).resolve().parents[1])
GRAPH_DIR = os.environ.get("AXIS_GRAPH_DIR", str(Path(PROJECT_ROOT) / ".axis_state" / "graphs"))

NUM_POINTS = 1000
MAX_SERIES = 6
CLIP = 1e6  # values beyond this are treated as asymptotes and broken out of the line

_RANGE = re.compile(r"^(.*?)\s+from\s+(.+?)\s+to\s+(.+)$", re.IGNORECASE)


def _plt():
    try:
        import matplotlib
        matplotlib.use("Agg")  # headless-safe; we save to disk and open the file
        import matplotlib.pyplot as plt
        return plt
    except ImportError:
        raise CalcError("matplotlib isn't installed (pip install matplotlib)")


def _split_top_level(text):
    """Split on commas that aren't inside parentheses."""
    parts, depth, cur = [], 0, []
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur).strip())
    return [p for p in parts if p]


def _new_path(prefix):
    os.makedirs(GRAPH_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = os.path.join(GRAPH_DIR, f"{prefix}-{stamp}.png")
    n = 1
    while os.path.exists(path):  # two graphs in the same second
        path = os.path.join(GRAPH_DIR, f"{prefix}-{stamp}-{n}.png")
        n += 1
    return path


def open_file(path):
    """Open a file with the OS default viewer. Skipped if AXIS_NO_OPEN is set."""
    if os.environ.get("AXIS_NO_OPEN"):
        return False
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", path], check=False)
        elif sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        else:
            subprocess.run(["xdg-open", path], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def _finish(fig, path):
    fig.savefig(path, dpi=150, bbox_inches="tight")
    _plt().close(fig)
    opened = open_file(path)
    return f"Saved {os.path.relpath(path, PROJECT_ROOT)}" + (" (opened)" if opened else "")


def graph_functions(text):
    import numpy as np
    plt = _plt()

    lo, hi = -10.0, 10.0
    m = _RANGE.match(text.strip())
    if m:
        text = m.group(1)
        lo = float(safe_eval(m.group(2)))
        hi = float(safe_eval(m.group(3)))
    if not lo < hi:
        raise CalcError("range start must be less than range end")

    exprs = []
    for part in _split_top_level(text):
        part = re.sub(r"^\s*(y|f\(x\))\s*=\s*", "", part, flags=re.IGNORECASE)
        exprs.append(part)
    if not exprs:
        raise CalcError("give me something to graph, e.g. graph sin(x)")
    if len(exprs) > MAX_SERIES:
        raise CalcError(f"at most {MAX_SERIES} functions per graph")

    x = np.linspace(lo, hi, NUM_POINTS)
    fig, ax = plt.subplots(figsize=(8, 5))
    plotted = 0
    all_y = []
    with np.errstate(all="ignore"):
        for expr in exprs:
            y = safe_eval(expr, {"x": x}, vectorized=True)
            y = np.broadcast_to(np.asarray(y, dtype=float), x.shape).copy()
            y[~np.isfinite(y) | (np.abs(y) > CLIP)] = np.nan
            if np.all(np.isnan(y)):
                raise CalcError(f"'{expr}' has no real values on [{lo:g}, {hi:g}]")
            # break the line at asymptotes (e.g. tan) instead of drawing a vertical jump
            finite = y[~np.isnan(y)]
            if finite.size:
                span = np.nanmax(finite) - np.nanmin(finite)
                if span > 0:
                    jumps = np.abs(np.diff(y)) > span * 0.5
                    y[1:][jumps] = np.nan
            ax.plot(x, y, label=expr.replace("**", "^"))
            all_y.append(y[~np.isnan(y)])
            plotted += 1

    # If a few extreme values (e.g. near asymptotes) dominate the range, zoom to
    # where most of the curve actually lives so the shape stays readable.
    ys = np.concatenate(all_y)
    lo_p, hi_p = np.percentile(ys, [3, 97])
    full = ys.max() - ys.min()
    typical = hi_p - lo_p
    if typical > 0 and full > 8 * typical:
        pad = typical * 0.5
        ax.set_ylim(lo_p - pad, hi_p + pad)

    ax.axhline(0, color="gray", linewidth=0.8)
    ax.axvline(0, color="gray", linewidth=0.8)
    ax.grid(True, alpha=0.3)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.set_xlim(lo, hi)
    if plotted > 1:
        ax.legend()
    else:
        ax.set_title(exprs[0].replace("**", "^"))
    return _finish(fig, _new_path("graph"))


def _parse_values(text):
    tokens = [t for t in re.split(r"[,\s]+", text.strip()) if t]
    if not tokens:
        raise CalcError("give me some numbers, e.g. plot 3 1 4 1 5")
    if len(tokens) > 500:
        raise CalcError("too many values (limit 500)")
    try:
        return [float(safe_eval(t)) for t in tokens]
    except CalcError:
        raise CalcError("values must be plain numbers")


def plot_values(text):
    plt = _plt()
    vals = _parse_values(text)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(range(1, len(vals) + 1), vals, marker="o")
    ax.grid(True, alpha=0.3)
    ax.set_xlabel("index")
    ax.set_ylabel("value")
    return _finish(fig, _new_path("plot"))


def bar_values(text):
    plt = _plt()
    vals = _parse_values(text)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(range(1, len(vals) + 1), vals)
    ax.set_xticks(range(1, len(vals) + 1))
    ax.grid(True, axis="y", alpha=0.3)
    ax.set_xlabel("index")
    ax.set_ylabel("value")
    return _finish(fig, _new_path("bar"))
