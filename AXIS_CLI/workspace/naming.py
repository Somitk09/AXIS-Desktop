"""Naming rules from the project template:  name-NN-MKI.ext  (e.g. axis-01-MKI.py)."""
import re

from workspace.config import WorkspaceError

_ROMAN_VALUES = [(10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
MAX_INDEX = 39


def to_roman(n):
    if not 1 <= n <= MAX_INDEX:
        raise WorkspaceError(f"index must be between 1 and {MAX_INDEX}")
    out = []
    for value, symbol in _ROMAN_VALUES:
        while n >= value:
            out.append(symbol)
            n -= value
    return "".join(out)


def _from_roman(text):
    values = {"I": 1, "V": 5, "X": 10}
    total = 0
    for i, ch in enumerate(text):
        if ch not in values:
            return None
        v = values[ch]
        total += -v if i + 1 < len(text) and values[text[i + 1]] > v else v
    return total if 1 <= total <= MAX_INDEX and to_roman(total) == text else None


def parse_index(text):
    """'MK II', 'mkii', 'II', '2', 'mk 3' -> int."""
    t = re.sub(r"\s+", "", text.strip().upper())
    if t.startswith("MK"):
        t = t[2:]
    n = int(t) if t.isdigit() else _from_roman(t)
    if not n or not 1 <= n <= MAX_INDEX:
        raise WorkspaceError(f"'{text}' isn't a valid index. Try MK I, MK II, MK III...")
    return n


def mk_label(n):
    return f"MK {to_roman(n)}"


def mk_code(n):
    return f"MK{to_roman(n)}"


def slugify(text):
    """'Smart Lamp!' -> 'smart_lamp'. Underscores, because '-' separates the name fields."""
    s = re.sub(r"[\s\-]+", "_", text.strip().lower())
    s = re.sub(r"[^a-z0-9_]", "", s)
    return re.sub(r"_+", "_", s).strip("_")
