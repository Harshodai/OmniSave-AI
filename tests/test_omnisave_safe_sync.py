"""The safety net around a sync: schema checks, snapshot and roll back, per-site report, and the
page's own loader reading what the sync writes. Made-up records only."""
import json, os, re, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "omnisave"))
sys.path.insert(0, os.path.join(ROOT, "tools", "omnisave", "sync"))
import schema  # noqa: E402
import safe  # noqa: E402
import merge  # noqa: E402
import combine  # noqa: E402

PAGE = os.path.join(ROOT, "apps", "omnisave-web", "index.html")


def li(n, **kw):
    r = dict(platform="LinkedIn", title=f"Post {n}", gist="A short summary.", author="Someone", source="post",
             url=f"https://www.linkedin.com/feed/update/urn:li:activity:74000000000000000{n:02d}", published="", saved="")
    r.update(kw)
    return r


def md(n):
    return dict(platform="Medium", title=f"Article {n}", gist="", author="Writer", source="Pub",
                url=f"https://medium.com/@w/article-{n}-26b9ceed44{n:02d}", published="2026-01-02", saved="")


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.page = tempfile.mkdtemp()
        json.dump([li(1), li(2)], open(os.path.join(self.d, "linkedin.json"), "w"))
        json.dump([md(1)], open(os.path.join(self.d, "medium.json"), "w"))
        json.dump({}, open(os.path.join(self.d, "posts.json"), "w"))
        json.dump({"_pv": {}}, open(os.path.join(self.d, "fulltext.json"), "w"))
        self.env = mock.patch.dict(os.environ, {"OMNISAVE_DATA": self.d})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(shutil.rmtree, self.d, True)
        self.addCleanup(shutil.rmtree, self.page, True)

    def collected(self, items, platform="LinkedIn", mode="new", health=None):
        f = os.path.join(self.d, "c.json")
        json.dump(dict(platform=platform, mode=mode, complete=False, health=health or {"stopped": True}, items=items), open(f, "w"))
        return f

    def sync(self, f):
        with mock.patch("builtins.print"):
            return merge.main(["add", f, "--out", self.page])


class Schema(Base):
    def test_page_library_must_be_arrays(self):
        pr = schema.Problems()
        schema.check_page_library([dict(zip(schema.PAGE_KEYS, ["LinkedIn"] + ["x"] * 8))], pr)
        self.assertFalse(pr.ok)
        self.assertIn("arrays", pr.errors[0])
        pr = schema.Problems()
        schema.check_page_library([["LinkedIn", "t", "", "", "", "https://a", "", "", "Other"]], pr)
        self.assertTrue(pr.ok, pr.errors)

    def test_duplicate_and_wrong_platform_are_errors(self):
        pr = schema.Problems()
        schema.check_platform("LinkedIn", [li(1), li(1), dict(li(3), platform="Medium")], pr)
        self.assertEqual(len(pr.errors), 2)

    def test_counts_never_drop(self):
        self.assertEqual(schema.compare_counts({"LinkedIn": 10}, {"LinkedIn": 10}), [])
        self.assertTrue(schema.compare_counts({"LinkedIn": 10}, {"LinkedIn": 9}))
        self.assertTrue(schema.compare_counts({"LinkedIn": 10}, {"LinkedIn": None}))


class SafeSync(Base):
    def test_good_sync_writes_report_and_snapshot(self):
        self.assertEqual(self.sync(self.collected([dict(li(9), text="new post text")])), 0)
        self.assertEqual(len(json.load(open(os.path.join(self.d, "linkedin.json")))), 3)
        self.assertTrue(schema.check_all(self.d, self.page).ok)
        self.assertEqual(len(safe.list_snaps(self.d)), 1)
        rep = json.load(open(os.path.join(self.d, "sync-reports", os.listdir(os.path.join(self.d, "sync-reports"))[0])))
        self.assertEqual(rep["status"], "ok")
        self.assertEqual(rep["platforms"]["LinkedIn"]["new"], 1)

    def test_bad_page_file_rolls_back_everything(self):
        f = self.collected([dict(li(9))])
        self.sync(self.collected([]))  # a first good build, so the page has a library to protect
        good_page = open(os.path.join(self.page, "library.json")).read()
        real = combine.main

        def broken(out):  # what happened on Dec 5: the page file written as objects
            real(out)
            rows = json.load(open(os.path.join(out, "library.json")))
            json.dump([dict(zip(schema.PAGE_KEYS, r)) for r in rows], open(os.path.join(out, "library.json"), "w"))
        with mock.patch.object(combine, "main", broken):
            self.assertEqual(self.sync(f), 3)
        self.assertEqual(open(os.path.join(self.page, "library.json")).read(), good_page)
        self.assertEqual(len(json.load(open(os.path.join(self.d, "linkedin.json")))), 2)
        reports = sorted(os.listdir(os.path.join(self.d, "sync-reports")))
        self.assertEqual(json.load(open(os.path.join(self.d, "sync-reports", reports[-1])))["status"], "rolled back")

    def test_shrinking_platform_rolls_back(self):
        real = combine.main

        def shrink(out):
            json.dump([li(1)], open(os.path.join(self.d, "linkedin.json"), "w"))
            real(out)
        with mock.patch.object(combine, "main", shrink):
            self.assertEqual(self.sync(self.collected([dict(li(9))])), 3)
        self.assertEqual(len(json.load(open(os.path.join(self.d, "linkedin.json")))), 2)

    def test_broken_data_refuses_to_sync(self):
        open(os.path.join(self.d, "linkedin.json"), "w").write("{not json")
        self.assertEqual(self.sync(self.collected([dict(li(9))])), 2)
        self.assertEqual(safe.list_snaps(self.d), [])

    def test_empty_read_and_signed_out_are_flagged(self):
        o = {"mode": "new", "health": {"signedOut": True, "err": "signed out of LinkedIn"}}
        flags = merge.health_flags("LinkedIn", o, {"read": 0}, 2)
        self.assertTrue(any("signed out" in x for x in flags))
        self.assertTrue(any("read nothing" in x for x in flags))
        flags = merge.health_flags("LinkedIn", {"mode": "new", "health": {}}, {"read": 40}, 2)
        self.assertTrue(any("cut short" in x for x in flags))

    def test_running_twice_is_idempotent(self):
        f = self.collected([dict(li(9)), dict(li(1))])
        self.sync(f)
        first = open(os.path.join(self.d, "linkedin.json")).read()
        self.sync(f)
        self.assertEqual(open(os.path.join(self.d, "linkedin.json")).read(), first)

    def test_snapshots_are_pruned(self):
        for i in range(safe.KEEP + 2):
            p = safe.snapshot(self.d, self.page, label=f"t{i}")
            os.utime(p)
        self.assertLessEqual(len(safe.list_snaps(self.d)), safe.KEEP)

    def test_restore_only_writes_known_files(self):
        snap = safe.snapshot(self.d, self.page)
        json.dump([li(1)], open(os.path.join(self.d, "linkedin.json"), "w"))
        put = safe.restore(snap, self.d, self.page)
        self.assertIn("data/linkedin.json", put)
        self.assertEqual(len(json.load(open(os.path.join(self.d, "linkedin.json")))), 2)


@unittest.skipUnless(shutil.which("node"), "needs node")
class PageLoader(Base):
    """Runs the page's own loader code (from index.html) on the file a sync writes."""

    def test_page_reads_what_the_sync_writes(self):
        self.assertEqual(self.sync(self.collected([dict(li(9))])), 0)
        html = open(PAGE, encoding="utf-8").read()
        k = re.search(r'const K=\[[^\]]+\];', html).group(0)
        fold = re.search(r'^const fold=.*$', html, re.M).group(0)
        m = re.search(r'all=data\.map\(\(a,ix\)=>\{.*?return r;\}\);', html, re.S)
        self.assertIsNotNone(m, "the page's loader line moved; update this test")
        js = f"""
const fs=require('fs');const data=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const when=()=>({{}}),hk=s=>s;let all;{k}
{fold}
{m.group(0)}
const bad=all.filter(r=>!['LinkedIn','Medium','Substack','Instagram','X'].includes(r.platform)||!(r.title||r.url));
console.log(JSON.stringify({{n:all.length,bad:bad.length,first:all[0]}}));"""
        p = os.path.join(self.page, "loader.js")
        open(p, "w").write(js)
        out = json.loads(subprocess.run(["node", p, os.path.join(self.page, "library.json")],
                                        capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out["n"], 4)
        self.assertEqual(out["bad"], 0)
        self.assertEqual(out["first"]["title"], "Post 9")
        self.assertTrue(out["first"]["url"].startswith("https://www.linkedin.com/"))


if __name__ == "__main__":
    unittest.main()
