"""omnisave eval: the retrieval benchmark runs, and search does not get worse.

The floors sit a little under today's numbers on the made-up set in tests/fixtures, so a
change that hurts ranking fails here instead of quietly shipping.
"""
import contextlib, io, json, os, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'omnisave'))
import cli  # noqa: E402


class Eval(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get('OMNISAVE_DATA')

    def tearDown(self):
        if self.old is None:
            os.environ.pop('OMNISAVE_DATA', None)
        else:
            os.environ['OMNISAVE_DATA'] = self.old

    def run_eval(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cli.main(['eval', *args]), 0)
        return buf.getvalue()

    def test_numbers(self):
        r = json.loads(self.run_eval('--json'))
        self.assertEqual(r['questions'], 40)
        self.assertEqual(r['by_kind']['direct']['recall@3'], 1.0)
        self.assertGreaterEqual(r['recall@3'], 0.95)
        self.assertGreaterEqual(r['mrr'], 0.85)
        self.assertGreaterEqual(r['by_kind']['paraphrase']['recall@3'], 0.75)
        self.assertLess(r['answer_tokens'], r['library_tokens'])

    def test_report(self):
        out = self.run_eval()
        self.assertIn('| Questions | Count | Recall@1 | Recall@3 | Recall@5 | MRR |', out)
        self.assertIn('Pasting this whole library instead', out)

    def test_own_questions(self):
        import tempfile
        d = tempfile.mkdtemp()
        cli.demo(d)
        os.environ['OMNISAVE_DATA'] = d
        q = os.path.join(d, 'q.jsonl')
        with open(q, 'w') as fh:
            fh.write(json.dumps({'q': 'exactly once kafka', 'expect': 'exactly-once-in-kafka'}) + '\n')
            fh.write(json.dumps({'q': 'waterfall trek', 'expect': 'DEMO0000001', 'platform': 'Instagram'}) + '\n')
        r = json.loads(self.run_eval('--questions', q, '--json'))
        self.assertEqual(r['recall@1'], 1.0)


if __name__ == '__main__':
    unittest.main()
