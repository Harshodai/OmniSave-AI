"""Getting a save's contents back in every app: broken characters, honest answers about what is stored,
moving a whole library between computers, `omnisave doctor`, and the read-only web address. Made-up saves only."""
import io, json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'omnisave'))

RAG = 'https://example.com/demo/rag-evals'
LI = 'https://www.linkedin.com/feed/update/urn:li:activity:7000000000000000001'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, 'home')
        os.makedirs(os.path.join(self.home, 'Downloads'))
        self.d = os.path.join(self.home, '.omnisave')
        self.env = {k: os.environ.get(k) for k in ('OMNISAVE_DATA', 'HOME', 'USERPROFILE')}
        os.environ.update(OMNISAVE_DATA=self.d, HOME=self.home, USERPROFILE=self.home)
        import cli
        cli.demo(self.d)

    def tearDown(self):
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def key(self, url):
        import store
        return store.rec_key({'url': url})

    def edit(self, name, fn):
        p = os.path.join(self.d, name)
        obj = json.load(open(p, encoding='utf-8'))
        res = fn(obj)
        obj = obj if res is None else res
        json.dump(obj, open(p, 'w', encoding='utf-8'))


class BrokenCharacters(Base):
    """A site's title cut through an emoji leaves half of it (a lone surrogate). JSON holds it; UTF-8 can't."""

    def test_index_and_answers_survive_half_an_emoji(self):
        import api, mcp_server
        self.edit('posts.json', lambda p: dict(p, **{self.key(LI): 'Three habits \ud835 that made me better'}))
        self.edit('linkedin.json', lambda rs: [dict(r, title=r['title'] + ' \ud835') for r in rs])
        out = api.read_save(self.key(LI))
        self.assertIn('Three habits  that made me better', out)
        reply = mcp_server.dump({'text': 'x \ud835 y'})
        reply.encode('utf-8')   # would raise if the half character were still there
        buf = io.StringIO()
        mcp_server.serve(io.StringIO(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {
            'name': 'read_save', 'arguments': {'id': self.key(LI)}}}) + '\n'), buf)
        buf.getvalue().encode('utf-8')
        self.assertIn('Three habits', json.loads(buf.getvalue())['result']['content'][0]['text'])


class WhatIsStored(Base):
    def test_lines_say_what_is_stored(self):
        import api
        out = api.list_saves()
        self.assertRegex(out, r'Medium · .* · full text, [\d,]+ chars')
        self.assertRegex(out, r'LinkedIn · .* · text, [\d,]+ chars')

    def test_no_text_says_so_and_does_not_send_the_model_to_the_link(self):
        import api
        self.edit('fulltext.json', lambda f: {k: v for k, v in f.items() if k != self.key(RAG)})
        out = api.read_save(self.key(RAG))
        self.assertIn('title and summary only', out)
        self.assertNotIn('Open the link', out)
        self.assertIn('opening the link will not help', out)

    def test_preview_and_short_post_are_marked_as_the_whole_text(self):
        import api
        self.edit('fulltext.json', lambda f: dict(f, _pv={self.key(RAG): True}))
        self.assertIn('paywalled preview, which is all OmniSave has', api.read_save(self.key(RAG)))
        self.assertIn('Pictures, videos and attached documents', api.read_save(self.key(LI)))

    def test_offset_past_the_end(self):
        import api
        self.assertIn('past its end', api.read_save(self.key(RAG), offset=10**6))

    def test_server_tells_the_model_not_to_browse(self):
        import mcp_server
        self.assertIn("Don't open a save's link in a browser", mcp_server.INSTRUCTIONS)


class MovingALibrary(Base):
    def test_export_then_import_into_an_empty_library(self):
        import bundle, store
        z = bundle.export_bundle(out=os.path.join(self.tmp.name, 'omnisave-library-2026-12-21.zip'))
        other = os.path.join(self.tmp.name, 'other')
        out = bundle.import_bundle(z, other)
        self.assertIn('5 new saves', out)
        db = store.connect(other)
        self.assertEqual(db.execute('SELECT COUNT(*), SUM(text_len > 0) FROM saves').fetchone()[:], (5, 5))

    def test_merge_keeps_local_saves_and_the_longer_text(self):
        import bundle, store
        z = os.path.join(self.tmp.name, 'omnisave-library-x.zip')
        longer = 'Start with 30 real questions. ' * 40
        new = {'platform': 'Substack', 'title': 'A save only the zip has', 'gist': '', 'author': 'Z', 'source': 'N',
               'url': 'https://example.com/only-in-zip', 'published': '2026-12-20', 'saved': ''}
        with zipfile.ZipFile(z, 'w') as zf:
            zf.writestr('substack.json', json.dumps([new]))
            zf.writestr('fulltext.json', json.dumps({self.key(RAG): longer, self.key(new['url']): 'Zip text.', '_pv': {}}))
            zf.writestr('../../evil.json', '{}')                 # never written anywhere
            zf.writestr('meta.json', json.dumps({'collected': '2099-01-01'}))
        self.edit('substack.json', lambda rs: rs)   # the demo's own Substack save stays
        out = bundle.import_bundle(z)
        self.assertIn('1 new save,', out)
        db = store.connect(self.d)
        self.assertEqual(db.execute('SELECT COUNT(*) FROM saves').fetchone()[0], 6)
        self.assertEqual(store.text_of(self.d, self.key(RAG), 'Substack'), longer)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, 'evil.json')))
        self.assertEqual(json.load(open(os.path.join(self.d, 'meta.json')))['collected'], '2099-01-01')

    def test_a_broken_zip_changes_nothing(self):
        import bundle, store
        z = os.path.join(self.tmp.name, 'omnisave-library-bad.zip')
        with zipfile.ZipFile(z, 'w') as zf:
            zf.writestr('posts.json', '{not json')
        before = open(os.path.join(self.d, 'posts.json'), encoding='utf-8').read()
        with self.assertRaises(ValueError):
            bundle.import_bundle(z)
        self.assertEqual(open(os.path.join(self.d, 'posts.json'), encoding='utf-8').read(), before)

    def test_import_saves_picks_up_a_library_zip_in_downloads(self):
        import api, bundle
        other = os.path.join(self.tmp.name, 'other')
        os.environ['OMNISAVE_DATA'] = other
        msg = api.list_saves()
        self.assertIn('empty', msg)
        self.assertNotIn('library file in Downloads', msg)
        z = bundle.export_bundle(self.d, os.path.join(self.home, 'Downloads', 'omnisave-library-2026-12-21.zip'))
        self.assertIn('library file in Downloads', api.find_passages('rag'))
        self.assertIn('Imported omnisave-library-2026-12-21.zip', api.import_saves())
        self.assertIn('Five ways to evaluate a RAG system', api.find_passages('evaluate rag'))
        self.assertIn('No new export files', api.import_saves())
        self.assertTrue(os.path.exists(z))

    def test_stats_warn_when_text_is_missing_or_old(self):
        import api
        self.edit('fulltext.json', lambda f: {})
        self.edit('posts.json', lambda f: {})
        self.edit('meta.json', lambda m: {'collected': '2020-01-01'})
        out = api.library_stats()
        self.assertIn('! Only 0 of 5 saves have their text', out)
        self.assertIn('days ago', out)


class Doctor(Base):
    def test_finds_an_app_reading_an_empty_folder_and_passes_a_good_one(self):
        import doctor, setup_clients
        cfg = os.path.join(self.home, '.cursor', 'mcp.json')
        os.makedirs(os.path.dirname(cfg))
        json.dump({'mcpServers': {'omnisave': setup_clients.entry(os.path.join(self.tmp.name, 'empty'))}}, open(cfg, 'w'))
        text, ok = doctor.run(self.d, home=self.home)
        self.assertFalse(ok)
        self.assertIn('reads an empty library', text)
        json.dump({'mcpServers': {'omnisave': setup_clients.entry(self.d)}}, open(cfg, 'w'))
        text, ok = doctor.run(self.d, home=self.home)
        self.assertTrue(ok, text)
        self.assertIn('started it and got "5 saves', text)

    def test_says_when_no_app_is_connected_or_a_path_is_gone(self):
        import doctor
        text, ok = doctor.run(self.d, home=self.home, start_apps=False)
        self.assertIn('No app has OmniSave', text)
        cfg = os.path.join(self.home, '.cursor', 'mcp.json')
        os.makedirs(os.path.dirname(cfg))
        json.dump({'mcpServers': {'omnisave': {'command': sys.executable, 'args': ['/gone/tools/omnisave/mcp_server.py']}}},
                  open(cfg, 'w'))
        text, ok = doctor.run(self.d, home=self.home)
        self.assertFalse(ok)
        self.assertIn('which is gone', text)


class Remote(Base):
    def setUp(self):
        super().setUp()
        import http.server, remote
        self.secret = remote.secret(self.d)
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), remote.handler_for(self.secret))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.srv.server_address[1]}'

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def post(self, path, body, headers=None):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), method='POST',
                                     headers=dict({'Content-Type': 'application/json',
                                                   'Accept': 'application/json, text/event-stream'}, **(headers or {})))
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.headers, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode()

    def test_secret_is_private_and_stable(self):
        import remote
        self.assertEqual(remote.secret(self.d), self.secret)
        self.assertGreaterEqual(len(self.secret), 40)
        if os.name == 'posix':
            self.assertEqual(os.stat(os.path.join(self.d, 'remote-secret')).st_mode & 0o777, 0o600)
        self.assertNotEqual(remote.secret(self.d, new=True), self.secret)

    def test_read_only_tools_at_the_secret_address(self):
        p = '/mcp/' + self.secret
        code, h, body = self.post(p, {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18'}})
        self.assertEqual(code, 200)
        self.assertTrue(h.get('Mcp-Session-Id'))
        self.assertEqual(self.post(p, {'jsonrpc': '2.0', 'method': 'notifications/initialized'})[0], 202)
        names = [t['name'] for t in json.loads(self.post(p, {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})[2])['result']['tools']]
        self.assertIn('read_save', names)
        self.assertNotIn('import_saves', names)
        self.assertNotIn('library_file', names)
        got = json.loads(self.post(p, {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {
            'name': 'read_save', 'arguments': {'id': self.key(RAG)}}})[2])
        self.assertIn('retrieval recall', got['result']['content'][0]['text'])
        err = json.loads(self.post(p, {'jsonrpc': '2.0', 'id': 4, 'method': 'tools/call', 'params': {'name': 'import_saves'}})[2])
        self.assertIn('Unknown tool', err['error']['message'])
        batch = json.loads(self.post(p, [{'jsonrpc': '2.0', 'id': 5, 'method': 'ping'}, {'jsonrpc': '2.0', 'id': 6, 'method': 'ping'}])[2])
        self.assertEqual([r['id'] for r in batch], [5, 6])

    def test_wrong_address_and_foreign_pages_get_nothing(self):
        ping = {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}
        self.assertEqual(self.post('/mcp/nope', ping)[0], 404)
        self.assertEqual(self.post('/mcp/' + self.secret[:-1], ping)[0], 404)
        self.assertEqual(self.post('/mcp/' + self.secret, ping, {'Origin': 'https://evil.example'})[0], 403)
        self.assertEqual(self.post('/mcp/' + self.secret, ping, {'Origin': 'https://claude.ai'})[0], 200)
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(self.base + '/mcp/' + self.secret, timeout=10)
        self.assertEqual(e.exception.code, 405)


if __name__ == '__main__':
    unittest.main()
