"""One entry point for the daily sync, written so an agent reads a few short lines, not data.

  python3 tools/omnisave/sync/run.py setup        # copy the code and page to DATA/app, make DATA/site (once, and after code changes)
  python3 tools/omnisave/sync/run.py snippets     # write one small collector per site to DATA/sync/snippets/
  python3 tools/omnisave/sync/run.py ingest       # read the collectors' results from this session's transcript, merge, rebuild the page files
  python3 tools/omnisave/sync/run.py published    # after publishing: remember what the page now holds

A day's sync in Chrome is one call per site: open the site's page, then run its snippet with
the page-script tool. The snippet ends with `await OMNI.wait(40)`, so the call itself returns
the result as OSBEGIN/OSEND text (new saves in full, saves you already have as key and link).
If it answers OSPENDING, run `await OMNI.wait(40)` again; if it says there are more parts, run
`OMNI.cpart(1)` and on. Nothing needs to be copied out of the page: `ingest` finds those
results in the session transcript (~/.claude/projects/*/<session>.jsonl), keeps the newest copy
of each part from the last 12 hours, writes them to DATA/sync/inbox/ and runs merge.py on them.

`ingest` prints one line per site, the saves per site, and which page files changed since the
last publish, with the publish `files` map to use. The search-by-meaning file is rebuilt only
when there are new saves. Site addresses live in DATA/sync/sites.json (made by `snippets` from
the defaults below; edit it there, for example for your own Medium reading list).
"""
import argparse, contextlib, glob, hashlib, io, json, os, re, shutil, sys, time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import merge  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SITES = {
    'LinkedIn': {'url': 'https://www.linkedin.com/my-items/saved-posts/'},
    'Medium': {'url': 'https://medium.com/me/list/reading-list'},
    'Substack': {'url': 'https://substack.com/inbox/saved'},
    'Instagram': {'url': 'https://www.instagram.com/'},
    'X': {'url': 'https://x.com/i/history/likes', 'opts': {'xList': 'likes'}},
}
PAGE_FILES = ['index.html', 'library.json', 'meta.json', 'posts.json', 'fulltext.json', 'semantic.json']
CODE = ['tools/omnisave/' + f for f in ('combine.py', 'digest.py', 'keys.py', 'schema.py', 'semantic.py')] + \
       ['tools/omnisave/sync/' + f for f in ('collect.js', 'merge.py', 'safe.py', 'run.py')] + \
       ['apps/omnisave-web/index.html', 'docs/SYNC_RUNBOOK.md']


def data():
    # Run from DATA/app (after `setup`), the data is the folder above it.
    if not os.environ.get('OMNISAVE_DATA') and os.path.basename(ROOT) == 'app':
        os.environ['OMNISAVE_DATA'] = os.path.dirname(ROOT)
    return merge.data_dir()


def site_dir(d):
    return os.path.join(d, 'site')


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def sites(d):
    path = os.path.join(d, 'sync', 'sites.json')
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        merge.save(path, SITES)
    out = json.load(open(path, encoding='utf-8'))
    return {p: out.get(p) or SITES[p] for p in SITES}


# --- collectors ----------------------------------------------------------------------------

AGENT_UNUSED = re.compile(r'    (resume|download|show)\(')          # multi-line methods an agent run never calls
AGENT_UNUSED_1 = re.compile(r'    (checkpoint|clear|status|result)\(')  # one-line ones


def slim_collector(src, platform):
    """collect.js with only this site's reader and the calls an agent uses, without comments or indentation."""
    out, end, keep_end = [], None, False
    for ln in src.split('\n'):
        if end is not None:
            if ln == end:
                end = None
                if keep_end:
                    out.append(ln)
            continue
        m = re.match(r'  ([CT])\.(\w+) = ', ln)
        if m and m.group(2) != platform:
            end, keep_end = '  };', False
        elif platform != 'X' and ln.startswith('  const unesc = '):
            end, keep_end = '  const T = {};', True       # the X-only helpers sit just before T
        elif AGENT_UNUSED.match(ln):
            end, keep_end = '    },', False
        elif AGENT_UNUSED_1.match(ln) or (platform != 'X' and '_xRecord:' in ln):
            pass
        else:
            out.append(ln)
    js = '\n'.join(out)
    if not re.search(r'\bcapture\(', js):                 # no reader calls it (its definition reads 'capture = (')
        js = re.sub(r'\n  const capture = .*?\n  \}\);\n', '\n', js, count=1, flags=re.S)
    js = re.sub(r'/\*.*?\*/', '', js, count=1, flags=re.S)   # the header comment
    return '\n'.join(l.strip() for l in js.split('\n') if l.strip() and not l.strip().startswith('//'))


# The page-script tool cuts its answer at about 1,000 characters, so the collector writes its blocks
# onto the page and the agent reads them with the page-text tool, which returns the whole page.
SHOW = ("OMNI.show = function () { let a = ''; for (let i = 0; i < this._parts.length; i++) a += this.block(i) + '\\n'; "
        "document.body.innerHTML = ''; const p = document.createElement('pre'); p.textContent = a; document.body.appendChild(p); "
        "return 'OSREADY ' + this.platform + ' ' + JSON.stringify(this.health()) + ' ' + a.length + ' chars on the page: read them with the page-text tool'; };\n"
        "const __w = await OMNI.wait(40);\n__w.startsWith('OSPENDING') ? __w : OMNI.show()")


def build_snippets(d, top=60, stop_after=8):
    src = open(os.path.join(HERE, 'collect.js'), encoding='utf-8').read()
    known = merge.known(top)
    outdir = os.path.join(d, 'sync', 'snippets')
    os.makedirs(outdir, exist_ok=True)
    rows = []
    for p, cfg in sites(d).items():
        opts = dict({'mode': 'new', 'known': known.get(p, []), 'stopAfter': stop_after}, **cfg.get('opts', {}))
        js = slim_collector(src, p) + '\nOMNI.start(' + json.dumps(opts, separators=(',', ':')) + ');\n' + SHOW
        path = os.path.join(outdir, p.lower() + '.js')
        open(path, 'w', encoding='utf-8').write(js)
        rows.append((p, cfg['url'], path, len(js)))
    return rows


# --- results from the transcript ---------------------------------------------------------

BLOCK = re.compile(r'OSBEGIN (\w+)\n(\{.*?\})\n(.*?)\nOSEND \1', re.S)


def strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from strings(v)


def find_blocks(paths, since):
    """Newest copy of each (platform, part) found in tool results, collected after `since`."""
    best = {}
    for path in paths:
        for line in open(path, encoding='utf-8', errors='replace'):
            if 'OSBEGIN' not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get('type') != 'user':          # tool results come back on the user side
                continue
            for s in strings(row.get('message') or row.get('toolUseResult') or {}):
                for m in BLOCK.finditer(s):
                    try:
                        head = json.loads(m.group(2))
                    except ValueError:
                        continue
                    at = head.get('collectedAt') or ''
                    if at < since:
                        continue
                    k = (head.get('platform'), head.get('part'))
                    if k not in best or at >= best[k][0]:
                        best[k] = (at, m.group(0))
    return best


def transcripts():
    fs = glob.glob(os.path.expanduser('~/.claude/projects/*/*.jsonl'))
    fs.sort(key=os.path.getmtime)
    return fs[-1:]


def rebuild_page(d, new):
    sd = site_dir(d)
    os.makedirs(sd, exist_ok=True)
    for f in ('posts.json', 'fulltext.json', 'meta.json'):
        src = os.path.join(d, f)
        if os.path.exists(src) and (not os.path.exists(os.path.join(sd, f)) or sha(src) != sha(os.path.join(sd, f))):
            shutil.copyfile(src, os.path.join(sd, f))
    if new or not os.path.exists(os.path.join(sd, 'semantic.json')):
        # Search by meaning needs numpy and scikit-learn; without them the page keeps the old table
        # (new saves are still found by words) and the next run with them catches up.
        try:
            import semantic
            with open(os.devnull, 'w') as null, contextlib.redirect_stdout(null):
                semantic.main(['--data', d, '--out', sd])
        except Exception as e:  # noqa: BLE001
            return f'search by meaning not rebuilt ({type(e).__name__}); words still find the new saves'
    return ''


def changed(d):
    sd = site_dir(d)
    pub = merge.load(os.path.join(sd, '.published.json'), {})
    return [f for f in PAGE_FILES if os.path.exists(os.path.join(sd, f)) and pub.get(f) != sha(os.path.join(sd, f))]


def ingest(d, since_hours, paths, dry):
    since = (datetime.now(timezone.utc) - timedelta(hours=since_hours)).strftime('%Y-%m-%dT%H:%M:%S')
    best = find_blocks(paths, since)
    if not best:
        print('No collector results in the transcript from the last', since_hours, 'hours. Run the snippets first.')
        return 1
    inbox = os.path.join(d, 'sync', 'inbox')
    os.makedirs(inbox, exist_ok=True)
    stamp = time.strftime('%Y%m%dT%H%M%S')
    files = []
    for (p, part), (_, text) in sorted(best.items()):
        f = os.path.join(inbox, f'{stamp}-{p.lower()}-{part}.txt')
        open(f, 'w', encoding='utf-8').write(text)
        files.append(f)
    for f in sorted(os.listdir(inbox))[:-60]:
        os.remove(os.path.join(inbox, f))
    print('read:', ', '.join(sorted({p for p, _ in best})))
    args = ['add', *files, '--out', site_dir(d)] + (['--dry-run'] if dry else [])
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = merge.main(args)
    out = buf.getvalue().splitlines()
    # combine.py prints counts and topics; keep merge's own lines only
    keep = [l for l in out if re.match(r'(LinkedIn|Medium|Substack|Instagram|X): read|  ! |saves:|Sync rolled back|   |error|Nothing written', l)]
    print('\n'.join(keep))
    if rc or dry:
        return rc
    new = sum(int(m.group(1)) for l in out for m in [re.search(r': read \d+, (\d+) new', l)] if m)
    if not os.path.exists(os.path.join(site_dir(d), 'index.html')):
        shutil.copyfile(os.path.join(ROOT, 'apps', 'omnisave-web', 'index.html'), os.path.join(site_dir(d), 'index.html'))
    note = rebuild_page(d, new)
    if note:
        print('  !', note)
    ch = changed(d)
    print('page files changed:', ', '.join(ch) or 'none (no publish needed)')
    if ch:
        sd = site_dir(d)
        print('publish: file_path', os.path.join(sd, 'index.html'), 'files',
              json.dumps({f: os.path.join(sd, f) for f in ch if f != 'index.html'}))
    return 0


def setup(d):
    if not any(os.path.exists(os.path.join(merge.pdir(d), f + '.json')) for f in merge.FILES.values()):
        print('No saves in', d, '- set OMNISAVE_DATA to the data folder first.')
        return 1
    app = os.path.join(d, 'app')
    for rel in CODE:
        src = os.path.join(ROOT, rel)
        if os.path.exists(src):
            os.makedirs(os.path.dirname(os.path.join(app, rel)), exist_ok=True)
            shutil.copyfile(src, os.path.join(app, rel))
    # the weekly digest routine runs DATA/tools/digest.py
    os.makedirs(os.path.join(d, 'tools'), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, 'tools', 'omnisave', 'digest.py'), os.path.join(d, 'tools', 'digest.py'))
    sd = site_dir(d)
    os.makedirs(sd, exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, 'apps', 'omnisave-web', 'index.html'), os.path.join(sd, 'index.html'))
    print('code in', app, '; page files in', sd)
    print('run from now on: python3', os.path.join(app, 'tools/omnisave/sync/run.py'), '<snippets|ingest|published>')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('setup')
    s = sub.add_parser('snippets')
    s.add_argument('--top', type=int, default=60)
    i = sub.add_parser('ingest')
    i.add_argument('--hours', type=float, default=12)
    i.add_argument('--transcript', nargs='*', help='default: sync/results.jsonl if present, else the newest session transcript')
    sub.add_parser('save', help='append the OSBEGIN/OSEND blocks pasted on stdin to sync/results.jsonl')
    i.add_argument('--dry-run', action='store_true')
    sub.add_parser('published')
    a = ap.parse_args(argv)
    d = data()
    if a.cmd == 'setup':
        return setup(d)
    elif a.cmd == 'snippets':
        for p, url, path, n in build_snippets(d, a.top):
            print(f'{p}: open {url} then run {path} ({n // 1000 + 1} KB)')
    elif a.cmd == 'ingest':
        res = os.path.join(d, 'sync', 'results.jsonl')
        use = a.transcript or ([res] if os.path.exists(res) else transcripts())
        rc = ingest(d, a.hours, use, a.dry_run)
        if not rc and not a.dry_run and use == [res]:
            os.remove(res)                                # used once; the next sync starts clean
        return rc
    elif a.cmd == 'save':
        text = sys.stdin.read()
        got = [m.group(1) for m in BLOCK.finditer(text)]
        if not got:
            print('no OSBEGIN ... OSEND block in the input')
            return 1
        os.makedirs(os.path.join(d, 'sync'), exist_ok=True)
        with open(os.path.join(d, 'sync', 'results.jsonl'), 'a', encoding='utf-8') as f:
            f.write(json.dumps({'type': 'user', 'message': text}) + '\n')
        print('saved', ', '.join(got))
    elif a.cmd == 'published':
        sd = site_dir(d)
        pub = {f: sha(os.path.join(sd, f)) for f in PAGE_FILES if os.path.exists(os.path.join(sd, f))}
        merge.save(os.path.join(sd, '.published.json'), pub)
        print('recorded', len(pub), 'page files as published')
    return 0


if __name__ == '__main__':
    sys.exit(main())
