"""Tests for tools/omnisave/sync/run.py: small collectors, results read from a transcript, one-call ingest. Made-up records only."""
import contextlib, io, json, os, shutil, subprocess, sys, tempfile, unittest
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "omnisave"))
sys.path.insert(0, os.path.join(ROOT, "tools", "omnisave", "sync"))
import keys  # noqa: E402
import run  # noqa: E402

SRC = open(os.path.join(ROOT, "tools", "omnisave", "sync", "collect.js"), encoding="utf-8").read()
SITES = ["LinkedIn", "Medium", "Substack", "Instagram", "X"]


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def block(platform, items, at=None, part=0, of=1):
    head = dict(platform=platform, mode="new", complete=False, part=part, of=of, collectedAt=at or now(),
                health=dict(stopped=True, pages=1, read=len(items)))
    pid = platform[:2].upper() + str(part)
    return "OSBEGIN " + pid + "\n" + json.dumps(head) + "\n" + "\n".join(json.dumps(i) for i in items) + "\nOSEND " + pid


def tool_result(text):
    return json.dumps({"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "content": [{"type": "text", "text": text}]}]}})


class Collectors(unittest.TestCase):
    def test_each_site_gets_only_its_own_reader(self):
        for p in SITES:
            js = run.slim_collector(SRC, p)
            self.assertIn(f"C.{p} = ", js)
            for o in SITES:
                if o != p:
                    self.assertNotIn(f"C.{o} = ", js)
            self.assertNotIn("download()", js)
            self.assertIn("async wait(", js)
            self.assertLess(len(js), 15000 if p == "X" else 10500, p)

    def test_collectors_parse(self):
        if not shutil.which("node"):
            self.skipTest("node not installed")
        with tempfile.TemporaryDirectory() as t:
            for p in SITES:
                f = os.path.join(t, p + ".js")
                open(f, "w").write("(async () => {\n" + run.slim_collector(SRC, p) + "\nawait OMNI.wait(1)\n})")
                subprocess.run(["node", "--check", f], check=True)

    def test_compact_result_in_node(self):
        """wait() returns new saves in full and known ones as key and link, as merge.py reads them."""
        if not shutil.which("node"):
            self.skipTest("node not installed")
        prog = r"""
const src = require('fs').readFileSync(process.argv[1], 'utf8');
global.window = global; global.location = { hostname: 'substack.com', pathname: '/inbox/saved' };
global.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
global.DOMParser = class { parseFromString(h) { return { querySelectorAll: () => [], body: { textContent: h.replace(/<[^>]+>/g, '') } }; } };
const posts = [{ id: 1, publication_id: 9, title: 'New one', canonical_url: 'https://a.substack.com/p/new-one', post_date: '2026-12-01' },
               { id: 2, publication_id: 9, title: 'Old one', canonical_url: 'https://a.substack.com/p/old-one', post_date: '2026-11-01' }];
global.fetch = async u => ({ ok: true, status: 200, headers: { get: () => null },
  json: async () => /by-id\/1/.test(u) ? { post: { body_html: '<p>' + 'Body. '.repeat(20) + '</p>' } }
    : { posts, publications: [{ id: 9, name: 'Pub' }], inboxItems: posts.map(p => ({ post_id: p.id })), more: false } });
eval(src);
OMNI.start({ mode: 'new', known: ['a.substack.com/p/old-one'], stopAfter: 1, delay: 0 });
OMNI.wait(10).then(r => console.log(r));
"""
        out = subprocess.run(["node", "-e", prog, os.path.join(ROOT, "tools", "omnisave", "sync", "collect.js")],
                             capture_output=True, text=True, timeout=60)
        out = out.stdout + out.stderr
        self.assertTrue(out.startswith("OSBEGIN SU0\n"), out[:300])
        lines = out.strip().split("\n")
        items = [json.loads(l) for l in lines[2:-1]]
        old = [i for i in items if i["key"] == "a.substack.com/p/old-one"]
        self.assertEqual(old, [{"key": "a.substack.com/p/old-one", "url": "https://a.substack.com/p/old-one"}])
        new = [i for i in items if i["key"] == "a.substack.com/p/new-one"][0]
        self.assertEqual(new["title"], "New one")
        self.assertIn("Body.", new["text"])


class Transcript(unittest.TestCase):
    def test_newest_copy_of_each_part_from_tool_results_only(self):
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "s.jsonl")
            old = block("Medium", [{"key": "m1", "url": "https://medium.com/p/m1"}], at="2026-01-01T00:00:00.000Z")
            first = block("Medium", [{"key": "m2", "url": "https://medium.com/p/m2"}], at="2026-12-07T01:00:00.000Z")
            second = block("Medium", [{"key": "m3", "url": "https://medium.com/p/m3"}], at="2026-12-07T02:00:00.000Z")
            mine = json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": second.replace("m3", "zz")}]}})
            open(f, "w").write("\n".join([tool_result(old), tool_result(second), tool_result("noise\n" + first), mine]) + "\n")
            got = run.find_blocks([f], "2026-12-06T00:00:00")
            self.assertEqual(list(got), [("Medium", 0)])
            self.assertIn('"m3"', got[("Medium", 0)][1])


class Ingest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        recs = {
            "linkedin": dict(platform="LinkedIn", title="Post", url="https://www.linkedin.com/feed/update/urn:li:activity:7400000000000000001"),
            "medium": dict(platform="Medium", title="Story", url="https://medium.com/@a/story-26b9ceed44f1"),
            "substack": dict(platform="Substack", title="Issue", url="https://a.substack.com/p/old-one"),
            "instagram": dict(platform="Instagram", title="Reel", url="https://www.instagram.com/p/AbC_1/"),
            "x": dict(platform="X", title="Like", url="https://x.com/someone/status/123456789"),
        }
        for f, r in recs.items():
            r = dict(dict(gist="", author="", source="", published="", saved=""), **r)
            json.dump([r], open(os.path.join(self.d, f + ".json"), "w"))
        json.dump({}, open(os.path.join(self.d, "posts.json"), "w"))
        json.dump({"_pv": {}}, open(os.path.join(self.d, "fulltext.json"), "w"))
        self.env = os.environ.get("OMNISAVE_DATA")
        os.environ["OMNISAVE_DATA"] = self.d

    def tearDown(self):
        if self.env is None:
            os.environ.pop("OMNISAVE_DATA", None)
        else:
            os.environ["OMNISAVE_DATA"] = self.env
        shutil.rmtree(self.d, ignore_errors=True)

    def ingest(self, f):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = run.ingest(self.d, 12, [f], False)
        return rc, buf.getvalue()

    def test_one_call_merges_rebuilds_and_lists_changed_files(self):
        f = os.path.join(self.d, "s.jsonl")
        items = [dict(key="a.substack.com/p/new-one", url="https://a.substack.com/p/new-one", title="New one",
                      text="A body that is long enough to keep. " * 3),
                 dict(key="a.substack.com/p/old-one", url="https://a.substack.com/p/old-one")]
        open(f, "w").write(tool_result(block("Substack", items)) + "\n")
        rc, out = self.ingest(f)
        self.assertEqual(rc, 0, out)
        self.assertIn("Substack: read 2, 1 new", out)
        self.assertNotIn("Data engineering", out)            # combine's topic table stays out
        self.assertIn("page files changed: index.html, library.json", out)
        page = json.load(open(os.path.join(self.d, "site", "library.json")))
        self.assertEqual(len(page), 6)
        # a made-up library this small is too small for search by meaning: the run says so and goes on
        self.assertTrue(os.path.exists(os.path.join(self.d, "site", "semantic.json")) or "not rebuilt" in out, out)
        with contextlib.redirect_stdout(io.StringIO()):
            run.main(["published"])
        rc, out = self.ingest(f)
        self.assertIn("Substack: read 2, 0 new", out)
        self.assertIn("page files changed: none", out)

    def test_nothing_found_says_so(self):
        f = os.path.join(self.d, "s.jsonl")
        open(f, "w").write(tool_result("no results here") + "\n")
        rc, out = self.ingest(f)
        self.assertEqual(rc, 1)
        self.assertIn("No collector results", out)


if __name__ == "__main__":
    unittest.main()
