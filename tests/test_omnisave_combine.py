"""Tests for tools/omnisave/combine.py. Uses made-up records only; no real saves."""
import json, os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "omnisave"))
import combine  # noqa: E402


def rec(platform, title, gist="", **kw):
    r = dict(platform=platform, title=title, gist=gist, author="A. Writer", source="post",
             url="https://example.com/" + str(abs(hash(title))), published="2026-01-02", saved="")
    r.update(kw)
    return r


class TidyTitle(unittest.TestCase):
    def test_cut_linkedin_title_ends_on_a_word(self):
        long = ("word " * 40).strip()[:140]
        t = combine.tidy_title(rec("LinkedIn", long))
        self.assertTrue(t.endswith("…"))
        self.assertFalse(t[:-1].endswith("wo"))

    def test_links_are_dropped(self):
        self.assertEqual(combine.tidy_title(rec("LinkedIn", "Read this https://lnkd.in/abc")), "Read this")

    def test_link_only_title_falls_back_to_gist(self):
        self.assertEqual(combine.tidy_title(rec("Instagram", "https://lnkd.in/abc", "A short caption")), "A short caption")

    def test_other_platforms_untouched(self):
        self.assertEqual(combine.tidy_title(rec("Medium", "Exact https://x.y title")), "Exact https://x.y title")


class Topics(unittest.TestCase):
    def test_topic_matching(self):
        self.assertEqual(combine.topic(rec("Medium", "Tuning Kafka consumers")), "Data engineering")
        self.assertEqual(combine.topic(rec("Medium", "A quiet afternoon")), "Other")


class Build(unittest.TestCase):
    def test_builds_compact_library(self):
        with tempfile.TemporaryDirectory() as d:
            data, out = os.path.join(d, "data"), os.path.join(d, "out")
            os.makedirs(data)
            json.dump([rec("LinkedIn", "Spark shuffle tips")], open(os.path.join(data, "linkedin.json"), "w"))
            json.dump([rec("Medium", "RAG evaluation")], open(os.path.join(data, "medium.json"), "w"))
            env = dict(os.environ, OMNISAVE_DATA=data)
            subprocess.run([sys.executable, os.path.join(ROOT, "tools", "omnisave", "combine.py"), out],
                           check=True, env=env, capture_output=True)
            rows = json.load(open(os.path.join(out, "library.json")))
            self.assertEqual(len(rows), 2)
            self.assertEqual(len(rows[0]), 9)
            self.assertTrue(os.path.exists(os.path.join(data, "library.csv")))


if __name__ == "__main__":
    unittest.main()
