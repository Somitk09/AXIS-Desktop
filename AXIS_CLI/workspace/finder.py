"""Find files and folders by name.

Default scope is your projects folder. 'anywhere' walks your home directory
(skipping hidden folders and OS clutter) with a time limit so it never hangs.
"""
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

SKIP_DIRS = {"__pycache__", "node_modules", "venv", ".venv", "site-packages",
             "Library", "AppData", "$RECYCLE.BIN", "System Volume Information"}


@dataclass
class Match:
    path: Path
    is_dir: bool
    size: int
    mtime: float


def _norm(text):
    return re.sub(r"[\s\-_.]+", " ", text.lower()).strip()


def _token_matches(token, words, whole):
    # a token matches the start of any word ("serv" -> "servo"); longer tokens may match mid-word
    return any(w.startswith(token) for w in words) or (len(token) >= 4 and token in whole)


def search(query, base, kind="any", max_results=15, time_limit=None):
    """Return (matches, total_found, timed_out). Best matches first."""
    tokens = _norm(query).split()
    if not tokens:
        return [], 0, False
    started = time.monotonic()
    found, timed_out = [], False

    for dirpath, dirnames, filenames in os.walk(base):
        if time_limit and time.monotonic() - started > time_limit:
            timed_out = True
            break
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS]
        entries = []
        if kind in ("folder", "any"):
            entries += [(d, True) for d in dirnames]
        if kind in ("file", "any"):
            entries += [(f, False) for f in filenames if not f.startswith(".")]
        for name, is_dir in entries:
            whole = _norm(name)
            words = whole.split()
            if not all(_token_matches(t, words, whole) for t in tokens):
                continue
            stem = _norm(Path(name).stem if not is_dir else name)
            joined = " ".join(tokens)
            score = 3 if stem == joined else 2 if stem.startswith(joined) else 1
            full = Path(dirpath) / name
            try:
                st = full.stat()
                size, mtime = st.st_size, st.st_mtime
            except OSError:
                continue  # broken symlink, permissions
            found.append((score, len(stem), Match(full, is_dir, size, mtime)))

    # best match first: exact > prefix > partial; then the shorter (closer) name; then newest
    found.sort(key=lambda r: (-r[0], r[1], -r[2].mtime, str(r[2].path)))
    return [m for _, _, m in found[:max_results]], len(found), timed_out


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
