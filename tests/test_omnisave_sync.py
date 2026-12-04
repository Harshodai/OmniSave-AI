"""Tests for tools/omnisave/keys.py and tools/omnisave/sync/merge.py. Made-up records only."""
import json, os, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "omnisave"))
sys.path.insert(0, os.path.join(ROOT, "tools", "omnisave", "sync"))
import keys  # noqa: E402
import merge  # noqa: E402

LI = "https://www.linkedin.com/feed/update/urn:li:activity:7400000000000000000"


def li(n, **kw):
    r = dict(platform="LinkedIn", title=f"Post {n}", gist="", author="", source="post",
             url=f"https://www.linkedin.com/feed/update/urn:li:activity:74000000000000000{n:02d}", published="", saved="")
    r.update(kw)
    return r


class Keys(unittest.TestCase):
    def test_hk_matches_the_page(self):
        # values from the page's own hk() in apps/omnisave-web/index.html
        self.assertEqual(keys.hk("https://example.com/a"), "eltn3")
        self.assertEqual(keys.hk("Café 🚀 save"), "efkhb2")

    def test_norm_one_key_per_save(self):
        self.assertEqual(keys.norm(LI + "?utm=x"), keys.norm(LI))
        self.assertEqual(keys.norm("https://www.instagram.com/reel/AbC_1/"), keys.norm("https://instagram.com/p/AbC_1"))
        self.assertEqual(keys.norm("https://medium.com/@a/my-title-26b9ceed44f1?source=x"),
                         keys.norm("https://pub.towardsai.net/my-title-26b9ceed44f1", "Medium"))
        self.assertEqual(keys.norm("https://www.Example.substack.com/p/slug/"), "example.substack.com/p/slug")


class Merge(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        json.dump([li(1), li(2, author="Kept Author")], open(os.path.join(self.d, "linkedin.json"), "w"))
        json.dump({}, open(os.path.join(self.d, "posts.json"), "w"))
        json.dump({"_pv": {}}, open(os.path.join(self.d, "fulltext.json"), "w"))

    def part(self, items, complete=False, platform="LinkedIn", of=1, part=0):
        head = dict(platform=platform, mode="full", complete=complete, part=part, of=of)
        return "OSBEGIN XX\n" + json.dumps(head) + "\n" + "\n".join(json.dumps(i) for i in items) + "\nOSEND XX"

    def run_merge(self, text):
        f = os.path.join(self.d, "c.txt")
        open(f, "w").write(json.dumps([{"type": "text", "text": "noise " + text}]))
        return merge.merge(merge.read_collected([f]), self.d)

    def test_new_on_top_fill_empty_keep_existing(self):
        rep = self.run_merge(self.part([
            dict(li(9), author="New", text="n" * 50),
            dict(li(1), author="Filled", text="t" * 60),
            dict(li(2), author="Other name"),
        ], complete=True))["LinkedIn"]
        recs = json.load(open(os.path.join(self.d, "linkedin.json")))
        self.assertEqual([r["title"] for r in recs], ["Post 9", "Post 1", "Post 2"])
        self.assertEqual(recs[1]["author"], "Filled")
        self.assertEqual(recs[2]["author"], "Kept Author")
        self.assertEqual((rep["new"], rep["filled"], rep["text"], rep["gone"]), (1, {"author": 1}, 2, 0))
        posts = json.load(open(os.path.join(self.d, "posts.json")))
        self.assertEqual(posts[keys.rec_key(recs[1])], "t" * 60)

    def test_running_twice_adds_nothing(self):
        p = self.part([dict(li(9), author="New")])
        self.run_merge(p)
        rep = self.run_merge(p)["LinkedIn"]
        self.assertEqual(rep["new"], 0)
        self.assertEqual(len(json.load(open(os.path.join(self.d, "linkedin.json")))), 3)

    def test_missing_part_stops(self):
        with self.assertRaises(SystemExit):
            self.run_merge(self.part([li(9)], of=2))

    def test_article_preview_flag(self):
        it = dict(platform="Substack", title="A", url="https://x.substack.com/p/a", text="w " * 40, preview=True)
        self.run_merge(self.part([it], platform="Substack"))
        full = json.load(open(os.path.join(self.d, "fulltext.json")))
        k = keys.hk(it["url"])
        self.assertTrue(full[k].startswith("w w"))
        self.assertEqual(full["_pv"][k], "preview")

    def test_known_lists_newest_first(self):
        os.environ["OMNISAVE_DATA"] = self.d
        try:
            self.assertEqual(merge.known(1)["LinkedIn"], [keys.norm(li(1)["url"])])
        finally:
            del os.environ["OMNISAVE_DATA"]


if __name__ == "__main__":
    unittest.main()
