"""omnisave: your saved posts in one local library, with or without Claude.

  omnisave import [FILE ...]        merge exports from the browser extension (default: new ones in Downloads)
  omnisave search WORDS [--platform X] [--since 2026-11] [--days 7] [--limit 10]
  omnisave ask QUESTION [...]       the best cited passages for a question (no AI needed)
  omnisave list [--platform X] [--days 7] [--author NAME] [--topic T]
  omnisave read ID [--offset N]
  omnisave stats
  omnisave digest [--days 7]
  omnisave serve [--port 8765]      the library page on http://127.0.0.1:8765 (search, filters, reader)
  omnisave mcp                      run the MCP server on stdin/stdout (what Claude starts)
  omnisave setup [APP|all] [--print] connect the MCP server to Claude Desktop, Claude Code, ChatGPT, Codex,
                                    Cursor, VS Code, Windsurf or Gemini CLI (no APP: show what was found)
  omnisave claude                   print the lines for Claude Code and Claude Desktop without changing anything
  omnisave demo                     fill a separate folder with a few made-up saves to try it out
  omnisave index                    rebuild the search index now (it also rebuilds itself)

Data lives in OMNISAVE_DATA (default ~/.omnisave). Standard library only.
"""
import argparse, contextlib, io, json, os, shutil, sys, webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import api, store, setup_clients  # noqa: E402


def filters(p):
    p.add_argument('--platform', default='')
    p.add_argument('--since', default='')
    p.add_argument('--until', default='')
    p.add_argument('--days', type=int, default=None)
    p.add_argument('--author', default='')
    p.add_argument('--topic', default='')


def flt(a):
    return dict(platform=a.platform, since=a.since, until=a.until, days=a.days, author=a.author, topic=a.topic)


def build_site(d):
    """Write the library page and its data files to DATA/site."""
    site = os.path.join(d, 'site')
    os.makedirs(site, exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, 'apps', 'omnisave-web', 'index.html'), os.path.join(site, 'index.html'))
    import combine
    combine.D, combine.PDIR = d, store.pdir(d)
    with contextlib.redirect_stdout(io.StringIO()):
        combine.main(site)
    for f in ('posts.json', 'fulltext.json'):
        src = os.path.join(d, f)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(site, f))
    return site


def serve(d, port, open_browser=True):
    import http.server, functools
    site = build_site(d)
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=site)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), handler)
    url = f'http://127.0.0.1:{port}/'
    print(f'OmniSave library: {url}  (only this computer can open it; Ctrl+C stops it)')
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print()


def claude_config(d):
    code = setup_clients.quote(setup_clients.command('claude-code', d))
    desktop = {'mcpServers': {'omnisave': setup_clients.entry(d)}}
    return code, desktop


DEMO = [
    ('Substack', 'Five ways to evaluate a RAG system', 'Faithfulness, answer relevance and retrieval recall, with a small eval set you can build in a day.',
     'Demo Author', 'Demo Newsletter', 'https://example.com/demo/rag-evals',
     'Start with 30 real questions and the passages that answer them. Measure retrieval recall first: if the right passage is not in the top five, no prompt will save the answer. Then score faithfulness: every claim in the answer should be supported by a cited passage. Finally track answer relevance with a judge model, and re-run the set on every change.'),
    ('Medium', 'Exactly-once in Kafka, explained', 'Idempotent producers, transactions and what exactly-once really promises.',
     'Demo Writer', 'Demo Publication', 'https://medium.com/@demo/exactly-once-in-kafka-0123456789ab',
     'Exactly-once in Kafka means a message is processed once from the read to the write, inside Kafka. It combines idempotent producers, which drop duplicate sends, with transactions that commit consumer offsets and output together. Side effects outside Kafka, such as calling an API, still need their own idempotency keys.'),
    ('LinkedIn', 'Three habits that made me a better data engineer', '', 'Demo Engineer', 'post',
     'https://www.linkedin.com/feed/update/urn:li:activity:7000000000000000001',
     'Three habits that made me a better data engineer: write the data contract before the pipeline, add a row-count check to every job, and read the query plan before you add an index.'),
    ('Instagram', 'A weekend trek to a waterfall near the city', '', 'demo.travels', 'post',
     'https://www.instagram.com/p/DEMO0000001/', 'A weekend trek to a waterfall near the city. Start at 6 am, carry two litres of water, and skip it in heavy rain.'),
    ('X', 'MCP servers should return small, cited results, not whole documents.', '', '@demo', 'post',
     'https://x.com/demo/status/1000000000000000001', 'MCP servers should return small, cited results, not whole documents. Let the index do the reading and the model do the thinking.'),
]


def demo(path):
    os.makedirs(path, exist_ok=True)
    by, posts, full, first = {}, {}, {}, {}
    from datetime import date
    today = date.today().isoformat()
    for p, title, gist, author, source, url, text in DEMO:
        r = {'platform': p, 'title': title, 'gist': gist, 'author': author, 'source': source, 'url': url,
             'published': today, 'saved': today if p == 'Substack' else ''}
        by.setdefault(p, []).append(r)
        (posts if p in store.POSTS else full)[store.rec_key(r)] = text
    for p in store.PLATFORMS:
        with open(os.path.join(path, store.FILES[p] + '.json'), 'w') as fh:
            json.dump(by.get(p, []), fh)
    for name, obj in (('posts.json', posts), ('fulltext.json', full), ('firstseen.json', first), ('meta.json', {'collected': today})):
        with open(os.path.join(path, name), 'w') as fh:
            json.dump(obj, fh)
    import combine
    combine.D, combine.PDIR = path, path
    with contextlib.redirect_stdout(io.StringIO()):
        combine.main(os.path.join(path, 'site'))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(prog='omnisave', description=__doc__.split('\n')[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split('\n', 2)[2])
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('import'); s.add_argument('files', nargs='*'); s.add_argument('--backfill', action='store_true',
                                                                                     help='first import of an old list')
    s = sub.add_parser('search'); s.add_argument('words', nargs='+'); s.add_argument('--limit', type=int, default=10); filters(s)
    s = sub.add_parser('ask'); s.add_argument('words', nargs='+'); s.add_argument('--limit', type=int, default=6); filters(s)
    s = sub.add_parser('list'); s.add_argument('--limit', type=int, default=20); s.add_argument('--offset', type=int, default=0)
    s.add_argument('--oldest', action='store_true'); filters(s)
    s = sub.add_parser('read'); s.add_argument('id'); s.add_argument('--offset', type=int, default=0)
    s.add_argument('--max-chars', type=int, default=4000)
    sub.add_parser('stats')
    s = sub.add_parser('digest'); s.add_argument('--days', type=int, default=7)
    s = sub.add_parser('serve'); s.add_argument('--port', type=int, default=8765); s.add_argument('--no-open', action='store_true')
    sub.add_parser('mcp')
    sub.add_parser('claude')
    s = sub.add_parser('setup'); s.add_argument('app', nargs='?'); s.add_argument('--print', dest='dry', action='store_true')
    s = sub.add_parser('demo'); s.add_argument('--path', default=os.path.join(os.path.expanduser('~'), '.omnisave-demo'))
    sub.add_parser('index')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'mcp':
            import mcp_server
            mcp_server.serve()
        elif a.cmd == 'import':
            print(api.import_saves(a.files or None, a.backfill))
        elif a.cmd == 'search':
            print(api.search_saves(' '.join(a.words), limit=a.limit, **flt(a)))
        elif a.cmd == 'ask':
            print(api.find_passages(' '.join(a.words), limit=a.limit, **flt(a)))
        elif a.cmd == 'list':
            print(api.list_saves(sort='oldest' if a.oldest else 'newest', limit=a.limit, offset=a.offset, **flt(a)))
        elif a.cmd == 'read':
            print(api.read_save(a.id, a.offset, a.max_chars))
        elif a.cmd == 'stats':
            print(api.library_stats())
        elif a.cmd == 'digest':
            print(api.weekly_digest(a.days))
        elif a.cmd == 'serve':
            serve(store.data_dir(), a.port, not a.no_open)
        elif a.cmd == 'setup':
            print(setup_clients.run(a.app, store.data_dir(), a.dry))
        elif a.cmd == 'claude':
            code, desktop = claude_config(store.data_dir())
            print('Claude Code (one line, in a terminal):\n  ' + code)
            print('\nClaude Desktop (Settings > Developer > Edit Config, merge into claude_desktop_config.json):')
            print(json.dumps(desktop, indent=2))
            print('\nOr let OmniSave do it: ./omnisave setup claude-desktop (or claude-code, or all)')
            print('\nThen restart Claude and ask: "What did I save about RAG evaluation? Cite the posts."')
        elif a.cmd == 'demo':
            p = demo(os.path.expanduser(a.path))
            print(f'Made {len(DEMO)} made-up saves in {p}. Try:\n  OMNISAVE_DATA="{p}" ./omnisave ask how do I evaluate RAG')
        elif a.cmd == 'index':
            d = store.data_dir()
            store.connect(d, rebuild=True)
            print(api.library_stats())
    except ValueError as e:
        print('omnisave:', e, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
