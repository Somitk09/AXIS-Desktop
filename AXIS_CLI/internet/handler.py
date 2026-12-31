"""Command entry points for search & research. Each takes the raw user input."""
from internet import research, web
from internet.web import WebError

USAGE_SEARCH = "search <query>    e.g. search esp32 deep sleep current"
USAGE_SUMMARIZE = "summarize <url>   e.g. summarize https://example.com/article"
USAGE_RESEARCH = ("research <topic>          run a search, summarize sources, save a report\n"
                  "research list              list saved reports\n"
                  "research find <text>       search inside saved reports\n"
                  "research show <name>       print a saved report")


def _arg(raw):
    parts = raw.strip().split(None, 1)
    return parts[1].strip() if len(parts) > 1 else ""


def handle_search(raw):
    query = _arg(raw)
    if not query:
        return "Usage: " + USAGE_SEARCH
    try:
        results = web.web_search(query)
    except WebError as exc:
        return f"Search error: {exc}"
    if not results:
        return f"No results for '{query}'."
    lines = []
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r['title']}\n   {r['url']}")
        if r["snippet"]:
            snippet = r["snippet"] if len(r["snippet"]) <= 160 else r["snippet"][:157] + "..."
            lines.append(f"   {snippet}")
    return "\n".join(lines)


def handle_summarize(raw):
    url = _arg(raw)
    if not url:
        return "Usage: " + USAGE_SUMMARIZE
    try:
        title, text = web.fetch_page(url)
    except WebError as exc:
        return f"Summarize error: {exc}"
    return f"{title or url}\n{web.summarize(text)}\nSource: {url}"


def handle_research(raw):
    arg = _arg(raw)
    if not arg:
        return "Usage:\n" + USAGE_RESEARCH
    sub, _, rest = arg.partition(" ")
    rest = rest.strip()
    try:
        if sub.lower() == "list" and not rest:
            return research.list_reports()
        if sub.lower() == "find":
            return research.find_reports(rest)
        if sub.lower() == "show":
            return research.show_report(rest)
        return research.run_research(arg)
    except WebError as exc:
        return f"Research error: {exc}"
    except OSError as exc:
        return f"Research error: couldn't write to the archive ({exc.strerror})"
    except Exception as exc:
        return f"Research error: {type(exc).__name__}: {exc}"
