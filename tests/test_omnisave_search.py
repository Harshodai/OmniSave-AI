"""Checks the page's keyword search and search box on a small made-up library.

The search code is taken from apps/omnisave-web/index.html and run in Node, so the
test follows the page as it changes. Skipped when Node is not installed.
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

PAGE = Path(__file__).resolve().parents[1] / "apps" / "omnisave-web" / "index.html"

LIB = [
    ("Substack", "Kubernetes networking explained", "How pods talk to each other", "Ana Ruiz", "Infra"),
    ("Medium", "Naïve Bayes from scratch", "A classifier in 40 lines", "José Álvarez", "ML"),
    ("LinkedIn", "Modern C++ templates in practice", "Concepts and constraints", "Lee Park", "Programming"),
    ("Substack", "Retrieval augmented generation, end to end", "Chunking, embeddings and reranking", "Ana Ruiz", "AI"),
    ("X", "Kafka exactly once delivery", "Idempotent producers and transactions", "@streams", "Data"),
    ("Medium", "Postgres indexes you should know", "B-tree, GIN and BRIN", "Lee Park", "Data"),
]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Search(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = PAGE.read_text(encoding="utf-8")
        cut = lambda a, b: src[src.index(a):src.index(b, src.index(a))]
        recs = [dict(zip(("platform", "title", "gist", "author", "topic"), r)) for r in LIB]
        cls.js = (
            f"var all={json.dumps(recs)};"
            "var A={scope:null},st={q:'',pl:new Set(['LinkedIn','Medium','Substack','Instagram','X']),topic:'',au:'',ids:null};"
            "function inView(){return true};const fmt=String;"
            + cut("const STOPW=", "// One quote-sized line")
            + cut("// The search box:", "// ---------- The shelf")
            + "all.forEach((r,i)=>{r._i=i;r.source='';r._s=fold(r.title+' '+r.gist+' '+r.author+' '+r.topic+' '+r.platform);r._w={t:i}});buildIndex();"
            "const T=i=>all[i].title;"
        )

    def run_js(self, expr):
        out = subprocess.run(["node", "-e", self.js + f"console.log(JSON.stringify({expr}))"],
                             capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def top(self, q):
        return self.run_js(f"search({json.dumps(q)},3).map(T)")[0]

    def box(self, q):
        return self.run_js(f"(st.q={json.dumps(q)},(f=>({{n:f.length,fz:f.fz,t:f.map(r=>r.title)}}))(filtered()))")

    def test_typos_are_forgiven(self):
        self.assertEqual(self.top("kuberntes networking"), "Kubernetes networking explained")
        self.assertEqual(self.top("retreival augmented"), "Retrieval augmented generation, end to end")

    def test_accents_and_symbols(self):
        self.assertEqual(self.top("naive bayes"), "Naïve Bayes from scratch")
        self.assertEqual(self.top("c++ templates"), "Modern C++ templates in practice")

    def test_synonyms(self):
        self.assertEqual(self.top("postgresql indexes"), "Postgres indexes you should know")
        self.assertEqual(self.top("rag"), "Retrieval augmented generation, end to end")

    def test_box_matches_plurals_and_accents(self):
        r = self.box("jose alvarez")
        self.assertEqual(r["t"], ["Naïve Bayes from scratch"])
        self.assertEqual(self.box("producer")["t"], ["Kafka exactly once delivery"])

    def test_box_falls_back_to_closest(self):
        r = self.box("kubrenetes")
        self.assertTrue(r["fz"])
        self.assertIn("Kubernetes networking explained", r["t"])

    def test_box_ignores_filler_words(self):
        self.assertEqual(self.box("the kafka")["t"], ["Kafka exactly once delivery"])


if __name__ == "__main__":
    unittest.main()
