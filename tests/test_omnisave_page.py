"""Checks the page's own parsing of scoped questions ("on LinkedIn", "past year").

The function is taken from apps/omnisave-web/index.html and run in Node, so the
test follows the page as it changes. Skipped when Node is not installed.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

PAGE = Path(__file__).resolve().parents[1] / "apps" / "omnisave-web" / "index.html"


def grab(src, name):
    m = re.search(r"\b" + name + r"=(\{[^;]*?\}|\[[^;]*?\]|[0-9e.]+)", src)
    if not m:
        raise AssertionError(name + " not found in the page")
    return f"const {name}={m.group(1)};"


class Encoding(unittest.TestCase):
    def test_the_page_says_it_is_utf8(self):
        # served without a charset, a browser may guess another one, and the page's script then fails to parse
        self.assertIn(b'<meta charset="utf-8">', PAGE.read_bytes()[:1024])

    def test_the_whole_script_is_one_block(self):
        # the page's names live inside one { } block: code after its closing brace can't see them and stops
        script = PAGE.read_text(encoding='utf-8').split('<script>')[-1].split('</script>')[0].strip()
        self.assertTrue(script.startswith('{') and script.endswith('\n}'))
        self.assertEqual(script.count('\n}\n\n'), 0)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ScopeParsing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = PAGE.read_text(encoding="utf-8")
        fn = src[src.index("const AU="):src.index("function scopeFor")]
        line = lambda start: src[src.index(start):src.index("\n", src.index(start))] + "\n"
        cls.js = ("".join(grab(src, n) for n in ("PLAT", "NUMW", "MONF", "MON", "DAY"))
                  + line("const fold=") + line("const STOPW=") + fn)

    def scope(self, q, now="2026-12-05T12:00:00", authors=()):
        lib = json.dumps([{"author": a, "title": "t"} for a in authors])
        prog = f"var all={lib};" + self.js + (
            f"const RealDate=Date;globalThis.Date=class extends RealDate{{constructor(...a){{super(...(a.length?a:[{json.dumps(now)}]))}}"
            f"static now(){{return new RealDate({json.dumps(now)}).getTime()}}}};"
            f"const r=scopeOf({json.dumps(q)});"
            "console.log(JSON.stringify({on:r.on,pl:r.pl?[...r.pl]:null,au:r.au?[...r.au]:null,lab:r.lab,q:r.q,"
            "from:r.from?new RealDate(r.from).toLocaleDateString('en-CA'):null,"
            "to:r.to<Infinity?new RealDate(r.to).toLocaleDateString('en-CA'):null}))"
        )
        out = subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def test_platform_and_past_year(self):
        r = self.scope("What have I saved about Kafka on LinkedIn in the past year?")
        self.assertEqual(r["pl"], ["LinkedIn"])
        self.assertEqual(r["lab"], "LinkedIn · past year")
        self.assertIn("kafka", r["q"])
        self.assertNotIn("linkedin", r["q"])
        self.assertTrue(r["from"].startswith("2025-12"))

    def test_last_n_weeks(self):
        r = self.scope("rag evals in the last two weeks")
        self.assertEqual(r["lab"], "last 2 weeks")
        self.assertIsNone(r["pl"])

    def test_calendar_last_month(self):
        r = self.scope("what did I save last month on medium")
        self.assertEqual(r["pl"], ["Medium"])
        self.assertEqual(r["from"][:7], "2026-11")

    def test_short_platform_name_needs_on(self):
        self.assertFalse(self.scope("migrating from x to kafka")["on"])
        self.assertEqual(self.scope("agents on x")["pl"], ["X"])

    def test_plain_question_is_unscoped(self):
        self.assertFalse(self.scope("How should I evaluate a RAG system?")["on"])

    def test_month_names(self):
        r = self.scope("what did I save in November about llms")
        self.assertEqual((r["from"], r["to"]), ("2026-11-01", "2026-12-01"))
        self.assertEqual(r["q"], "what did i save about llms")
        r = self.scope("saves from october 2025")
        self.assertEqual(r["from"][:7], "2025-10")
        self.assertEqual(self.scope("in august")["from"][:7], "2026-08")
        # A month later in the year than today means last year's.
        self.assertEqual(self.scope("in november", now="2026-03-01T12:00:00")["from"][:7], "2025-11")

    def test_may_is_only_a_month_after_in(self):
        self.assertFalse(self.scope("may the best model win")["on"])
        self.assertFalse(self.scope("tips from may")["on"])
        self.assertEqual(self.scope("in may")["lab"], "May 2026")

    def test_today_and_yesterday(self):
        r = self.scope("what did I save yesterday")
        self.assertEqual(r["lab"], "yesterday")
        self.assertEqual(r["from"], "2026-12-04")

    def test_nothing_left_means_empty_question(self):
        self.assertEqual(self.scope("since march")["q"], "")

    def test_authors(self):
        names = ["Paul Iusztin", "André Lindenberg", "@lewismenelaws", "Vu Trinh"]
        r = self.scope("posts by Paul Iusztin about RAG", authors=names)
        self.assertEqual(r["au"], ["Paul Iusztin"])
        self.assertEqual(r["q"], "about rag")
        self.assertEqual(self.scope("what did andre lindenberg say about data contracts", authors=names)["au"], ["André Lindenberg"])
        self.assertEqual(self.scope("summarize lewis menelaws posts", authors=names)["au"], ["@lewismenelaws"])
        self.assertEqual(self.scope("by Paul about agents", authors=names)["au"], ["Paul Iusztin"])
        self.assertEqual(self.scope("Vu Trinh's posts on spark", authors=names)["au"], ["Vu Trinh"])
        # A plain topic question never turns into an author filter.
        self.assertIsNone(self.scope("machine learning interview questions", authors=names + ["Machine Learning"])["au"])


if __name__ == "__main__":
    unittest.main()
