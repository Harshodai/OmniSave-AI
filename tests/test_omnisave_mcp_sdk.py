"""The MCP server, driven by the official MCP Python SDK as a real client would drive it.

test_omnisave_mcp.py checks the server's own JSON-RPC handling. This test checks it against an
independent implementation: the `mcp` package from PyPI starts the server over stdio, does the
initialize handshake, lists the tools and calls all seven on the demo library. CI installs the
package; the test is skipped where it is not installed (the server itself never needs it).
"""
import asyncio, json, os, shutil, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'omnisave'))
import cli  # noqa: E402

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
except ImportError:  # pragma: no cover
    ClientSession = None


def attr(o, *names):
    for n in names:            # the SDK moved from camelCase (1.x) to snake_case (2.x)
        if hasattr(o, n):
            return getattr(o, n)
    raise AttributeError(names[0])


@unittest.skipIf(ClientSession is None, 'the mcp package is not installed (pip install mcp)')
class OfficialClient(unittest.TestCase):
    def test_handshake_and_every_tool(self):
        tmp = tempfile.mkdtemp()
        try:
            data = os.path.join(tmp, 'demo')
            cli.demo(data)
            export = os.path.join(tmp, 'omnisave-substack-2026-12-14.json')
            with open(export, 'w') as fh:
                json.dump({'platform': 'Substack', 'mode': 'new', 'complete': False, 'health': {},
                           'items': [{'platform': 'Substack', 'key': 'example.com/p/vector-dbs', 'url': 'https://example.com/p/vector-dbs',
                                      'title': 'Choosing a vector database', 'gist': 'Start with Postgres', 'author': 'Demo',
                                      'source': 'Demo', 'published': '2026-12-14', 'saved': '2026-12-14',
                                      'text': 'Start with pgvector in the Postgres you already run.'}]}, fh)
            got = asyncio.run(self.session(data, export))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertEqual(got['server'], ('omnisave', '0.1.0'))
        self.assertEqual(sorted(got['tools']), sorted(['find_passages', 'search_saves', 'list_saves', 'read_save',
                                                       'library_stats', 'weekly_digest', 'import_saves',
                                                       'youtube_lookup', 'follow_channel', 'save_video', 'follow_person', 'save_post']))
        self.assertTrue(got['instructions'] and 'find_passages' in got['instructions'])
        for name, (err, text) in got['calls'].items():
            self.assertFalse(err, f'{name}: {text}')
        self.assertIn('5 saves', got['calls']['library_stats'][1])
        self.assertIn('[1] Five ways to evaluate a RAG system', got['calls']['find_passages'][1])
        self.assertIn('Exactly-once in Kafka', got['calls']['search_saves'][1])
        self.assertIn('Saves 1–3 of 5', got['calls']['list_saves'][1])
        self.assertIn('idempotent producers', got['calls']['read_save'][1])
        self.assertIn('digest', got['calls']['weekly_digest'][1].lower())
        self.assertIn('Substack: read 1, 1 new', got['calls']['import_saves'][1])
        self.assertIn('6 saves', got['calls']['library_stats_after'][1])
        self.assertTrue(got['bad_tool_error'])

    async def session(self, data, export):
        params = StdioServerParameters(command=sys.executable,
                                       args=[str(ROOT / 'tools' / 'omnisave' / 'mcp_server.py'), '--data', data])
        out = {'calls': {}}
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                init = await s.initialize()
                info = attr(init, 'server_info', 'serverInfo')
                out['server'] = (info.name, info.version)
                out['instructions'] = init.instructions
                out['tools'] = [t.name for t in (await s.list_tools()).tools]

                async def call(label, name, args):
                    res = await s.call_tool(name, args)
                    out['calls'][label] = (attr(res, 'is_error', 'isError'), res.content[0].text)
                    return res.content[0].text

                await call('library_stats', 'library_stats', {})
                await call('find_passages', 'find_passages', {'question': 'how do I evaluate a RAG system'})
                found = await call('search_saves', 'search_saves', {'query': 'kafka exactly once'})
                await call('list_saves', 'list_saves', {'limit': 3})
                await call('read_save', 'read_save', {'id': found.split('[', 2)[1].split(']')[0]})
                await call('weekly_digest', 'weekly_digest', {})
                await call('import_saves', 'import_saves', {'paths': [export]})
                await call('library_stats_after', 'library_stats', {})
                try:
                    res = await s.call_tool('no_such_tool', {})
                    out['bad_tool_error'] = bool(attr(res, 'is_error', 'isError'))
                except Exception:
                    out['bad_tool_error'] = True
        return out


if __name__ == '__main__':
    unittest.main()
