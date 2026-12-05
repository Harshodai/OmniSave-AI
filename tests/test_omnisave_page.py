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


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ScopeParsing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = PAGE.read_text(encoding="utf-8")
        fn = src[src.index("function scopeOf"):src.index("function inScope")]
        cls.js = "".join(grab(src, n) for n in ("PLAT", "NUMW", "MONF", "MON", "DAY")) + fn

    def scope(self, q, now="2026-12-05T12:00:00"):
        prog = self.js + (
            f"const RealDate=Date;globalThis.Date=class extends RealDate{{constructor(...a){{super(...(a.length?a:[{json.dumps(now)}]))}}"
            f"static now(){{return new RealDate({json.dumps(now)}).getTime()}}}};"
            f"const r=scopeOf({json.dumps(q)});"
            "console.log(JSON.stringify({on:r.on,pl:r.pl?[...r.pl]:null,lab:r.lab,q:r.q,"
            "from:r.from?new RealDate(r.from).toISOString().slice(0,10):null,"
            "to:r.to<Infinity?new RealDate(r.to).toISOString().slice(0,10):null}))"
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


if __name__ == "__main__":
    unittest.main()
