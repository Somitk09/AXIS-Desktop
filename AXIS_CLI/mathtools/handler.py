"""Command entry points for the math suite. Each takes the raw user input."""
from mathtools import algebra, calc, graph
from mathtools.calc import CalcError

USAGE = {
    "calc": "calc <expression>      e.g. calc sqrt(2)*10   (use 'ans' for the last result)",
    "solve": "solve <equation>       e.g. solve x^2 - 4 = 0",
    "diff": "diff <expression>      e.g. diff x^3 + sin(x)",
    "integrate": "integrate <expr> [from a to b]   e.g. integrate x^2 from 0 to 3",
    "simplify": "simplify <expression>  e.g. simplify (x^2-1)/(x-1)",
    "graph": "graph <f(x)>[, <g(x)>] [from a to b]   e.g. graph sin(x), cos(x) from -2*pi to 2*pi",
    "plot": "plot <numbers>         e.g. plot 3 1 4 1 5 9",
    "bar": "bar <numbers>          e.g. bar 5 3 8",
}

_DISPATCH = {
    "calc": calc.calculate,
    "solve": algebra.solve,
    "diff": algebra.diff,
    "integrate": algebra.integrate,
    "simplify": algebra.simplify,
    "graph": graph.graph_functions,
    "plot": graph.plot_values,
    "bar": graph.bar_values,
}


def _run(name, raw):
    parts = raw.strip().split(None, 1)
    arg = parts[1].strip() if len(parts) > 1 else ""
    if not arg:
        return "Usage: " + USAGE[name]
    try:
        return _DISPATCH[name](arg)
    except CalcError as exc:
        return f"Math error: {exc}"
    except Exception as exc:  # never let a bad expression crash the main loop
        return f"Math error: {type(exc).__name__}: {exc}"


def handle_calc(raw): return _run("calc", raw)
def handle_solve(raw): return _run("solve", raw)
def handle_diff(raw): return _run("diff", raw)
def handle_integrate(raw): return _run("integrate", raw)
def handle_simplify(raw): return _run("simplify", raw)
def handle_graph(raw): return _run("graph", raw)
def handle_plot(raw): return _run("plot", raw)
def handle_bar(raw): return _run("bar", raw)


def handle_bare_expression(raw):
    """So typing `2+2` or `(3+4)*5` just works."""
    try:
        return calc.calculate(raw)
    except CalcError as exc:
        return f"Math error: {exc}"


def looks_like_math(raw):
    raw = raw.strip()
    return bool(raw) and (raw[0].isdigit() or raw[0] in "(.-+")
