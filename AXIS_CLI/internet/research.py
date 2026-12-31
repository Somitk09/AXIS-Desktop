"""Research workflow: search -> fetch -> summarize -> save a Markdown report.

Reports live in <project>/research/ as '<topic-slug>-<YYYYMMDD>.md', each with
a Sources section, so the archive is plain files you can grep, sync, or open.
"""
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from internet import web

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESEARCH_DIR = os.environ.get("AXIS_RESEARCH_DIR") or os.path.join(PROJECT_ROOT, ".axis_state", "research")


def slugify(text, limit=50):
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:limit].strip("-") or "research"


def _gather(result):
    """Fetch + summarize one search result; never raises."""
    try:
        title, text = web.fetch_page(result["url"])
        return {**result, "title": title or result["title"],
                "summary": web.summarize(text), "ok": True}
    except web.WebError as exc:
        return {**result, "summary": result["snippet"], "ok": False, "error": str(exc)}


def build_report(topic, entries, when=None):
    when = when or datetime.now()
    lines = [
        f"# Research: {topic}",
        "",
        f"_Compiled by AXIS on {when.strftime('%Y-%m-%d %H:%M')}_",
        "",
        "## Findings",
        "",
    ]
    for i, e in enumerate(entries, 1):
        lines.append(f"### {i}. {e['title']}")
        lines.append("")
        lines.append(e["summary"] or "_No summary available._")
        if not e.get("ok", True):
            lines.append("")
            lines.append(f"_Summary taken from the search snippet ({e.get('error', 'page unavailable')})._")
        lines.append("")
        lines.append(f"Source: <{e['url']}>")
        lines.append("")
    lines += ["## Sources", ""]
    lines += [f"{i}. [{e['title']}]({e['url']})" for i, e in enumerate(entries, 1)]
    lines.append("")
    return "\n".join(lines)


def _unique_path(base):
    path, n = base + ".md", 2
    while os.path.exists(path):
        path = f"{base}-{n}.md"
        n += 1
    return path


def run_research(topic, max_sources=5):
    results = web.web_search(topic, max_results=max_sources)
    if not results:
        raise web.WebError("no results found for that topic")
    with ThreadPoolExecutor(max_workers=min(5, len(results))) as pool:
        entries = list(pool.map(_gather, results))

    os.makedirs(RESEARCH_DIR, exist_ok=True)
    base = os.path.join(RESEARCH_DIR, f"{slugify(topic)}-{datetime.now():%Y%m%d}")
    path = _unique_path(base)
    with open(path, "w", encoding="utf-8") as f:
        f.write(build_report(topic, entries))
    loaded = sum(1 for e in entries if e["ok"])
    return (f"Research on '{topic}' saved to {os.path.relpath(path, PROJECT_ROOT)} "
            f"({len(entries)} sources, {loaded} read in full).")


def list_reports():
    if not os.path.isdir(RESEARCH_DIR):
        return "No research saved yet."
    files = sorted(f for f in os.listdir(RESEARCH_DIR) if f.endswith(".md"))
    if not files:
        return "No research saved yet."
    return "Saved research:\n" + "\n".join(f"- {f[:-3]}" for f in files)


def _read(name):
    path = os.path.join(RESEARCH_DIR, os.path.basename(name))
    if not path.endswith(".md"):
        path += ".md"
    return path


def show_report(name):
    path = _read(name)
    if not os.path.isfile(path):
        raise web.WebError(f"no saved research called '{name}'. Try 'research list'.")
    with open(path, encoding="utf-8") as f:
        return f.read()


def find_reports(query):
    """Case-insensitive search across all saved reports (titles + contents)."""
    q = query.lower().strip()
    if not q:
        raise web.WebError("what should I look for?")
    if not os.path.isdir(RESEARCH_DIR):
        return "No research saved yet."
    hits = []
    for fname in sorted(os.listdir(RESEARCH_DIR)):
        if not fname.endswith(".md"):
            continue
        with open(os.path.join(RESEARCH_DIR, fname), encoding="utf-8") as f:
            content = f.read()
        count = content.lower().count(q)
        if count or q in fname.lower():
            hits.append((count, fname[:-3]))
    if not hits:
        return f"No saved research mentions '{query}'."
    hits.sort(reverse=True)
    return "Matching research:\n" + "\n".join(f"- {n} ({c} mentions)" for c, n in hits)
