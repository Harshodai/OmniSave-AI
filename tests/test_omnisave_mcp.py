"""The MCP server, the command line and the extension's import path, on made-up saves only."""
import json, os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'omnisave'))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.tmp.name, 'lib')
        self.old = os.environ.get('OMNISAVE_DATA')
        os.environ['OMNISAVE_DATA'] = self.d
        import cli
        cli.demo(self.d)

    def tearDown(self):
        if self.old is None:
            os.environ.pop('OMNISAVE_DATA', None)
        else:
            os.environ['OMNISAVE_DATA'] = self.old
        self.tmp.cleanup()


class ApiTest(Base):
    def test_search_finds_text_and_gives_ids(self):
        import api
        out = api.search_saves('exactly once kafka')
        self.assertIn('Exactly-once in Kafka, explained', out)
        self.assertRegex(out, r'\[[0-9a-z]+\] Medium')

    def test_passages_are_numbered_and_linked(self):
        import api
        out = api.find_passages('how do I evaluate a RAG system?')
        self.assertIn('[1] Five ways to evaluate a RAG system', out)
        self.assertIn('https://example.com/demo/rag-evals', out)
        self.assertIn('retrieval recall', out)

    def test_no_match_says_so(self):
        import api
        self.assertIn('Nothing in the saves matches', api.find_passages('quantum origami'))

    def test_filters(self):
        import api
        self.assertIn('Instagram', api.list_saves(platform='instagram'))
        self.assertNotIn('Medium', api.list_saves(platform='Instagram'))
        with self.assertRaises(ValueError):
            api.list_saves(platform='Mastodon')
        self.assertIn('No saves', api.list_saves(since='1999', until='1999'))

    def test_read_pages_through_text(self):
        import api, store
        sid = store.rec_key({'url': 'https://example.com/demo/rag-evals'})
        self.assertNotIn('more: read_save', api.read_save(sid))
        fp = os.path.join(self.d, 'fulltext.json')
        full = json.load(open(fp))
        full[sid] = 'A long article. ' * 100
        json.dump(full, open(fp, 'w'))
        out = api.read_save(sid, max_chars=500)
        self.assertIn('text 0–', out)
        self.assertIn('more: read_save', out)
        with self.assertRaises(api.NotFound):
            api.read_save('nope')

    def test_index_rebuilds_when_data_changes(self):
        import api, store
        p = os.path.join(self.d, 'library.json')
        lib = json.load(open(p))
        lib.append(dict(lib[0], title='A brand new save about zebras', url='https://example.com/zebras'))
        json.dump(lib, open(p, 'w'))
        os.utime(p, (os.path.getmtime(p) + 5,) * 2)
        self.assertIn('zebras', api.search_saves('zebras'))

    def test_answers_stay_short(self):
        import api
        self.assertLess(len(api.list_saves(limit=50)), api.MAX_CHARS + 200)

    def test_import_an_extension_export(self):
        import api
        export = os.path.join(self.tmp.name, 'omnisave-substack-2026-12-14.json')
        json.dump({'platform': 'Substack', 'mode': 'new', 'complete': False, 'health': {},
                   'items': [{'platform': 'Substack', 'key': 'example.com/p/birthday', 'url': 'https://example.com/p/birthday',
                              'title': 'Shipping on your birthday', 'gist': 'Open source it', 'author': 'Demo',
                              'source': 'Demo', 'published': '2026-12-14', 'saved': '2026-12-14',
                              'text': 'Release notes, a demo and a README beat a perfect feature list.'}]},
                  open(export, 'w'))
        out = api.import_saves([export])
        self.assertIn('Imported 1 file', out)
        self.assertIn('Substack: read 1, 1 new', out)
        self.assertIn('Shipping on your birthday', api.search_saves('birthday'))
        self.assertIn('README beat', api.find_passages('what beats a perfect feature list'))


    def test_import_skips_files_that_are_not_exports(self):
        import api
        bad = os.path.join(self.tmp.name, 'omnisave-notes-2026-12-14.json')
        open(bad, 'w').write('{"hello": 1}')
        broken = os.path.join(self.tmp.name, 'omnisave-x-2026-12-14.json')
        open(broken, 'w').write('{not json')
        with self.assertRaises(ValueError) as e:
            api.import_saves([bad, broken])
        self.assertIn('Skipped omnisave-notes-2026-12-14.json: not an OmniSave export or library zip.', str(e.exception))
        self.assertIn('Nothing imported.', str(e.exception))
        self.assertNotIn('Traceback', str(e.exception))


class McpTest(Base):
    def rpc(self, *msgs):
        p = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'omnisave', 'mcp_server.py')],
                           input='\n'.join(json.dumps(m) for m in msgs) + '\n', capture_output=True, text=True,
                           env=dict(os.environ), timeout=60)
        return {r['id']: r for r in map(json.loads, p.stdout.splitlines())}

    def test_handshake_list_and_call(self):
        r = self.rpc({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 't', 'version': '0'}}},
                     {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                     {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
                     {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'find_passages', 'arguments': {'question': 'kafka transactions'}}},
                     {'jsonrpc': '2.0', 'id': 4, 'method': 'tools/call', 'params': {'name': 'list_saves', 'arguments': {'platform': 'Nope'}}},
                     {'jsonrpc': '2.0', 'id': 5, 'method': 'nope'})
        self.assertEqual(r[1]['result']['protocolVersion'], '2025-06-18')
        self.assertEqual(r[1]['result']['serverInfo']['name'], 'omnisave')
        names = [t['name'] for t in r[2]['result']['tools']]
        self.assertEqual(len(names), 12)
        for t in r[2]['result']['tools']:
            self.assertNotIn('fn', t)
            self.assertEqual(t['inputSchema']['type'], 'object')
        self.assertIn('Exactly-once in Kafka', r[3]['result']['content'][0]['text'])
        self.assertTrue(r[4]['result']['isError'])
        self.assertEqual(r[5]['error']['code'], -32601)
        self.assertNotIn(None, r)   # notifications get no reply

    def test_unknown_protocol_gets_ours(self):
        r = self.rpc({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '1999-01-01'}})
        self.assertEqual(r[1]['result']['protocolVersion'], '2025-11-25')


class ExtensionTest(unittest.TestCase):
    def test_collector_copy_matches(self):
        a = open(os.path.join(ROOT, 'tools', 'omnisave', 'sync', 'collect.js'), encoding='utf-8').read()
        b = open(os.path.join(ROOT, 'extension', 'collect.js'), encoding='utf-8').read()
        self.assertEqual(a, b, 'copy tools/omnisave/sync/collect.js to extension/collect.js')

    def test_manifest_asks_for_little(self):
        m = json.load(open(os.path.join(ROOT, 'extension', 'manifest.json')))
        self.assertEqual(m['manifest_version'], 3)
        self.assertEqual(sorted(m['permissions']), ['activeTab', 'scripting'])
        self.assertNotIn('host_permissions', m)


if __name__ == '__main__':
    unittest.main()
