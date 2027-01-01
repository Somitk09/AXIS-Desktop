"""Turn AXIS's plain-text replies into styled HTML for the console and the quick-response card."""
import html
import re

from gui import theme

ERROR_PREFIXES = ("Math error", "Project error", "Search error", "Research error", "Summarize error",
                  "Unknown Command", "Error")
_URL = re.compile(r"(https?://[^\s<>\"']+[^\s<>\"'.,;:!?)])")


def _linkify(escaped):
    return _URL.sub(lambda m: f'<a href="{m.group(1)}" style="color:{theme.BLUE};">{m.group(1)}</a>', escaped)


def line_kind(line):
    s = line.strip()
    if s.startswith("(understood as:"):
        return "meta"
    if s.startswith("(Got it") or s.startswith("(If you type"):
        return "learn"
    if s.startswith(ERROR_PREFIXES):
        return "error"
    return "plain"


STYLES = {"meta": f"color:{theme.DIM};font-style:italic;", "learn": f"color:{theme.GREEN};",
          "error": f"color:{theme.RED};", "plain": f"color:{theme.TEXT};"}


def render_result(text):
    out = []
    for line in text.split("\n"):
        esc = html.escape(line)
        lead = len(esc) - len(esc.lstrip(" "))
        esc = "&nbsp;" * lead + esc.lstrip(" ")
        out.append(f'<span style="{STYLES[line_kind(line)]}">{_linkify(esc) or "&nbsp;"}</span>')
    return "<br>".join(out)


def render_exchange(command, result):
    cmd = f'<span style="color:{theme.BLUE};">›</span> <span style="color:{theme.TEXT};font-weight:600;">{html.escape(command)}</span>'
    return f'<div style="margin-bottom:10px;">{cmd}<br>{render_result(result)}</div>'


def render_info(text, color=None):
    return f'<div style="margin-bottom:8px;color:{color or theme.DIM};">{html.escape(text)}</div>'
