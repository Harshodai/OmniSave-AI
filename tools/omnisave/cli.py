"""omnisave: your saved posts in one local library, with or without Claude.

  omnisave import [FILE ...]        merge exports from the browser extension, or a library zip (default: new
                                    ones in Downloads)
  omnisave export [FILE]            the whole library in one zip, to move it to another computer
  omnisave doctor                   check the library and start OmniSave the way each connected app does
  omnisave search WORDS [--platform X] [--since 2026-11] [--days 7] [--limit 10]
  omnisave ask QUESTION [...]       the best cited passages for a question (no AI needed)
  omnisave ask --local QUESTION     a cited answer written by a small model on this computer (Ollama)
  omnisave local [--model M]        check that Ollama runs and the model is pulled, and say what to do next
  omnisave list [--platform X] [--days 7] [--author NAME] [--topic T]
  omnisave read ID [--offset N]
  omnisave stats
  omnisave channels [--add @handle] [--remove @handle]
                                    the YouTube channels your AI app searches after your saves
  omnisave videos                   the videos your AI app saved, and anything wrong with them
  omnisave people [--add NAME-OR-PROFILE-LINK --link URL --youtube @h --x h --instagram h --site URL]
                  [--remove NAME] [--corpus]
                                    the people you follow; --corpus writes their items to corpus.jsonl
  omnisave digest [--days 7]
  omnisave serve [--port 8765]      the library page on http://127.0.0.1:8765 (search, filters, reader)
                [--model M]         ...with Ask, briefs and summaries answered by a local Ollama model
  omnisave mcp                      run the MCP server on stdin/stdout (what Claude starts)
  omnisave remote [--tunnel]        read-only MCP at a secret web address, for claude.ai, phones and ChatGPT
  omnisave setup [APP|all] [--print] connect the MCP server to Claude Desktop, Claude Code, ChatGPT, Codex,
                                    Antigravity, Cursor, VS Code, Windsurf or Gemini CLI (no APP: show what
                                    was found), with a "check my saved posts first" rule (--no-rules: without)
  omnisave claude                   print the lines for Claude Code and Claude Desktop without changing anything
  omnisave demo                     fill a separate folder with a few made-up saves to try it out
  omnisave index                    rebuild the search index now (it also rebuilds itself)
  omnisave eval [--questions FILE]  retrieval benchmark: Recall@k, MRR, time and tokens per question

Data lives in OMNISAVE_DATA (default ~/.omnisave). Standard library only.
"""
import argparse, contextlib, io, json, os, shutil, sys, webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import api, store, setup_clients  # noqa: E402
import local_model  # noqa: E402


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


LOCAL_HOSTS = ('127.0.0.1', 'localhost')


def handler_for(site, model=None):
    """The page's files, plus /api/model and /api/sample when a local model is set."""
    import http.server

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=site, **k)

        def log_message(self, *a):
            pass

        def _local(self):
            # only this computer's own page: blocks other sites and DNS rebinding
            h = (self.headers.get('Host') or '').rsplit(':', 1)[0].strip('[]')
            o = self.headers.get('Origin')
            return h in LOCAL_HOSTS and (o is None or o.split('://', 1)[-1].rsplit(':', 1)[0] in LOCAL_HOSTS)

        def _json(self, code, obj):
            b = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            # the page and its files hold the library, so only this computer's own page may read them:
            # another site that points its name at 127.0.0.1 (DNS rebinding) gets nothing
            if not self._local():
                return self._json(403, {'error': 'forbidden'})
            if self.path == '/api/model':
                ok, note = local_model.status(model) if model else (False, '')
                return self._json(200, {'model': model or '', 'local': bool(model), 'ready': ok,
                                        'note': '' if ok else note.split('\n')[0]})
            return super().do_GET()

        def do_POST(self):
            if self.path != '/api/sample' or not model:
                return self._json(404, {'error': 'no local model; start with: omnisave serve --model llama3.2:3b'})
            if not self._local() or 'application/json' not in (self.headers.get('Content-Type') or ''):
                return self._json(403, {'error': 'forbidden'})
            try:
                n = int(self.headers.get('Content-Length') or 0)
                if n > 2_000_000:
                    return self._json(413, {'error': 'too large'})
                if n < 0:
                    raise ValueError
                req = json.loads(self.rfile.read(n) or b'{}')
                if not isinstance(req, dict):
                    raise ValueError
                msgs = req.get('messages') or req.get('prompt') or ''
            except ValueError:
                return self._json(400, {'error': 'bad json'})
            self.send_response(200)
            self.send_header('Content-Type', 'application/x-ndjson')
            self.end_headers()

            def out(obj):
                self.wfile.write((json.dumps(obj) + '\n').encode())
                self.wfile.flush()
            try:
                _, cut = local_model.chat(msgs, model, lambda t: out({'t': t}), 'json' if req.get('json') else None)
                out({'done': True, 'truncated': cut})
            except local_model.LocalModelError as e:
                out({'error': str(e)})
            except (BrokenPipeError, ConnectionResetError):
                pass   # the page stopped the answer
    return Handler


def serve(d, port, open_browser=True, model=None):
    import http.server
    site = build_site(d)
    if model:
        ok, msg = local_model.status(model)
        print(msg if ok else 'Local model not ready yet, so the page will show passages only:\n' + msg)
    if not 0 < port < 65536:
        raise ValueError(f'port must be 1 to 65535, not {port}')
    try:
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), handler_for(site, model))
    except OSError as e:
        raise ValueError(f'port {port} is busy or not allowed ({e.strerror or e}). Try: omnisave serve --port {port + 1}')
    url = f'http://127.0.0.1:{port}/'
    print(f'OmniSave library: {url}  (only this computer can open it; Ctrl+C stops it)')
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception as e:   # no browser, or the system's opener failed: the page still works at the link
            print(f'Could not open a browser ({e}); open the link above yourself.')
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
        with open(os.path.join(path, store.FILES[p] + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(by.get(p, []), fh)
    for name, obj in (('posts.json', posts), ('fulltext.json', full), ('firstseen.json', first), ('meta.json', {'collected': today})):
        with open(os.path.join(path, name), 'w', encoding='utf-8') as fh:
            json.dump(obj, fh)
    import combine
    combine.D, combine.PDIR = path, path
    with contextlib.redirect_stdout(io.StringIO()):
        combine.main(os.path.join(path, 'site'))
    return path


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['eval']:
        import evaluate
        return evaluate.main(argv[1:])
    ap = argparse.ArgumentParser(prog='omnisave', description=__doc__.split('\n')[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split('\n', 2)[2])
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('import'); s.add_argument('files', nargs='*'); s.add_argument('--backfill', action='store_true',
                                                                                     help='first import of an old list')
    s = sub.add_parser('search'); s.add_argument('words', nargs='+'); s.add_argument('--limit', type=int, default=10); filters(s)
    s = sub.add_parser('ask'); s.add_argument('words', nargs='+'); s.add_argument('--limit', type=int, default=6); filters(s)
    s.add_argument('--local', action='store_true', help='answer with a local Ollama model'); s.add_argument('--model')
    s = sub.add_parser('local'); s.add_argument('--model')
    s = sub.add_parser('list'); s.add_argument('--limit', type=int, default=20); s.add_argument('--offset', type=int, default=0)
    s.add_argument('--oldest', action='store_true'); filters(s)
    s = sub.add_parser('read'); s.add_argument('id'); s.add_argument('--offset', type=int, default=0)
    s.add_argument('--max-chars', type=int, default=4000)
    sub.add_parser('stats')
    s = sub.add_parser('channels'); s.add_argument('--add', action='append', default=[])
    s.add_argument('--remove', action='append', default=[])
    sub.add_parser('videos')
    s = sub.add_parser('people'); s.add_argument('--add', default=''); s.add_argument('--remove', default='')
    for k in ('link', 'youtube', 'x', 'instagram', 'site'):
        s.add_argument('--' + k, default='')
    s.add_argument('--corpus', action='store_true')
    s = sub.add_parser('digest'); s.add_argument('--days', type=int, default=7)
    s = sub.add_parser('serve'); s.add_argument('--port', type=int, default=8765); s.add_argument('--no-open', action='store_true')
    s.add_argument('--model', help='answer Ask on the page with this Ollama model')
    sub.add_parser('mcp')
    s = sub.add_parser('remote'); s.add_argument('--port', type=int, default=8766); s.add_argument('--tunnel', action='store_true')
    s.add_argument('--new-secret', action='store_true')
    s = sub.add_parser('export'); s.add_argument('file', nargs='?')
    s = sub.add_parser('doctor'); s.add_argument('--no-start', dest='start', action='store_false',
                                                 help="don't start the server for each app")
    sub.add_parser('claude')
    s = sub.add_parser('setup'); s.add_argument('app', nargs='?'); s.add_argument('--print', dest='dry', action='store_true')
    s.add_argument('--no-rules', dest='rules', action='store_false',
                   help="don't add the check-my-saves-first rule to the app's rules file")
    s = sub.add_parser('demo'); s.add_argument('--path', default=os.path.join(os.path.expanduser('~'), '.omnisave-demo'))
    sub.add_parser('index')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'mcp':
            import mcp_server
            mcp_server.serve()
        elif a.cmd == 'remote':
            import remote
            remote.serve(a.port, a.tunnel, a.new_secret)
        elif a.cmd == 'export':
            import bundle
            print('Wrote', bundle.export_bundle(out=a.file))
        elif a.cmd == 'doctor':
            import doctor
            text, ok = doctor.run(start_apps=a.start)
            print(text)
            return 0 if ok else 1
        elif a.cmd == 'import':
            print(api.import_saves(a.files or None, a.backfill))
        elif a.cmd == 'search':
            print(api.search_saves(' '.join(a.words), limit=a.limit, **flt(a)))
        elif a.cmd == 'ask' and (a.local or a.model):
            ok, msg = local_model.status(a.model)
            if not ok:
                print(msg, file=sys.stderr)
                return 3
            local_model.answer(' '.join(a.words), a.model, lambda t: print(t, end='', flush=True), limit=a.limit, **flt(a))
            print()
        elif a.cmd == 'ask':
            print(api.find_passages(' '.join(a.words), limit=a.limit, **flt(a)))
        elif a.cmd == 'local':
            ok, msg = local_model.status(a.model)
            print(msg)
            return 0 if ok else 3
        elif a.cmd == 'list':
            print(api.list_saves(sort='oldest' if a.oldest else 'newest', limit=a.limit, offset=a.offset, **flt(a)))
        elif a.cmd == 'read':
            print(api.read_save(a.id, a.offset, a.max_chars))
        elif a.cmd == 'channels':
            import youtube
            d = store.data_dir()
            for x in a.add:
                youtube.follow_channel(x, d=d)
            for x in a.remove:
                youtube.follow_channel(x, remove=True, d=d)
            found = youtube.channels(d)
            print('\n'.join(f"{c.get('name') or c['id']}  {c['url']}" for c in found)
                  or 'No channels yet. Add one: ./omnisave channels --add @aiDotEngineer')
        elif a.cmd == 'people':
            import people
            d = store.data_dir()
            if a.add:
                print(people.follow_person(a.add, a.link, a.youtube, a.x, a.instagram, a.site, d=d))
            elif a.remove:
                print(people.follow_person(a.remove, remove=True, d=d))
            else:
                print(people.listing(d))
            if a.corpus:
                path, n, per = people.corpus(d)
                print(f'{n} items in {path}: ' + ', '.join(f'{k} {v}' for k, v in per.items()))
        elif a.cmd == 'videos':
            import youtube
            lines, wrong = youtube.check()
            print('\n'.join(lines) or 'No saved videos yet.')
            if wrong:
                print('\nWrong:\n' + '\n'.join('- ' + w for w in wrong))
                return 1
        elif a.cmd == 'stats':
            print(api.library_stats())
        elif a.cmd == 'digest':
            print(api.weekly_digest(a.days))
        elif a.cmd == 'serve':
            serve(store.data_dir(), a.port, not a.no_open, a.model)
        elif a.cmd == 'setup':
            print(setup_clients.run(a.app, store.data_dir(), a.dry, rules=a.rules))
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
    except local_model.LocalModelError as e:
        print('omnisave:', e, file=sys.stderr)
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
