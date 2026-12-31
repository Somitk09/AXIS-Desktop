"""Turn spoken math ('what is twelve times 8', 'x squared minus 4 equals 0') into
the expression syntax the calculator understands ('12 * 8', 'x^2 - 4 = 0')."""
import re

_ONES = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
         "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
         "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
         "eighty": 80, "ninety": 90}
_FUNCS = {"sine": "sin", "sin": "sin", "cosine": "cos", "cos": "cos", "tangent": "tan", "tan": "tan",
          "ln": "ln", "log": "log", "abs": "abs", "exp": "exp"}
_VARS = {"x", "y", "z", "t", "n", "pi", "e"}
_FUNC_NAMES = set(_FUNCS.values()) | {"sqrt"}
_ARG = r"(\([^()]*\)|-?[\w.]+)"


def _number_words(t):
    t = re.sub(r"\b(%s)[\s-](%s)\b" % ("|".join(_TENS), "|".join(k for k in _ONES if 0 < _ONES[k] < 10)),
               lambda m: str(_TENS[m.group(1)] + _ONES[m.group(2)]), t)
    t = re.sub(r"\b(%s)\b" % "|".join(sorted(_TENS, key=len, reverse=True)), lambda m: str(_TENS[m.group(1)]), t)
    return re.sub(r"\b(%s)\b" % "|".join(sorted(_ONES, key=len, reverse=True)), lambda m: str(_ONES[m.group(1)]), t)


def words_to_digits(text):
    """'forty five minutes' -> '45 minutes'. Case-insensitive, leaves everything else untouched."""
    ones = "|".join(sorted(_ONES, key=len, reverse=True))
    tens = "|".join(sorted(_TENS, key=len, reverse=True))
    small = "|".join(k for k in _ONES if 0 < _ONES[k] < 10)
    text = re.sub(r"\b(%s)[\s-](%s)\b" % (tens, small),
                  lambda m: str(_TENS[m.group(1).lower()] + _ONES[m.group(2).lower()]), text, flags=re.IGNORECASE)
    text = re.sub(r"\b(%s)\b" % tens, lambda m: str(_TENS[m.group(1).lower()]), text, flags=re.IGNORECASE)
    return re.sub(r"\b(%s)\b" % ones, lambda m: str(_ONES[m.group(1).lower()]), text, flags=re.IGNORECASE)


def extract_range(text):
    """Pull 'from -5 to 5' / 'between -3 and 3' out of the text. -> (cleaned_text, (lo, hi) or None)."""
    pattern = r"\b(?:from|between)\s+(-?\d+(?:\.\d+)?)\s+(?:to|and|through|until)\s+(-?\d+(?:\.\d+)?)"
    m = re.search(pattern, text, re.IGNORECASE)
    if not m:
        return text, None
    return (text[:m.start()] + " " + text[m.end():]), (m.group(1), m.group(2))


def to_expression(text):
    t = " " + text.lower() + " "
    t = re.sub(r"[?!,;]", " ", t)
    t = _number_words(t)
    t = re.sub(r"\bmultiply\s+([\d.]+)\s+(?:by|and|with)\s+([\d.]+)", r"\1 * \2", t)
    t = re.sub(r"\badd\s+([\d.]+)\s+(?:and|to|plus)\s+([\d.]+)", r"\1 + \2", t)
    t = re.sub(r"\bsubtract\s+([\d.]+)\s+from\s+([\d.]+)", r"\2 - \1", t)
    t = re.sub(r"\bdivide\s+([\d.]+)\s+by\s+([\d.]+)", r"\1 / \2", t)
    t = re.sub(r"([\d.]+)\s*(?:percent|%)\s*of\s*([\d.]+)", r"(\1/100)*\2", t)
    t = re.sub(r"\b(?:square root|sqrt)\s+(?:of\s+)?" + _ARG, r"sqrt(\1)", t)
    t = re.sub(r"\b(%s)\s+(?:of\s+)?%s" % ("|".join(_FUNCS), _ARG),
               lambda m: f"{_FUNCS[m.group(1)]}({m.group(2).strip('()') if m.group(2).startswith('(') else m.group(2)})", t)
    t = re.sub(r"([\w.)]+)\s+squared\b", r"\1^2", t)
    t = re.sub(r"([\w.)]+)\s+cubed\b", r"\1^3", t)
    t = re.sub(r"\bto the (\d+)(?:st|nd|rd|th)? power\b", r"^\1", t)
    t = re.sub(r"\b(?:to the power of|raised to(?: the power of)?)\b", "^", t)
    for words, op in ((r"multiplied by|times", "*"), (r"divided by|over", "/"), (r"plus", "+"),
                      (r"minus", "-"), (r"modulo|mod", "%"),
                      (r"is equal to|equal to|equals|equal", "=")):
        t = re.sub(r"\b(?:%s)\b" % words, f" {op} ", t)

    call = re.compile(r"^(%s)\(.*\)[\w.^]*$" % "|".join(_FUNC_NAMES))
    kept = []
    for tok in t.split():
        bare = re.sub(r"[()^*/+\-=%\d.]", "", tok)
        has_math = any(c.isdigit() for c in tok) or any(c in tok for c in "^*/+=%()") or tok == "-"
        if call.match(tok) or tok in _VARS or (has_math and (not bare or bare in _VARS or len(bare) <= 1)):
            kept.append(tok)
    # two operands can't sit side by side in a valid expression, so a bare variable that does is
    # leftover from the sentence ("find x when 2x + 3 = 11" -> drop the leading x)
    is_op = lambda tok: bool(re.fullmatch(r"[-+*/^%=]+", tok))
    cleaned = []
    for i, tok in enumerate(kept):
        nxt = kept[i + 1] if i + 1 < len(kept) else None
        prev = cleaned[-1] if cleaned else None
        if tok in _VARS and nxt is not None and not is_op(nxt) and (prev is None or is_op(prev)):
            continue
        cleaned.append(tok)
    expr = " ".join(cleaned)
    return re.sub(r"\s+", " ", expr).strip()
