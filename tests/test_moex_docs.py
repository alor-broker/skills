"""Regression checks for MOEX's rendered sections, calendar links and empty routes."""

import importlib.util
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "moex_docs", Path(__file__).resolve().parents[1] / "moex-docs/scripts/moex_docs.py"
)
docs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docs)


class DocumentTests(unittest.TestCase):
    url = docs.HUB + "/docs/spec"

    def read(self, html, anchor=""):
        with patch.object(docs, "fetch", return_value=(html.encode(), self.url)):
            return docs.get_document(None, self.url + anchor)

    def test_section_keeps_version_table_code_and_calendar_link(self):
        text = self.read("""
            <nav>Menu item</nav><span class="theme-doc-version-badge">Planned release</span>
            <div class="theme-doc-markdown"><h1>Protocol</h1><h2 id="fields">Fields</h2>
            <table><tr><th>Tag</th><th>Type</th></tr><tr><td>12</td><td>int</td></tr></table>
            <pre><code>first<br>  second</code></pre>
            <button><a href="/calendar">Open calendar</a></button>
            <h2 id="other">Other section</h2></div>""", "#fields")
        for expected in (self.url + "#fields", "Planned release", "12 | int",
                         "first\n  second", docs.HUB + "/calendar"):
            self.assertIn(expected, text)
        self.assertNotIn("Other section", text)
        self.assertNotIn("Menu item", text)

    def test_successful_http_shell_is_not_a_document(self):
        with self.assertRaisesRegex(ValueError, "No rendered document"):
            self.read('<html><div id="__docusaurus"></div></html>')

    def test_unknown_fragment_is_not_the_whole_document(self):
        with self.assertRaisesRegex(ValueError, "Section #missing is absent"):
            self.read('<div class="theme-doc-markdown"><h1>Protocol</h1></div>', "#missing")

    def test_redirect_stays_within_certificate_scope(self):
        with self.assertRaises(ValueError):
            docs.HubRedirect().redirect_request(None, None, 302, "", {}, "https://example.org/file")


class CommandTests(unittest.TestCase):
    def test_list_default_and_explicit_limit(self):
        urls = [f"{docs.HUB}/docs/mcp/{i}" for i in range(11)]
        sitemap = "<urlset>" + "".join(f"<url><loc>{url}</loc></url>" for url in urls) + "</urlset>"
        for options, expected in [([], urls), (["--limit", "2"], urls[:2])]:
            with self.subTest(options=options), patch.object(docs, "fetch", return_value=(sitemap, "")), \
                    patch.object(sys, "argv", ["moex-docs", "list", "mcp", *options]), \
                    patch.object(sys, "stdout", new_callable=io.StringIO) as output:
                docs.main()
                self.assertEqual(json.loads(output.getvalue()), {"total": 11, "urls": expected})

    def test_get_exits_quietly_when_reader_closes_pipe(self):
        # Supply a large document locally so the writer is still active when the reader exits.
        script = (
            "import moex_docs\n"
            "moex_docs.get_document = lambda *_: 'first line\\n' * 1000000\n"
            "moex_docs.main()"
        )
        with subprocess.Popen([sys.executable, "-B", "-c", script, "get", "/docs/example"],
                              cwd=Path(docs.__file__).parent, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as writer:
            self.assertEqual(writer.stdout.readline().strip(), b"first line")
            writer.stdout.close()
            exit_code = writer.wait(timeout=10)
            self.assertEqual((exit_code, writer.stderr.read()), (0, b""))
