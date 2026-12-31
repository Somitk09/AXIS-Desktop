"""Web access for AXIS: search, page fetching, and extractive summarization.

Search uses the `ddgs` package (DuckDuckGo, no API key). Page fetching uses only
the standard library. Summarization is extractive (picks the most representative
sentences) so it works offline from any LLM; swap `summarize` for an Ollama call
later without touching the callers.
"""
import re
import urllib.error
import urllib.request
from collections import Counter
from html.parser import HTMLParser

USER_AGENT = "Mozilla/5.0 (compatible; AXIS-assistant/0.1)"
FETCH_TIMEOUT = 10
MAX_BYTES = 2_000_000


class WebError(Exception):
    """User-facing problem with a web operation."""


# ---------------------------------------------------------------- search
def web_search(query, max_results=5):
    """Return a list of {'title', 'url', 'snippet'} dicts."""
    query = query.strip()
    if not query:
        raise WebError("what should I search for?")
    try:
        from ddgs import DDGS
    except ImportError:
        raise WebError("the 'ddgs' package isn't installed (pip install ddgs)")
    try:
        raw = DDGS().text(query, max_results=max_results)
    except Exception as exc:
        raise WebError(f"search failed ({type(exc).__name__}). Check your connection and try again.")
    results = []
    for item in raw or []:
        url = item.get("href") or item.get("url")
        if not url:
            continue
        results.append({
            "title": (item.get("title") or url).strip(),
            "url": url,
            "snippet": (item.get("body") or "").strip(),
        })
    return results


# ----------------------------------------------------------------- fetch
class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section", "article"}

    def __init__(self):
        super().__init__()
        self.title = ""
        self._in_title = False
        self._skip_depth = 0
        self.chunks = []

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        elif tag in self.SKIP:
            self._skip_depth += 1
        elif tag in self.BLOCK:
            self.chunks.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in self.SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self.BLOCK:
            self.chunks.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip_depth:
            self.chunks.append(data)


def html_to_text(html):
    """Return (title, body_text) from raw HTML."""
    parser = _TextExtractor()
    parser.feed(html)
    text = "".join(parser.chunks)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    # keep substantive lines; nav-like fragments are usually short
    body = "\n".join(ln for ln in lines if len(ln) > 40)
    return re.sub(r"\s+", " ", parser.title).strip(), body


def fetch_page(url):
    """Download a page and return (title, text)."""
    if not re.match(r"^https?://", url, re.IGNORECASE):
        raise WebError("only http(s) links are supported")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
            ctype = resp.headers.get("Content-Type", "")
            if "html" not in ctype and "text" not in ctype:
                raise WebError(f"not a web page ({ctype or 'unknown type'})")
            data = resp.read(MAX_BYTES)
            charset = resp.headers.get_content_charset() or "utf-8"
    except WebError:
        raise
    except urllib.error.HTTPError as exc:
        raise WebError(f"the site returned HTTP {exc.code}")
    except Exception as exc:
        raise WebError(f"couldn't load that page ({type(exc).__name__})")
    html = data.decode(charset, errors="replace")
    title, text = html_to_text(html)
    if not text:
        raise WebError("couldn't find readable text on that page")
    return title, text


# ------------------------------------------------------------- summarize
_STOP = set("""a an and are as at be but by for from has have he her his i in is it its
of on or our she that the their them they this to was we were which will with you your
not can also more than into about when what who how""".split())


def summarize(text, max_sentences=4):
    """Extractive summary: top-scoring sentences, kept in original order."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", text) if 40 <= len(s.strip()) <= 400]
    if not sentences:
        return text[:400].strip()
    if len(sentences) <= max_sentences:
        return " ".join(sentences)

    words = re.findall(r"[a-z']+", text.lower())
    freq = Counter(w for w in words if w not in _STOP and len(w) > 2)
    if not freq:
        return " ".join(sentences[:max_sentences])

    def score(sent):
        toks = [w for w in re.findall(r"[a-z']+", sent.lower()) if w not in _STOP and len(w) > 2]
        if not toks:
            return 0
        return sum(freq[w] for w in toks) / (len(toks) ** 0.6)

    ranked = sorted(range(len(sentences)), key=lambda i: score(sentences[i]), reverse=True)
    chosen = sorted(ranked[:max_sentences])
    return " ".join(sentences[i] for i in chosen)
