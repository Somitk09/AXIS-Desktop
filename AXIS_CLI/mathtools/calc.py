"""Safe expression evaluator for AXIS.

Walks a parsed AST and only allows arithmetic, a whitelist of functions and
constants, and named variables. Nothing is ever passed to eval()/exec().

The same evaluator runs in two modes:
  * scalar     -> uses `math`, returns a Python number (calc command)
  * vectorized -> uses `numpy`, returns an array (graph command)
"""
import ast
import math
import operator as op

MAX_EXPONENT = 10_000
MAX_FACTORIAL = 1_000

_BIN_OPS = {
    ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
    ast.FloorDiv: op.floordiv, ast.Mod: op.mod, ast.Pow: op.pow,
}
_UNARY_OPS = {ast.UAdd: op.pos, ast.USub: op.neg}


class CalcError(Exception):
    """Raised for any user-facing evaluation problem."""


def _factorial(n):
    if n != int(n) or n < 0:
        raise CalcError("factorial needs a non-negative integer")
    if n > MAX_FACTORIAL:
        raise CalcError(f"factorial limited to {MAX_FACTORIAL}")
    return math.factorial(int(n))


def _scalar_table():
    funcs = {
        "sin": math.sin, "cos": math.cos, "tan": math.tan,
        "asin": math.asin, "acos": math.acos, "atan": math.atan,
        "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
        "sqrt": math.sqrt, "exp": math.exp,
        "log": math.log, "ln": math.log, "log10": math.log10, "log2": math.log2,
        "abs": abs, "round": round, "floor": math.floor, "ceil": math.ceil,
        "degrees": math.degrees, "radians": math.radians,
        "factorial": _factorial, "min": min, "max": max,
        "gcd": math.gcd, "hypot": math.hypot,
    }
    consts = {"pi": math.pi, "e": math.e, "tau": math.tau, "inf": math.inf}
    return funcs, consts


def _numpy_table():
    import numpy as np
    funcs = {
        "sin": np.sin, "cos": np.cos, "tan": np.tan,
        "asin": np.arcsin, "acos": np.arccos, "atan": np.arctan,
        "sinh": np.sinh, "cosh": np.cosh, "tanh": np.tanh,
        "sqrt": np.sqrt, "exp": np.exp,
        "log": np.log, "ln": np.log, "log10": np.log10, "log2": np.log2,
        "abs": np.abs, "floor": np.floor, "ceil": np.ceil,
        "degrees": np.degrees, "radians": np.radians,
        "min": np.minimum, "max": np.maximum,
    }
    consts = {"pi": np.pi, "e": np.e, "tau": 2 * np.pi}
    return funcs, consts


def _normalize(expr):
    return expr.strip().replace("^", "**")


def safe_eval(expr, variables=None, vectorized=False):
    """Evaluate `expr`. `variables` maps names (e.g. 'x', 'ans') to values."""
    expr = _normalize(expr)
    if not expr:
        raise CalcError("empty expression")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        raise CalcError("couldn't parse that expression")

    funcs, consts = _numpy_table() if vectorized else _scalar_table()
    variables = variables or {}

    if vectorized:
        import numpy as np
        big = lambda v: bool(np.any(np.abs(v) > MAX_EXPONENT))
    else:
        big = lambda v: abs(v) > MAX_EXPONENT

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise CalcError("only numbers are allowed")
            return node.value
        if isinstance(node, ast.Name):
            if node.id in variables:
                return variables[node.id]
            if node.id in consts:
                return consts[node.id]
            raise CalcError(f"unknown name '{node.id}'")
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and big(right):
                raise CalcError(f"exponent too large (limit {MAX_EXPONENT})")
            try:
                return _BIN_OPS[type(node.op)](left, right)
            except ZeroDivisionError:
                raise CalcError("division by zero")
            except OverflowError:
                raise CalcError("result too large")
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](ev(node.operand))
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in funcs:
                name = getattr(node.func, "id", "?")
                raise CalcError(f"unknown function '{name}'")
            if node.keywords:
                raise CalcError("keyword arguments aren't supported")
            args = [ev(a) for a in node.args]
            try:
                return funcs[node.func.id](*args)
            except CalcError:
                raise
            except (ValueError, ZeroDivisionError, OverflowError, TypeError) as exc:
                raise CalcError(f"{node.func.id}() failed: {exc}")
        raise CalcError("unsupported syntax in expression")

    return ev(tree)


def known_names():
    funcs, consts = _scalar_table()
    return set(funcs) | set(consts) | {"ans"}


def format_number(value):
    """Tidy output: 4.0 -> 4, 0.1+0.2 -> 0.3, long floats -> 10 sig. digits."""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return str(value)
        if value == int(value) and abs(value) < 1e15:
            return str(int(value))
        return f"{value:.10g}"
    return str(value)


# Remembers the last result so the user can say "calc ans * 2".
_last = {"ans": 0}


def calculate(expr):
    value = safe_eval(expr, {"ans": _last["ans"]})
    _last["ans"] = value
    return format_number(value)
