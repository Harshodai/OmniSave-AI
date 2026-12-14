"""Bad, empty, huge and odd inputs to every tool, command and server: each gets a plain message, never a crash.
Made-up saves only."""
import http.client, json, os, socket, subprocess, sys, tempfile, threading, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'omnisave'))
from test_omnisave_mcp import Base  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def call(name, args):
    import mcp_server
    return mcp_server.handle({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                              'params': {'name': name, 'arguments': args}})


class McpInputs(Base):
    def text(self, name, args):
        r = call(name, args)
        return r.get('isError', False), r['content'][0]['text']

    def test_missing_or_empty_question_is_a_friendly_error(self):
        for name, key in (('search_saves', 'query'), ('find_passages', 'question'), ('read_save', 'id')):
            for args in ({}, {key: ''}, {key: '   '}, {key: None}):
                err, out = self.text(name, args)
                self.assertTrue(err, (name, args))
                self.assertIn(f'it needs {key}', out)
                self.assertNotIn('positional argument', out)

    def test_symbols_only_query(self):
        err, out = self.text('search_saves', {'query': '🙂 ?!'})
        self.assertTrue(err)
        self.assertIn('give some words', out)

    def test_wrong_types_get_plain_messages(self):
        err, out = self.text('list_saves', {'limit': 'abc'})
        self.assertTrue(err)
        self.assertIn('limit should be a whole number', out)
        err, out = self.text('list_saves', {'author': True})
        self.assertTrue(err)
        self.assertIn('author should be text', out)
        err, out = self.text('list_saves', {'sort': 'random'})
        self.assertTrue(err)
        self.assertIn('sort should be one of', out)
        err, out = self.text('import_saves', {'paths': [1, 2]})
        self.assertTrue(err)
        self.assertIn('paths should be a list of file paths', out)

    def test_numbers_are_clamped_and_strings_accepted(self):
        for limit in ('5', 5.0, -5, 10 ** 9):
            err, out = self.text('list_saves', {'limit': limit})
            self.assertFalse(err, (limit, out))
        err, out = self.text('weekly_digest', {'days': 10 ** 12})
        self.assertFalse(err, out)
        err, out = self.text('search_saves', {'query': 'kafka ' * 5000})
        self.assertFalse(err)

    def test_unknown_id_is_an_error_and_a_short_word_matches_nothing(self):
        for key in ('nope', 'a', '%', 'x' * 500):
            err, out = self.text('read_save', {'id': key})
            self.assertTrue(err, key)
            self.assertIn('No save with id', out)
        err, out = self.text('read_save', {'id': 'https://example.com/demo/rag-evals'})
        self.assertFalse(err)
        self.assertIn('evaluate a RAG system', out)

    def test_bad_arguments_and_params_are_rpc_errors(self):
        import mcp_server
        for args in ([1], 'query', 7):
            with self.assertRaises(mcp_server.RpcError) as e:
                call('search_saves', args)
            self.assertEqual(e.exception.code, -32602)
        with self.assertRaises(mcp_server.RpcError) as e:
            mcp_server.handle({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': ['x']})
        self.assertEqual(e.exception.code, -32602)
        r = call('search_saves', None)  # arguments: null counts as {}
        self.assertTrue(r['isError'])

    def test_unexpected_failure_is_reported_not_raised(self):
        import mcp_server
        tool = mcp_server.BY_NAME['list_saves']
        old = tool['fn']

        def boom(**k):
            raise RuntimeError('disk on fire')
        tool['fn'] = boom
        try:
            err, out = self.text('list_saves', {})
        finally:
            tool['fn'] = old
        self.assertTrue(err)
        self.assertIn('unexpected error (RuntimeError: disk on fire)', out)


class ImportInputs(Base):
    def export(self, items, platform='Substack'):
        p = os.path.join(self.tmp.name, f'omnisave-{platform.lower()}-2026-12-14.json')
        json.dump({'platform': platform, 'mode': 'new', 'complete': False, 'health': {}, 'items': items}, open(p, 'w', encoding='utf-8'))
        return p

    def test_bad_entries_are_skipped_and_good_ones_kept(self):
        import api
        good = {'platform': 'Substack', 'key': 'example.com/p/good', 'url': 'https://example.com/p/good',
                'title': 'Ünïcode title ✨ about tea', 'author': 'Demo', 'published': '2026-12-14', 'saved': '2026-12-14'}
        out = api.import_saves([self.export(['a string', 7, {'title': ['list'], 'url': 456}, {'title': 'no link'}, good])])
        self.assertIn('skipped', out)
        self.assertIn('Ünïcode title', api.search_saves('tea'))

    def test_missing_file_and_unknown_platform(self):
        import api
        with self.assertRaises(ValueError) as e:
            api.import_saves([os.path.join(self.tmp.name, 'nope.json')])
        self.assertIn('file not found', str(e.exception))
        with self.assertRaises(ValueError):
            api.import_saves([self.export([], platform='Myspace')])

    def test_cli_exits_2_with_a_message(self):
        p = subprocess.run([sys.executable, os.path.join(ROOT, 'omnisave'), 'import', os.path.join(self.tmp.name, 'nope.json')],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ), timeout=60)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn('file not found', p.stderr + p.stdout)
        self.assertNotIn('Traceback', p.stderr)
        for argv in (['search', ''], ['read', 'a'], ['list', '--platform', 'Myspace']):
            p = subprocess.run([sys.executable, os.path.join(ROOT, 'omnisave')] + argv,
                               capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ), timeout=60)
            self.assertEqual(p.returncode, 2, (argv, p.stdout, p.stderr))
            self.assertNotIn('Traceback', p.stderr)


class SetupInputs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_bom_null_servers_and_second_run(self):
        import setup_clients as sc
        path = os.path.join(self.tmp.name, 'cfg.json')
        with open(path, 'w', encoding='utf-8-sig') as f:
            json.dump({'theme': 'dark', 'mcpServers': {'other': {'command': 'x'}}}, f)
        self.assertTrue(sc.merge_file(path, '/data').startswith('Added'))
        self.assertTrue(sc.merge_file(path, '/data').startswith('Already set up'))
        cfg = json.load(open(path, encoding='utf-8'))
        self.assertEqual(cfg['theme'], 'dark')
        self.assertIn('other', cfg['mcpServers'])
        null = os.path.join(self.tmp.name, 'null.json')
        open(null, 'w', encoding='utf-8').write('{"mcpServers": null}')
        self.assertTrue(sc.merge_file(null, '/data').startswith('Added'))

    def test_data_path_is_made_absolute(self):
        import store
        old = os.environ.get('OMNISAVE_DATA')
        try:
            os.environ['OMNISAVE_DATA'] = ' rel/lib '
            self.assertTrue(os.path.isabs(store.data_dir()))
            os.environ['OMNISAVE_DATA'] = '~/lib'
            self.assertNotIn('~', store.data_dir())
        finally:
            if old is None:
                os.environ.pop('OMNISAVE_DATA', None)
            else:
                os.environ['OMNISAVE_DATA'] = old


class ServeInputs(Base):
    def test_other_hosts_get_403_and_bad_bodies_400(self):
        import cli, http.server
        site = cli.build_site(self.d)
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), cli.handler_for(site, 'demo-model'))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        try:
            def get(path, host):
                c = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
                c.request('GET', path, headers={'Host': host})
                return c.getresponse().status
            self.assertEqual(get('/library.json', f'127.0.0.1:{port}'), 200)
            self.assertEqual(get('/library.json', 'evil.example'), 403)
            self.assertEqual(get('/', 'evil.example'), 403)
            c = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            c.request('POST', '/api/sample', body='[1, 2]', headers={'Host': f'127.0.0.1:{port}', 'Content-Type': 'application/json'})
            self.assertEqual(c.getresponse().status, 400)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_busy_or_bad_port_is_a_plain_error(self):
        import cli
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        s.listen()
        try:
            with self.assertRaises(ValueError) as e:
                cli.serve(self.d, s.getsockname()[1], open_browser=False)
            self.assertIn('is busy or not allowed', str(e.exception))
        finally:
            s.close()
        with self.assertRaises(ValueError):
            cli.serve(self.d, 70000, open_browser=False)


if __name__ == '__main__':
    unittest.main()
