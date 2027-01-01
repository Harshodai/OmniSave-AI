"""Follow the README the way someone new would, in an empty home folder, and fail on the first step that breaks.

    python3 tests/newcomer_check.py          # any OS; CI runs it on macOS and Windows

Steps: demo library, `setup claude-desktop` and `setup chatgpt`, then start the MCP server exactly as the
written config says (with almost no environment, as a desktop app does) and ask it a question, open the
library page through MCP Apps, import a made-up export from Downloads, ask again, and load the page from
`serve`. Nothing touches the real home folder, and only made-up saves are used.
"""
import base64, gzip, json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = [sys.executable, os.path.join(ROOT, 'omnisave')]
WIN = sys.platform == 'win32'
sys.stdout.reconfigure(errors='replace')   # this script's own log, on an old Windows code page


def step(name):
    print(f'\n== {name}', flush=True)


def run(args, env, check=True):
    p = subprocess.run(CLI + args, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(p.stdout.rstrip()[-1500:])
    if p.stderr.strip():
        print(p.stderr.rstrip()[-1500:])
    if check and p.returncode:
        sys.exit(f'FAILED: omnisave {" ".join(args)} exited with {p.returncode}')
    return p.stdout


class Server:
    """The MCP server started from an app's config entry, spoken to over stdio like a desktop app."""

    def __init__(self, entry, home):
        env = {'SYSTEMROOT': os.environ.get('SYSTEMROOT', '')} if WIN else {}
        env.update({'HOME': home, 'USERPROFILE': home, 'PYTHONWARNDEFAULTENCODING': '1',
                    'PYTHONWARNINGS': 'error::EncodingWarning'})
        self.p = subprocess.Popen([entry['command']] + entry['args'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env=env, text=True, encoding='utf-8')
        self.n = 0

    def rpc(self, method, params=None, notify=False):
        msg = {'jsonrpc': '2.0', 'method': method}
        if params is not None:
            msg['params'] = params
        if not notify:
            self.n += 1
            msg['id'] = self.n
        self.p.stdin.write(json.dumps(msg) + '\n')
        self.p.stdin.flush()
        if notify:
            return None
        line = self.p.stdout.readline()
        if not line:
            sys.exit('FAILED: the MCP server stopped. Its log:\n' + self.p.stderr.read())
        reply = json.loads(line)
        if 'error' in reply:
            sys.exit(f'FAILED: {method} answered {reply["error"]}')
        return reply['result']

    def call(self, tool, **args):
        r = self.rpc('tools/call', {'name': tool, 'arguments': args})
        text = r['content'][0]['text']
        if r.get('isError'):
            sys.exit(f'FAILED: {tool} answered an error: {text}')
        return text

    def close(self):
        self.p.stdin.close()
        self.p.wait(10)


def check_server(entry, home, expect, ui):
    s = Server(entry, home)
    caps = {'extensions': {'io.modelcontextprotocol/ui': {'mimeTypes': ['text/html;profile=mcp-app']}}} if ui else {}
    s.rpc('initialize', {'protocolVersion': '2025-06-18', 'capabilities': caps,
                         'clientInfo': {'name': 'newcomer-check', 'version': '1'}})
    s.rpc('notifications/initialized', notify=True)
    tools = {t['name'] for t in s.rpc('tools/list')['tools']}
    want = 14 if ui else 12
    assert len(tools) == want, f'expected {want} tools, got {sorted(tools)}'
    q, title = expect
    text = s.call('find_passages', question=q)
    assert title in text and '[1]' in text, text[:500]
    print(f'{len(tools)} tools; find_passages cites "{title}"')
    if ui:
        s.call('open_library')
        page = s.rpc('resources/read', {'uri': 'ui://omnisave/library'})['contents'][0]['text']
        assert page.startswith('<!DOCTYPE html>') and 'ui/initialize' in page, page[:200]
        got = []
        for name in ('meta.json', 'library.json', 'fulltext.json', 'posts.json'):
            first = json.loads(s.call('library_file', name=name))
            parts = [first['data']] + [json.loads(s.call('library_file', name=name, part=i, version=first['version']))['data']
                                       for i in range(1, first['parts'])]
            json.loads(gzip.decompress(base64.b64decode(''.join(parts))))
            got.append(name)
        print(f'library page: {len(page):,} characters; data files load: {", ".join(got)}')
    s.close()


def free_port():
    with socket.socket() as so:
        so.bind(('127.0.0.1', 0))
        return so.getsockname()[1]


def main():
    home = tempfile.mkdtemp(prefix='omnisave-newcomer-')
    env = {k: v for k, v in os.environ.items() if not k.startswith('OMNISAVE')}
    env.update({'HOME': home, 'USERPROFILE': home, 'APPDATA': os.path.join(home, 'AppData', 'Roaming')})
    # Windows opens files in its old code page unless told UTF-8, and Mac and Linux don't. Make every file
    # opened without an encoding an error here too, so that mistake shows up on every system.
    env.update({'PYTHONWARNDEFAULTENCODING': '1', 'PYTHONWARNINGS': 'error::EncodingWarning'})
    os.makedirs(env['APPDATA'])
    # Pretend the apps are installed, so `setup` finds them (Claude Desktop's folder, Codex's folder).
    claude_dir = (os.path.join(home, 'Library', 'Application Support', 'Claude') if sys.platform == 'darwin'
                  else os.path.join(env['APPDATA'], 'Claude') if WIN else os.path.join(home, '.config', 'Claude'))
    os.makedirs(claude_dir)
    os.makedirs(os.path.join(home, '.codex'))
    try:
        step('./omnisave --help')
        run(['--help'], env)
        step('./omnisave demo')
        run(['demo'], env)
        demo = os.path.join(home, '.omnisave-demo')
        denv = dict(env, OMNISAVE_DATA=demo)
        step('ask on the demo library, no AI app')
        out = run(['ask', 'how do I evaluate a RAG system'], denv)
        assert 'Five ways to evaluate a RAG system' in out
        step('./omnisave setup (shows what it found)')
        run(['setup'], denv)
        step('./omnisave setup claude-desktop')
        run(['setup', 'claude-desktop'], denv)
        cfg_path = os.path.join(claude_dir, 'claude_desktop_config.json')
        entry = json.load(open(cfg_path, encoding='utf-8'))['mcpServers']['omnisave']
        print(json.dumps(entry, indent=2))
        expect = ('how do I evaluate a RAG system', 'Five ways to evaluate a RAG system')
        step('Claude Desktop starts the server from its config: text tools')
        check_server(entry, home, expect, ui=False)
        step('Claude Desktop starts the server from its config: the library page (MCP Apps)')
        check_server(entry, home, expect, ui=True)
        step('./omnisave setup chatgpt (Codex config, read by the ChatGPT desktop app)')
        run(['setup', 'chatgpt'], denv)
        toml = open(os.path.join(home, '.codex', 'config.toml'), encoding='utf-8').read()
        assert '[mcp_servers.omnisave]' in toml, toml
        print(toml)

        step('your own saves: an export from the extension in Downloads, then ./omnisave import')
        os.makedirs(os.path.join(home, 'Downloads'))
        items = [{'url': f'https://example.substack.com/p/newcomer-{i}', 'title': t, 'gist': '', 'author': 'Test Writer',
                  'source': 'Test Pub', 'published': '2026-12-01', 'saved': '2026-12-10', 'text': x, 'preview': False}
                 for i, (t, x) in enumerate([
                     ('Kafka consumer lag, explained', 'Consumer lag grows when consumers process slower than producers '
                      'write. Add partitions and consumers together, and watch the lag per partition — not the total. 🚀'),
                     ('Café notes on vector databases', 'Pick pgvector when you already run Postgres; pick Qdrant when '
                      'filtering and scale matter more. Naïve benchmarks mislead.')])]
        export = {'platform': 'Substack', 'mode': 'all', 'complete': True, 'collectedAt': '2026-12-13T07:00:00Z',
                  'health': {'retries': 0, 'emptyPages': 0, 'signedOut': False, 'textErrors': 0}, 'items': items}
        with open(os.path.join(home, 'Downloads', 'omnisave-substack-2026-12-13.json'), 'w', encoding='utf-8') as f:
            json.dump(export, f, ensure_ascii=False)
        run(['import'], env)
        step('./omnisave stats, ask and list on your own library')
        out = run(['stats'], env)
        assert '2 saves' in out, out
        out = run(['ask', 'how do I fix kafka consumer lag'], env)
        assert 'Kafka consumer lag, explained' in out, out
        run(['list'], env)
        step('slips a newcomer makes: empty, odd or missing input gets a plain message, not a traceback')
        for args in (['search', ''], ['ask', '?!'], ['read', 'a'], ['import', os.path.join(home, 'nope.json')],
                     ['list', '--platform', 'myspace'], ['setup', 'nosuchapp']):
            p = subprocess.run(CLI + args, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
            assert p.returncode == 2 and 'Traceback' not in p.stderr and p.stderr.strip(), (args, p.returncode, p.stderr[-800:])
        out = run(['search', 'kafka ✨ ünïcode ' * 200], env)
        print('6 slips answered plainly; a long unicode search works')
        step('./omnisave setup claude-desktop again, now for your own library')
        run(['setup', 'claude-desktop'], env)
        entry = json.load(open(cfg_path, encoding='utf-8'))['mcpServers']['omnisave']
        check_server(entry, home, ('how do I fix kafka consumer lag', 'Kafka consumer lag, explained'), ui=True)

        step('./omnisave serve: the library page in a browser')
        port = free_port()
        srv = subprocess.Popen(CLI + ['serve', '--port', str(port), '--no-open'], env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
        try:
            for _ in range(50):
                try:
                    page = urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=2).read().decode('utf-8')
                    break
                except OSError:
                    time.sleep(0.2)
            else:
                srv.kill()
                print(srv.communicate()[0])
                sys.exit('FAILED: serve never answered')
            lib = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/library.json', timeout=5).read())
            assert '<title>OmniSave AI</title>' in page[:300] and len(json.dumps(lib)) > 100
            print(f'page {len(page):,} characters, library.json loads')
        finally:
            srv.terminate()
            srv.wait(10)
        print('\nAll newcomer steps passed on', sys.platform, sys.version.split()[0])
    finally:
        shutil.rmtree(home, ignore_errors=True)


if __name__ == '__main__':
    main()
