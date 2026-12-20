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
        self.assertEqual(keys.norm("https://twitter.com/someone/status/123456789?s=20"), "x:123456789")
        self.assertEqual(keys.norm("https://x.com/i/web/status/123456789"), keys.norm("https://x.com/Someone/status/123456789/photo/1"))
        self.assertNotEqual(keys.norm("https://box.com/a/status/1"), "x:1")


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


class MergeX(Merge):
    def test_x_text_goes_to_posts_and_backfill_skips_firstseen(self):
        it = dict(platform="X", title="Hello", url="https://x.com/someone/status/42", text="x " * 30)
        f = os.path.join(self.d, "c.txt")
        open(f, "w").write(self.part([it], platform="X"))
        rep = merge.merge(merge.read_collected([f]), self.d, backfill=True)["X"]
        self.assertEqual(rep["new"], 1)
        recs = json.load(open(os.path.join(self.d, "x.json")))
        self.assertEqual(recs[0]["platform"], "X")
        posts = json.load(open(os.path.join(self.d, "posts.json")))
        self.assertTrue(posts[keys.rec_key(recs[0])].startswith("x x"))
        self.assertEqual(json.load(open(os.path.join(self.d, "firstseen.json"))), {})


class SyncDate(Merge):
    def test_sync_records_the_date_even_with_nothing_new(self):
        f = os.path.join(self.d, "c.txt")
        open(f, "w").write(self.part([li(1)], complete=True))
        merge.merge(merge.read_collected([f]), self.d)
        m = json.load(open(os.path.join(self.d, "meta.json")))
        self.assertEqual(m["collected"], merge.date.today().isoformat())

    def test_dry_run_records_nothing(self):
        f = os.path.join(self.d, "c.txt")
        open(f, "w").write(self.part([li(1)], complete=True))
        merge.merge(merge.read_collected([f]), self.d, dry=True)
        self.assertFalse(os.path.exists(os.path.join(self.d, "meta.json")))


class BrokenCharacters(unittest.TestCase):
    """Half an emoji or math letter (a lone surrogate) must never stop a sync (it did on 2026-12-20)."""
    def setUp(self):
        self.d = tempfile.mkdtemp()
        json.dump([li(1)], open(os.path.join(self.d, "linkedin.json"), "w"))
        # data already on disk with a broken character, written as a JSON escape
        open(os.path.join(self.d, "posts.json"), "w").write('{"old":"text \\ud835 end"}')
        json.dump({"_pv": {}}, open(os.path.join(self.d, "fulltext.json"), "w"))

    def test_scrub(self):
        self.assertEqual(merge.scrub("Hi \ud835"), "Hi ")
        self.assertEqual(merge.scrub("\udc00Hi"), "Hi")
        self.assertEqual(merge.scrub("\ud835\udc00"), "\U0001d400")      # two halves side by side are one letter
        self.assertEqual(merge.scrub("Caf\u00e9 \U0001f680"), "Caf\u00e9 \U0001f680")  # whole characters stay
        self.assertEqual(merge.scrub({"k\ud83d": ["a\ud83d", 3, None]}), {"k": ["a", 3, None]})

    def test_merge_saves_with_a_cut_title(self):
        head = dict(platform="LinkedIn", mode="new", complete=False, part=0, of=1)
        item = dict(li(9, title="Big news \ud835"), text="Post text \ud835\udc00 and \ud83d")
        f = os.path.join(self.d, "c.txt")
        open(f, "w").write("OSBEGIN LI0\n" + json.dumps(head) + "\n" + json.dumps(item) + "\nOSEND LI0")
        rep = merge.merge(merge.read_collected([f]), self.d)["LinkedIn"]
        self.assertEqual(rep["new"], 1)
        recs = json.load(open(os.path.join(self.d, "linkedin.json"), encoding="utf-8"))
        self.assertEqual(recs[0]["title"], "Big news ")
        posts = json.load(open(os.path.join(self.d, "posts.json"), encoding="utf-8"))
        self.assertEqual(posts["old"], "text  end")
        self.assertIn("Post text \U0001d400 and", posts.values())
        for name in ("linkedin.json", "posts.json", "fulltext.json"):
            open(os.path.join(self.d, name), encoding="utf-8", errors="strict").read()   # valid UTF-8

    def test_collector_drops_half_characters(self):
        import shutil, subprocess
        if not shutil.which("node"):
            self.skipTest("node not installed")
        prog = r"""
const src = require('fs').readFileSync(process.argv[1], 'utf8');
global.window = global; global.location = { hostname: 'substack.com', pathname: '/inbox/saved' };
global.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
global.DOMParser = class { parseFromString(h) { return { querySelectorAll: () => [], body: { textContent: h } }; } };
const posts = [{ id: 1, publication_id: 9, title: 'Math \ud835', subtitle: 'a'.repeat(109) + '\u{1D400}\u{1D401}',
                 canonical_url: 'https://a.substack.com/p/math', post_date: '2026-12-01' }];
global.fetch = async u => ({ ok: true, status: 200, headers: { get: () => null },
  json: async () => /by-id/.test(u) ? { post: { body_html: '' } }
    : { posts, publications: [{ id: 9, name: 'Pub' }], inboxItems: posts.map(p => ({ post_id: p.id })), more: false } });
eval(src);
OMNI.start({ mode: 'new', known: [], text: false, delay: 0 });
OMNI.wait(10).then(r => console.log(r));
"""
        js = os.path.join(ROOT, "tools", "omnisave", "sync", "collect.js")
        out = subprocess.run(["node", "-e", prog, js], capture_output=True, text=True, timeout=60).stdout
        self.assertTrue(out.startswith("OSBEGIN"), out[:300])
        item = json.loads(out.strip().split("\n")[2])
        self.assertEqual(item["title"], "Math ")
        self.assertEqual(item["gist"], "a" * 109)        # slice(0, 110) cut the math letter in half; the half is gone


class CollectorX(unittest.TestCase):
    """The collector's own X rules, run in node (skipped where node is missing)."""
    def test_x_record(self):
        import shutil, subprocess
        if not shutil.which("node"):
            self.skipTest("node not installed")
        js = os.path.join(ROOT, "tools", "omnisave", "sync", "collect.js")
        prog = ("global.window={};global.location={hostname:'x.com',pathname:'/i/history/likes'};"
                "global.localStorage={getItem(){return null},setItem(){},removeItem(){}};"
                "eval(require('fs').readFileSync(process.argv[1],'utf8'));"
                "console.log(JSON.stringify([window.OMNI.platform,"
                "window.OMNI._xRecord({id:'7',sn:'ann',name:'Ann',created:'Mon Oct 05 07:13:54 +0000 2020',text:'Tips &amp; tricks\\nline two https://t.co/abc',media:['photo'],urls:['https://e.com/a']}),"
                "window.OMNI._xRecord({id:'8',sn:'bo',text:'https://t.co/zz',media:['video']})]))")
        out = json.loads(subprocess.run(["node", "-e", prog, js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out[0], "X")
        a, b = out[1], out[2]
        self.assertEqual((a["title"], a["gist"], a["author"], a["source"], a["published"]), ("Tips & tricks", "line two", "Ann (@ann)", "Photo", "2020-10-05"))
        self.assertEqual(a["url"], "https://x.com/ann/status/7")
        self.assertIn("Links: https://e.com/a", a["text"])
        self.assertNotIn("t.co", a["text"])
        self.assertEqual((b["title"], b["source"], b["author"]), ("Video by @bo", "Video", "@bo"))
