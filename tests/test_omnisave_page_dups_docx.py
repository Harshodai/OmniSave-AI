"""Checks two page features run in Node: folding repeated saves, and the Word export.

The functions are taken from apps/omnisave-web/index.html, so the test follows the
page as it changes. The records here are made up; no saves data is in the repo.
Skipped when Node is not installed.
"""
import io
import json
import shutil
import subprocess
import unittest
import zipfile
import xml.dom.minidom
from pathlib import Path

PAGE = Path(__file__).resolve().parents[1] / "apps" / "omnisave-web" / "index.html"


def page_slice(src, start, end_marker):
    i = src.index(start)
    j = src.index(end_marker, i)
    return src[i:j]


def run_node(prog):
    out = subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True).stdout
    return out


RECORDS = [
    # 0 and 1: the same LinkedIn text reshared under two links
    {"platform": "LinkedIn", "title": "Exactly-once semantics in Kafka, explained",
     "gist": "Kafka exactly-once guarantees stop at its boundary, so side effects need an outbox.",
     "author": "Ravi S", "url": "https://www.linkedin.com/feed/update/urn:li:activity:1"},
    {"platform": "LinkedIn", "title": "Exactly-once semantics in Kafka, explained",
     "gist": "Kafka exactly-once guarantees stop at its boundary, so side effects need an outbox.",
     "author": "Someone else", "url": "https://www.linkedin.com/feed/update/urn:li:activity:2"},
    # 2: same title, different text: not a repeat
    {"platform": "LinkedIn", "title": "Exactly-once semantics in Kafka, explained",
     "gist": "A completely different post that only shares its headline with the other two.",
     "author": "Ravi S", "url": "https://www.linkedin.com/feed/update/urn:li:activity:3"},
    # 3 and 4: the same link saved twice, once with a tracking query
    {"platform": "Medium", "title": "Eval systems", "gist": "", "author": "",
     "url": "https://medium.com/@a/eval-systems-123"},
    {"platform": "Medium", "title": "Eval systems", "gist": "", "author": "",
     "url": "https://medium.com/@a/eval-systems-123?source=list"},
    # 5 and 6: Instagram posts with a generic title are never matched by title
    {"platform": "Instagram", "title": "Photo by someone on December 1",
     "gist": "A caption long enough to count as text for matching purposes here.", "author": "",
     "url": "https://www.instagram.com/p/AAA/"},
    {"platform": "Instagram", "title": "Photo by someone on December 1",
     "gist": "A caption long enough to count as text for matching purposes here.", "author": "",
     "url": "https://www.instagram.com/p/BBB/"},
]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class DuplicateFolding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = PAGE.read_text(encoding="utf-8")
        cls.js = page_slice(src, "let DUP=new Map()", "const VIEWS=")

    def fold(self, marks):
        prog = (
            "function hk(s){let h=2166136261;for(let i=0;i<s.length;i++){h^=s.charCodeAt(i);h=Math.imul(h,16777619)}return(h>>>0).toString(36)}"
            f"const all={json.dumps(RECORDS)}.map((r,i)=>({{...r,_i:i,_k:hk(r.url||r.platform+'|'+r.title)}}));"
            "const U={reads:{},state:{},notes:{},tags:{}};const FT={m:{}};"
            + self.js
            + f"const M={json.dumps(marks)};"
            "for(const [i,kind,val] of M){const k=all[i]._k;if(kind==='note')U.notes[k]={k,t:val};else U[kind][k]=val}"
            "dupBuild();"
            "const keeperOf=i=>{const k=all[i]._k;return ALIAS.get(k)||k};"
            "const idx=k=>all.findIndex(r=>r._k===k);"
            "console.log(JSON.stringify({hidden:[...HIDE].sort(),"
            "groups:new Set([...DUP.values()]).size,"
            "keep01:idx(keeperOf(0)),keep34:idx(keeperOf(3)),"
            "reads:U.reads[keeperOf(0)]||0,state:U.state[keeperOf(0)]||null,"
            "note:U.notes[keeperOf(0)]?U.notes[keeperOf(0)].k===keeperOf(0):false}))"
        )
        return json.loads(run_node(prog))

    def test_groups_only_true_repeats(self):
        r = self.fold([])
        self.assertEqual(r["groups"], 2)
        self.assertEqual(len(r["hidden"]), 2)
        self.assertNotIn(2, r["hidden"])
        self.assertNotIn(5, r["hidden"])
        self.assertNotIn(6, r["hidden"])

    def test_marks_on_hidden_copy_move_to_keeper(self):
        # Copy 1 holds progress and a note; copy 0 holds a "later" state.
        r = self.fold([[1, "reads", 0.5], [1, "note", "my note"], [0, "state", "l"]])
        self.assertEqual(r["keep01"], 1)  # the copy with progress stays
        self.assertEqual(r["reads"], 0.5)
        self.assertEqual(r["state"], "l")
        self.assertTrue(r["note"])

    def test_link_with_query_is_same_save(self):
        r = self.fold([])
        self.assertIn(r["keep34"], (3, 4))
        self.assertTrue({3, 4} & set(r["hidden"]))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WordExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = PAGE.read_text(encoding="utf-8")
        js = page_slice(src, "const CRC=", "const reTheme=")
        prog = (
            "const ymd=()=>'2026-12-05';"
            "const safeUrl=u=>/^https:\\/\\/[^\\s\"'<>]+$/.test(u||'')?u:'';"
            "const all=[{title:'Post A & <b>',author:'X Y',platform:'LinkedIn',url:'https://www.linkedin.com/feed/update/urn:li:activity:1?a=1&b=2'},"
            "{title:'Article B',author:'',platform:'Medium',url:''}];"
            "const recOf=ci=>ci-1,cite=ci=>ci;"
            + js
            + "const art={_q:'What is the outbox pattern?',_body:'## Short answer\\nUse an **outbox** table.\\n- first point [1]\\n- second point [2]',_used:[1,2]};"
            "answerDocx(art).arrayBuffer().then(b=>process.stdout.write(Buffer.from(b).toString('base64')));"
        )
        import base64
        cls.zip = zipfile.ZipFile(io.BytesIO(base64.b64decode(run_node(prog))))

    def test_zip_is_valid_and_parts_parse(self):
        self.assertIsNone(self.zip.testzip())
        for name in self.zip.namelist():
            if name.endswith(".xml") or name.endswith(".rels"):
                xml.dom.minidom.parseString(self.zip.read(name))

    def test_content(self):
        doc = self.zip.read("word/document.xml").decode("utf-8")
        self.assertIn("What is the outbox pattern?", doc)
        self.assertIn('w:val="Heading1"', doc)
        self.assertIn("<w:b/>", doc)
        self.assertIn("Post A &amp; &lt;b&gt;", doc)
        rels = self.zip.read("word/_rels/document.xml.rels").decode("utf-8")
        self.assertIn('TargetMode="External"', rels)
        self.assertIn("a=1&amp;b=2", rels)
        self.assertEqual(rels.count("hyperlink"), 1)  # the source with no link stays plain text

    def test_normal_is_default_style(self):
        styles = self.zip.read("word/styles.xml").decode("utf-8")
        self.assertIn('w:default="1" w:styleId="Normal"', styles)


if __name__ == "__main__":
    unittest.main()
