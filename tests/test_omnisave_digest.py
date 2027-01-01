"""Tests for tools/omnisave/digest.py. Made-up records only."""
import json, os, sys, tempfile, unittest
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "omnisave"))
import digest  # noqa: E402
import keys  # noqa: E402


def rec(platform, title, url, saved="", topic="AI agents", author="A. Writer"):
    return dict(platform=platform, title=title, gist="", author=author, source="", url=url,
                published="", saved=saved, topic=topic)


class Digest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        li = "https://www.linkedin.com/feed/update/urn:li:activity:7400000000000000001"
        lib = [rec("LinkedIn", "New this week", li),
               rec("LinkedIn", "Old one", "https://www.linkedin.com/feed/update/urn:li:activity:7400000000000000002"),
               rec("Substack", "Saved Tuesday", "https://x.substack.com/p/t", saved="2026-12-01", topic="LLMs & RAG"),
               rec("Substack", "Saved last month", "https://x.substack.com/p/m", saved="2026-11-01")]
        json.dump(lib, open(os.path.join(self.d, "library.json"), "w"))
        json.dump({keys.norm(li): "2026-12-04", keys.norm(lib[1]["url"]): "2026-11-20"}, open(os.path.join(self.d, "firstseen.json"), "w"))
        json.dump({keys.hk(li): "Body of the post https://lnkd.in/x with words"}, open(os.path.join(self.d, "posts.json"), "w"))

    def test_digest_has_only_this_weeks_saves(self):
        md = digest.render(self.d, 7, date(2026, 12, 4))
        self.assertIn("2 new saves: 1 LinkedIn, 1 Substack", md)
        self.assertIn("New this week", md)
        self.assertIn("Saved Tuesday", md)
        self.assertNotIn("Old one", md)
        self.assertNotIn("Saved last month", md)
        self.assertIn("Body of the post with words", md)
        self.assertNotIn("lnkd.in", md)

    def test_empty_week(self):
        md = digest.render(self.d, 7, date(2027, 3, 1))
        self.assertIn("No new saves", md)
        self.assertIn("from 2026-12-04", md)     # says how far back to ask

    def test_says_which_sites_it_cannot_date(self):
        os.remove(os.path.join(self.d, "firstseen.json"))
        md = digest.render(self.d, 7, date(2026, 12, 4))
        self.assertIn("1 new save: 1 Substack", md)
        self.assertIn("Only Substack records the day", md)

    def test_print_writes_and_shows_it(self):
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            digest.main(["--data", self.d, "--today", "2026-12-04", "--print"])
        out = buf.getvalue()
        self.assertTrue(out.startswith(os.path.join(self.d, "digests", "digest-2026-12-04.md")))
        self.assertIn("New this week", out)

    def test_keys_match_tool_module(self):
        for s in ["https://example.com/a", "Café 🚀 save"]:
            self.assertEqual(digest.hk(s), keys.hk(s))
        u = "https://medium.com/@a/t-26b9ceed44f1?x=1"
        self.assertEqual(digest.norm(u), keys.norm(u))


if __name__ == "__main__":
    unittest.main()
