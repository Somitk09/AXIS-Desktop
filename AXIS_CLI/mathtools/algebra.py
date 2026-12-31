"""Symbolic math (solve / diff / integrate / simplify) via sympy.

sympy's parser uses eval() internally, so input is whitelisted first: only
known function names, constants and single-letter variables get through.
"""
import re

from mathtools.calc import CalcError

_ALLOWED_FUNCS = {
    "sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh",
    "sqrt", "exp", "log", "ln", "abs",
}
_ALLOWED_CHARS = re.compile(r"^[A-Za-z0-9_+\-*/^().,=\s]+$")


def _sympy():
    try:
        import sympy
        return sympy
    except ImportError:
        raise CalcError("sympy isn't installed (pip install sympy)")


def _GLOBALS(sp):
    # Names sympy's number/symbol transformations inject into the parsed code.
    return {"Integer": sp.Integer, "Float": sp.Float, "Rational": sp.Rational,
            "Symbol": sp.Symbol}


def _parse(text):
    sp = _sympy()
    from sympy.parsing.sympy_parser import (
        parse_expr, standard_transformations,
        implicit_multiplication_application, convert_xor,
    )
    text = text.strip()
    if not text or not _ALLOWED_CHARS.match(text):
        raise CalcError("that expression has characters I can't use")
    for name in re.findall(r"[A-Za-z_]\w*", text):
        if name in _ALLOWED_FUNCS or name in ("pi", "e"):
            continue
        if len(name) == 1:
            continue
        raise CalcError(f"unknown name '{name}'")

    local = {c: sp.Symbol(c) for c in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"}
    local.update({
        "pi": sp.pi, "e": sp.E, "ln": sp.log, "log": sp.log, "abs": sp.Abs,
        "asin": sp.asin, "acos": sp.acos, "atan": sp.atan,
        "sin": sp.sin, "cos": sp.cos, "tan": sp.tan,
        "sinh": sp.sinh, "cosh": sp.cosh, "tanh": sp.tanh,
        "sqrt": sp.sqrt, "exp": sp.exp,
    })
    transforms = standard_transformations + (implicit_multiplication_application, convert_xor)
    try:
        return parse_expr(text, local_dict=local, global_dict=_GLOBALS(sp), transformations=transforms)
    except Exception:
        raise CalcError("couldn't parse that expression")


def _pretty(obj):
    return str(obj).replace("**", "^")


def _pick_var(expr, sp):
    syms = sorted(expr.free_symbols, key=lambda s: s.name)
    if not syms:
        return sp.Symbol("x")
    for s in syms:
        if s.name == "x":
            return s
    return syms[0]


def solve(text):
    sp = _sympy()
    if "=" in text:
        lhs, _, rhs = text.partition("=")
        expr = _parse(lhs) - _parse(rhs)
    else:
        expr = _parse(text)
    var = _pick_var(expr, sp)
    try:
        sols = sp.solve(expr, var)
    except Exception as exc:
        raise CalcError(f"couldn't solve that: {exc}")
    if not sols:
        return f"No solutions for {var}."
    parts = []
    for s in sols:
        approx = ""
        try:
            if s.is_real and not s.is_Integer and not s.is_Rational:
                approx = f" ≈ {sp.N(s, 6)}"
        except Exception:
            pass
        parts.append(f"{var} = {_pretty(s)}{approx}")
    return "\n".join(parts)


def diff(text):
    sp = _sympy()
    expr = _parse(text)
    var = _pick_var(expr, sp)
    return f"d/d{var}: {_pretty(sp.simplify(sp.diff(expr, var)))}"


_BOUNDS = re.compile(r"^(.*?)\s+from\s+(.+?)\s+to\s+(.+)$", re.IGNORECASE)


def integrate(text):
    sp = _sympy()
    m = _BOUNDS.match(text.strip())
    if m:
        expr = _parse(m.group(1))
        lo, hi = _parse(m.group(2)), _parse(m.group(3))
        var = _pick_var(expr, sp)
        result = sp.integrate(expr, (var, lo, hi))
        out = _pretty(sp.simplify(result))
        try:
            if not result.is_Integer and not result.is_Rational:
                out += f" ≈ {sp.N(result, 8)}"
        except Exception:
            pass
        return out
    expr = _parse(text)
    var = _pick_var(expr, sp)
    return f"∫ d{var}: {_pretty(sp.integrate(expr, var))} + C"


def simplify(text):
    sp = _sympy()
    return _pretty(sp.simplify(_parse(text)))
