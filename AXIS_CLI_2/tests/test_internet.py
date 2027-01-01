import http.server
import os
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from internet import handler, research, web
from internet.web import WebError

ARTICLE = """<html><head><title>ESP32 Deep Sleep Guide</title>
<style>.x{color:red}</style><script>var tracking = "do not include this";</script></head>
<body><nav>Home About Contact us today for more</nav>
<article>
<h1>ESP32 deep sleep explained</h1>
<p>The ESP32 supports several low power modes, and deep sleep is the most aggressive of them for battery projects.</p>
<p>In deep sleep mode the CPU and most peripherals are powered down while the RTC memory stays alive for wake stubs.</p>
<p>Typical deep sleep current for the bare chip is around ten microamps, though dev boards draw far more because of regulators.</p>
<p>You can wake the ESP32 from deep sleep using a timer, a touch pad, or an external GPIO signal on an RTC pin.</p>
<p>Weather stations and other battery sensors wake every few minutes, take a reading, transmit it, and go back to deep sleep.</p>
</article><footer>Copyright notice and other boilerplate that should not appear in summaries at all.</footer></body></html>"""


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/article":
            body, ctype, code = ARTICLE.encode(), "text/html; charset=utf-8", 200
        elif self.path == "/image":
            body, ctype, code = b"\x89PNG", "image/png", 200
        else:
            body, ctype, code = b"nope", "text/plain", 404
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class LocalServerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()


class FetchTests(LocalServerCase):
    def test_fetch_extracts_title_and_body_without_junk(self):
        title, text = web.fetch_page(self.base + "/article")
        self.assertEqual(title, "ESP32 Deep Sleep Guide")
        self.assertIn("deep sleep", text)
        self.assertNotIn("do not include this", text)
        self.assertNotIn("boilerplate", text)

    def test_fetch_errors(self):
        with self.assertRaises(WebError):
            web.fetch_page(self.base + "/missing")
        with self.assertRaises(WebError):
            web.fetch_page(self.base + "/image")
        with self.assertRaises(WebError):
            web.fetch_page("file:///etc/passwd")
        with self.assertRaises(WebError):
            web.fetch_page("ftp://example.com/x")


class SummarizeTests(unittest.TestCase):
    def test_summary_is_shorter_and_from_source(self):
        _, text = web.html_to_text(ARTICLE)
        summary = web.summarize(text, max_sentences=2)
        self.assertLess(len(summary), len(text))
        self.assertIn("deep sleep", summary.lower())

    def test_short_text_passthrough(self):
        self.assertTrue(web.summarize("tiny"))


class ResearchTests(LocalServerCase):
    def setUp(self):
        self._orig = research.RESEARCH_DIR
        self._tmp = tempfile.mkdtemp()
        research.RESEARCH_DIR = self._tmp

    def tearDown(self):
        research.RESEARCH_DIR = self._orig
        shutil.rmtree(self._tmp, ignore_errors=True)

    def _fake_results(self):
        return [
            {"title": "Guide", "url": self.base + "/article", "snippet": "A guide."},
            {"title": "Dead link", "url": self.base + "/missing", "snippet": "Snippet fallback text."},
        ]

    def test_full_pipeline_saves_report_with_sources(self):
        with mock.patch.object(web, "web_search", return_value=self._fake_results()):
            msg = research.run_research("ESP32 deep sleep")
        self.assertIn("2 sources, 1 read in full", msg)
        files = os.listdir(self._tmp)
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].startswith("esp32-deep-sleep-"))
        with open(os.path.join(self._tmp, files[0]), encoding="utf-8") as fh:
            body = fh.read()
        self.assertIn("# Research: ESP32 deep sleep", body)
        self.assertIn(self.base + "/article", body)
        self.assertIn(self.base + "/missing", body)
        self.assertIn("Snippet fallback text.", body)  # failed page falls back to snippet
        self.assertIn("## Sources", body)

    def test_archive_list_find_show_and_no_overwrite(self):
        with mock.patch.object(web, "web_search", return_value=self._fake_results()):
            research.run_research("ESP32 deep sleep")
            research.run_research("ESP32 deep sleep")  # same topic, same day
        self.assertEqual(len(os.listdir(self._tmp)), 2)
        self.assertIn("esp32-deep-sleep", research.list_reports())
        self.assertIn("mentions", research.find_reports("microamps"))
        self.assertIn("No saved research mentions", research.find_reports("zzzzqqq"))
        name = sorted(os.listdir(self._tmp))[0][:-3]
        self.assertIn("# Research:", research.show_report(name))

    def test_show_blocks_path_traversal(self):
        with self.assertRaises(WebError):
            research.show_report("../../etc/passwd")

    def test_empty_archive_messages(self):
        self.assertEqual(research.list_reports(), "No research saved yet.")


class HandlerTests(unittest.TestCase):
    def test_usage_and_errors_are_strings(self):
        self.assertTrue(handler.handle_search("search").startswith("Usage:"))
        self.assertTrue(handler.handle_summarize("summarize").startswith("Usage:"))
        self.assertTrue(handler.handle_research("research").startswith("Usage:"))
        self.assertTrue(handler.handle_summarize("summarize notaurl").startswith("Summarize error"))

    def test_search_formatting(self):
        fake = [{"title": "T1", "url": "https://a.example", "snippet": "x" * 300}]
        with mock.patch.object(web, "web_search", return_value=fake):
            out = handler.handle_search("search anything")
        self.assertIn("1. T1", out)
        self.assertIn("https://a.example", out)
        self.assertIn("...", out)  # long snippet truncated

    def test_search_failure_does_not_crash(self):
        with mock.patch.object(web, "web_search", side_effect=WebError("offline")):
            self.assertEqual(handler.handle_search("search x"), "Search error: offline")
            self.assertEqual(handler.handle_research("research x"), "Research error: offline")


if __name__ == "__main__":
    unittest.main()
