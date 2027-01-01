"""Text normalization and feature extraction for the intent classifier.

Pure Python, no model downloads. A phrase becomes a bag of features:
  - word unigrams (stemmed, with light synonym folding: make/build/generate -> create)
  - word bigrams (captures 'look up', 'square root', ...)
  - character trigrams (tolerates typos: 'creat a pythn file')
"""
import re

_CONTRACTIONS = [
    ("what's", "what is"), ("whats", "what is"), ("it's", "it is"), ("i'm", "i am"),
    ("i'd", "i would"), ("i'll", "i will"), ("let's", "let us"), ("that's", "that is"),
    ("how's", "how is"), ("where's", "where is"), ("don't", "do not"), ("can't", "can not"),
    ("isn't", "is not"), ("didn't", "did not"), ("today's", "today"),
]

STOPWORDS = {
    "a", "an", "the", "me", "my", "mine", "please", "can", "could", "would", "will", "you", "your",
    "i", "we", "us", "to", "for", "of", "on", "in", "is", "are", "am", "be", "it", "its", "this",
    "that", "these", "those", "some", "just", "now", "so", "do", "does", "did", "want", "wanna",
    "need", "like", "let", "hey", "axis", "ok", "okay", "also", "and", "with", "at", "by", "up",
    "out", "there", "have", "has",
}

# folded to one canonical word so the seeds don't need every synonym
SYNONYMS = {
    "make": "create", "build": "create", "generate": "create", "produce": "create",
    "start": "create", "begin": "create", "setup": "create", "draft": "create",
    "write": "create", "new": "create", "spin": "create", "kick": "create", "initialize": "create",
    "locate": "find", "where": "find", "whereabouts": "find",
    "lookup": "search", "google": "search", "browse": "search",
    "py": "python", "script": "python",
    "md": "markdown", "txt": "text", "docx": "word", "doc": "word",
    "ino": "arduino", "sketch": "arduino",
    "directory": "folder", "dir": "folder", "folders": "folder",
    "gist": "summary", "summarize": "summary", "summarise": "summary", "tldr": "summary",
    "sum": "summary", "recap": "summary",
    "plot": "graph", "chart": "graph", "draw": "graph", "visualize": "graph",
    "compute": "calculate", "calc": "calculate",
    "goodbye": "exit", "bye": "exit",
    "times": "multiply", "multiplied": "multiply", "divided": "divide", "plus": "add", "minus": "subtract",
    "launch": "open", "fire": "open", "run": "open",
    "hours": "hour", "hrs": "hour", "minutes": "minute", "mins": "minute",
}

_NUMBER = re.compile(r"^\d+(\.\d+)?$")
_NUMBER_WORDS = {"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
                 "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen",
                 "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred",
                 "thousand", "half"}


def normalize(text):
    t = text.lower().strip()
    for a, b in _CONTRACTIONS:
        t = t.replace(a, b)
    t = re.sub(r"\bto do(?:'?s| list| lists)\b", lambda m: "todo" + ("s" if "s" in m.group(0)[5:] and "list" not in m.group(0) else " list"), t)
    t = re.sub(r"\bto-do(s?)\b", r"todo\1", t)
    t = re.sub(r"https?://\S+", " url ", t)
    t = re.sub(r"[^a-z0-9+#.\-\s]", " ", t)
    t = re.sub(r"(?<![a-z0-9])[.\-]+|[.\-]+(?![a-z0-9])", " ", t)  # dangling punctuation
    return " ".join(t.split())


def stem(word):
    if len(word) <= 3:
        return word
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3 and not word.endswith("ss"):
            word = word[: -len(suffix)]
            break
    if word.endswith("e") and len(word) > 3:
        word = word[:-1]
    return word


def content_tokens(text):
    """Normalized, stop-word-free, synonym-folded, stemmed tokens (numbers become 'num')."""
    words = normalize(text).split()
    out = []
    for w in words:
        if _NUMBER.match(w) or w in _NUMBER_WORDS:
            out.append("num")
            continue
        w = SYNONYMS.get(w, w)
        out.append(stem(w))
    kept = [t for t, w in zip(out, words) if w not in STOPWORDS]
    return kept or out


def features(text):
    """Weighted feature counts for a phrase."""
    toks = content_tokens(text)
    feats = {}

    def add(key, weight):
        feats[key] = feats.get(key, 0.0) + weight

    for t in toks:
        add("w:" + t, 1.0)
        if len(t) >= 4:
            padded = f"#{t}#"
            for i in range(len(padded) - 2):
                add("c:" + padded[i:i + 3], 0.25)
    for a, b in zip(toks, toks[1:]):
        add(f"b:{a}_{b}", 0.8)
    return feats
