"""The word map's tokenizer must match the page's, or questions and passages land in different places."""
import json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'omnisave'))
import semantic  # noqa: E402

SAMPLES = ['Running LinkedIn’s 𝐁𝐨𝐥𝐝 databases, sharded & partitioned!', 'RAG-based agents: memories, caches_and boxes',
           'Café déjà vu 2026 — 10x faster queries', 'How do I save posts that were saved?', 'Naïve C++ and C# on .NET, plus F# notes']


class TokenizerMatchesPage(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'node not installed')
    def test_same_tokens_as_page(self):
        html = open(os.path.join(ROOT, 'apps', 'omnisave-web', 'index.html'), encoding='utf-8').read()
        lines = [l for l in html.split('\n') if re.match(r'(const fold=|const STOPW=|function stem\(|const toks=)', l)]
        self.assertEqual(len(lines), 4, 'tokenizer lines not found in the page')
        js = '\n'.join(lines) + f'\nconsole.log(JSON.stringify({json.dumps(SAMPLES)}.map(toks)))'
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as fh:
            fh.write(js)
        try:
            out = json.loads(subprocess.check_output(['node', fh.name], text=True))
        finally:
            os.unlink(fh.name)
        self.assertEqual(out, [semantic.toks(s) for s in SAMPLES])

    def test_passages_split_long_text(self):
        text = '\n'.join(['word ' * 100] * 6)
        ps = semantic.passages(text, 1300)
        self.assertEqual(len(ps), 3)


class BuildsATable(unittest.TestCase):
    def test_build(self):
        try:
            import sklearn  # noqa: F401
        except ImportError:
            self.skipTest('scikit-learn not installed')
        d = tempfile.mkdtemp()
        lib = [{'platform': 'Medium', 'title': f'Sharding databases part {i}', 'gist': 'partition shard database replica',
                'url': f'https://medium.com/x-{i:08x}', 'topic': 'Data'} for i in range(6)]
        lib += [{'platform': 'Medium', 'title': f'Agent memory {i}', 'gist': 'memory agent recall conversation',
                 'url': f'https://medium.com/y-{i:08x}', 'topic': 'AI'} for i in range(6)]
        json.dump(lib, open(os.path.join(d, 'library.json'), 'w'))
        table, _ = semantic.build(d, dims=4, min_df=1)
        self.assertEqual(table['dims'], 4)
        self.assertIn('shard', table['terms'])
        import base64
        self.assertEqual(len(base64.b64decode(table['vec'])), 4 * len(table['terms']))
        shutil.rmtree(d)


if __name__ == '__main__':
    unittest.main()
