"""The fully local option: a small model through Ollama writes cited answers.

A stand-in Ollama server (same /api/tags and streaming /api/chat as the real one) runs on a
free port, so these tests need neither Ollama nor a model. They check the command line
(`ask --local`, `local`), the library page's /api/model and /api/sample endpoints, their
guard against other sites, and the page's own localSample() run in Node against them.
"""
import contextlib, io, json, os, re, shutil, subprocess, sys, tempfile, threading, unittest, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'omnisave'))
import cli, local_model  # noqa: E402

PAGE = ROOT / 'apps' / 'omnisave-web' / 'index.html'


class FakeOllama(BaseHTTPRequestHandler):
    pulled = ['llama3.2:3b', 'qwen2.5:1.5b']
    seen = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == '/api/tags':
            b = json.dumps({'models': [{'name': n} for n in self.pulled]}).encode()
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.end_headers()
            self.wfile.write(b)
        else:
            self.send_response(404); self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        FakeOllama.seen.append(body)
        if body['model'] not in self.pulled:
            self.send_response(404); self.end_headers()
            self.wfile.write(json.dumps({'error': f"model '{body['model']}' not found"}).encode())
            return
        reply = '{"kind":"ask","q":["rag evaluation recall"]}' if body.get('format') == 'json' else \
            'Measure retrieval recall first, then faithfulness [1].'
        self.send_response(200); self.send_header('Content-Type', 'application/x-ndjson'); self.end_headers()
        for piece in re.findall(r'.{1,12}', reply):
            self.wfile.write((json.dumps({'message': {'role': 'assistant', 'content': piece}, 'done': False}) + '\n').encode())
        self.wfile.write((json.dumps({'message': {'content': ''}, 'done': True, 'done_reason': 'stop'}) + '\n').encode())


def start(handler):
    srv = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class LocalModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.data = os.path.join(cls.tmp, 'demo')
        cli.demo(cls.data)
        cls.ollama = start(FakeOllama)
        cls.env = {'OMNISAVE_DATA': cls.data, 'OLLAMA_HOST': f'http://127.0.0.1:{cls.ollama.server_port}'}
        cls.old = {k: os.environ.get(k) for k in cls.env}
        os.environ.update(cls.env)
        cls.site = cli.build_site(cls.data)
        cls.page = start(cli.handler_for(cls.site, 'llama3.2:3b'))
        cls.base = f'http://127.0.0.1:{cls.page.server_port}'

    @classmethod
    def tearDownClass(cls):
        for srv in (cls.ollama, cls.page):
            srv.shutdown(); srv.server_close()
        for k, v in cls.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_status(self):
        ok, msg = local_model.status('llama3.2:3b')
        self.assertTrue(ok, msg)
        ok, msg = local_model.status('mistral:7b')
        self.assertFalse(ok)
        self.assertIn('ollama pull mistral:7b', msg)

    def test_status_when_ollama_is_not_running(self):
        os.environ['OLLAMA_HOST'] = 'http://127.0.0.1:9'
        try:
            ok, msg = local_model.status()
        finally:
            os.environ['OLLAMA_HOST'] = self.env['OLLAMA_HOST']
        self.assertFalse(ok)
        self.assertIn('https://ollama.com', msg)

    def test_answer_cites_and_lists_sources(self):
        FakeOllama.seen.clear()
        pieces = []
        out = local_model.answer('how do I evaluate a RAG system', 'llama3.2:3b', pieces.append)
        self.assertIn('[1]', out)
        self.assertIn('Sources:\n[1] Five ways to evaluate a RAG system https://example.com/demo/rag-evals', out)
        self.assertEqual(''.join(pieces).strip(), out.strip())
        prompt = FakeOllama.seen[-1]['messages'][0]['content']
        self.assertIn('Use only the numbered passages', prompt)
        self.assertIn('Start with 30 real questions', prompt)   # the passage text went to the model

    def test_nothing_matched_skips_the_model(self):
        FakeOllama.seen.clear()
        out = local_model.answer('zeppelin maintenance schedules', 'llama3.2:3b')
        self.assertIn('Nothing in the saves matches', out)
        self.assertEqual(FakeOllama.seen, [])

    def test_cli(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cli.main(['ask', '--local', 'evaluate', 'RAG']), 0)
            self.assertEqual(cli.main(['local']), 0)
        self.assertIn('faithfulness [1]', buf.getvalue())
        self.assertIn('Ready: llama3.2:3b', buf.getvalue())
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(['ask', '--model', 'phi3:mini', 'RAG']), 3)
        self.assertIn('ollama pull phi3:mini', err.getvalue())

    def post(self, body, headers):
        req = urllib.request.Request(self.base + '/api/sample', data=json.dumps(body).encode(), headers=headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, [json.loads(x) for x in r.read().decode().splitlines() if x.strip()]
        except urllib.error.HTTPError as e:
            return e.code, None

    def test_page_endpoints(self):
        with urllib.request.urlopen(self.base + '/api/model') as r:
            self.assertEqual(json.load(r), {'model': 'llama3.2:3b', 'local': True, 'ready': True, 'note': ''})
        code, events = self.post({'messages': [{'role': 'user', 'content': 'hi'}]}, {'Content-Type': 'application/json'})
        self.assertEqual(code, 200)
        self.assertEqual(''.join(e.get('t', '') for e in events), 'Measure retrieval recall first, then faithfulness [1].')
        self.assertEqual(events[-1], {'done': True, 'truncated': False})
        code, events = self.post({'prompt': 'x', 'json': True}, {'Content-Type': 'application/json'})
        self.assertEqual(json.loads(''.join(e.get('t', '') for e in events))['kind'], 'ask')

    def test_other_sites_are_refused(self):
        ok = {'Content-Type': 'application/json'}
        self.assertEqual(self.post({'prompt': 'x'}, dict(ok, Origin='https://evil.example'))[0], 403)
        self.assertEqual(self.post({'prompt': 'x'}, dict(ok, Host='evil.example:8765'))[0], 403)   # DNS rebinding
        self.assertEqual(self.post({'prompt': 'x'}, {'Content-Type': 'text/plain'})[0], 403)        # a plain form post
        self.assertEqual(self.post({'prompt': 'x'}, dict(ok, Origin=f'http://localhost:{self.page.server_port}'))[0], 200)

    def test_page_reports_a_model_that_is_not_pulled(self):
        srv = start(cli.handler_for(self.site, 'mistral:7b'))
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{srv.server_port}/api/model') as r:
                m = json.load(r)
        finally:
            srv.shutdown(); srv.server_close()
        self.assertEqual((m['local'], m['ready']), (True, False))
        self.assertIn('mistral:7b is not pulled', m['note'])

    def test_page_without_a_model_offers_none(self):
        srv = start(cli.handler_for(self.site, None))
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{srv.server_port}/api/model') as r:
                self.assertEqual(json.load(r)['local'], False)
        finally:
            srv.shutdown(); srv.server_close()

    @unittest.skipUnless(shutil.which('node'), 'node not installed')
    def test_page_local_sample_in_node(self):
        src = PAGE.read_text(encoding='utf-8')
        fn = src[src.index('async function localSample()'):src.index('let LOCALM="",LOCALNOTE="";')] + 'let LOCALM="",LOCALNOTE="";'
        prog = (f'globalThis.location={{protocol:"http:",hostname:"127.0.0.1"}};const B={json.dumps(self.base)};'
                'const F=globalThis.fetch;globalThis.fetch=(u,o)=>F(B+u,o);' + fn +
                '(async()=>{const s=await localSample();const seen=[];'
                'const r=await s([{role:"user",content:"q"}],{onText:({text})=>seen.push(text)});'
                'const j=await s.json("give json",{});'
                'console.log(JSON.stringify({local:s.local,model:LOCALM,text:r.text,truncated:r.truncated,streamed:seen.length,kind:j.kind}))})()')
        out = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        got = json.loads(out.stdout)
        self.assertEqual(got['text'], 'Measure retrieval recall first, then faithfulness [1].')
        self.assertTrue(got['local'])
        self.assertEqual(got['model'], 'llama3.2:3b')
        self.assertGreater(got['streamed'], 1)
        self.assertEqual(got['kind'], 'ask')


if __name__ == '__main__':
    unittest.main()
