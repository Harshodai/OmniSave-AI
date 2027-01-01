"""The library page inside a chat (MCP Apps), on made-up saves: what the server lists and serves.

tests/js/mcp_app_host.test.mjs runs the page's bridge against the official MCP Apps host code;
these checks need only Python.
"""
import base64, gzip, json, os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI = 'ui://omnisave/library'
APPS = {'extensions': {'io.modelcontextprotocol/ui': {'mimeTypes': ['text/html;profile=mcp-app']}}}


class AppTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.tmp.name, 'lib')
        sys.path.insert(0, os.path.join(ROOT, 'tools', 'omnisave'))
        import cli
        cli.demo(self.d)

    def tearDown(self):
        self.tmp.cleanup()

    def rpc(self, caps, *msgs):
        init = {'jsonrpc': '2.0', 'id': 0, 'method': 'initialize',
                'params': {'protocolVersion': '2025-11-25', 'capabilities': caps, 'clientInfo': {'name': 't', 'version': '0'}}}
        p = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'omnisave', 'mcp_server.py'), '--data', self.d],
                           input='\n'.join(json.dumps(m) for m in (init,) + msgs) + '\n',
                           capture_output=True, text=True, timeout=60)
        return {r['id']: r for r in map(json.loads, p.stdout.splitlines())}

    def call(self, i, tool, **args):
        return {'jsonrpc': '2.0', 'id': i, 'method': 'tools/call', 'params': {'name': tool, 'arguments': args}}

    def test_text_only_clients_get_no_page_tools(self):
        r = self.rpc({}, {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'})
        self.assertEqual(len(r[1]['result']['tools']), 10)
        self.assertIn('extensions', r[0]['result']['capabilities'])

    def test_page_clients_get_the_page_tools(self):
        r = self.rpc(APPS, {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'},
                     {'jsonrpc': '2.0', 'id': 2, 'method': 'resources/list'})
        t = {x['name']: x for x in r[1]['result']['tools']}
        self.assertEqual(t['open_library']['_meta']['ui']['resourceUri'], UI)
        self.assertEqual(t['library_file']['_meta']['ui']['visibility'], ['app'])
        res = r[2]['result']['resources'][0]
        self.assertEqual((res['uri'], res['mimeType']), (UI, 'text/html;profile=mcp-app'))

    def test_page_is_the_same_page_with_the_bridge_first(self):
        r = self.rpc(APPS, {'jsonrpc': '2.0', 'id': 1, 'method': 'resources/read', 'params': {'uri': UI}},
                     {'jsonrpc': '2.0', 'id': 2, 'method': 'resources/read', 'params': {'uri': 'ui://nope'}})
        html = r[1]['result']['contents'][0]['text']
        page = open(os.path.join(ROOT, 'apps', 'omnisave-web', 'index.html'), encoding='utf-8').read()
        self.assertTrue(html.endswith(page))
        self.assertLess(html.index('window.claude = {'), html.index('<title>'))
        self.assertEqual(r[1]['result']['contents'][0]['_meta']['ui']['csp']['resourceDomains'][0], 'https://fonts.googleapis.com')
        self.assertIn('error', r[2])

    def test_files_come_whole_in_parts(self):
        ft = json.load(open(os.path.join(self.d, 'fulltext.json')))
        ft['big'] = base64.b64encode(os.urandom(250_000)).decode()   # does not compress: several parts
        json.dump(ft, open(os.path.join(self.d, 'fulltext.json'), 'w'))
        r = self.rpc(APPS, self.call(1, 'library_file', name='fulltext.json'))
        first = json.loads(r[1]['result']['content'][0]['text'])
        self.assertGreater(first['parts'], 2)
        rest = self.rpc(APPS, *[self.call(i, 'library_file', name='fulltext.json', part=i, version=first['version'])
                                for i in range(1, first['parts'])])
        blob = first['data'] + ''.join(json.loads(rest[i]['result']['content'][0]['text'])['data'] for i in range(1, first['parts']))
        self.assertEqual(json.loads(gzip.decompress(base64.b64decode(blob)))['big'], ft['big'])
        for i in range(1, first['parts']):
            self.assertLessEqual(len(rest[i]['result']['content'][0]['text']), 101_000)

    def test_only_page_files_and_a_stale_version_says_so(self):
        r = self.rpc(APPS, self.call(1, 'library_file', name='../../etc/passwd'),
                     self.call(2, 'library_file', name='library.json', part=0, version='old'),
                     self.call(3, 'library_file', name='library.json', part=9))
        self.assertTrue(r[1]['result']['isError'])
        self.assertIn('changed while the page was loading', r[2]['result']['content'][0]['text'])
        self.assertIn('part must be 0 to 0', r[3]['result']['content'][0]['text'])

    def test_open_library_says_what_to_do_without_pages(self):
        r = self.rpc(APPS, self.call(1, 'open_library', query='kafka'))
        out = r[1]['result']
        self.assertEqual(out['structuredContent'], {'query': 'kafka'})
        self.assertIn('./omnisave serve', out['content'][0]['text'])
        self.assertIn('5 saves', out['content'][0]['text'])


if __name__ == '__main__':
    unittest.main()
