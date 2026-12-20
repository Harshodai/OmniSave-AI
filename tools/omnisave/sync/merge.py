"""Merge what collect.js read into the OmniSave data files, then rebuild the library.

  python3 tools/omnisave/sync/merge.py known [--top 60]       # keys to pass to OMNI.start({known})
  python3 tools/omnisave/sync/merge.py add FILE... [--out DIR] [--no-build] [--dry-run] [--backfill]

FILE is a download from OMNI.download(), or saved page text holding the OSBEGIN/OSEND
parts from OMNI.show(i). Data lives in OMNISAVE_DATA (default data/omnisave): the
platform files (linkedin.json, medium.json, substack.json, instagram.json, x.json, in
platforms/ if that folder exists), posts.json (LinkedIn, Instagram and X post text) and fulltext.json
(Medium and Substack article text). All of it stays out of git.

Rules: one save per dedupe key (keys.norm). New saves go to the top of their platform
file in the order the site lists them (newest saved first). A save you already have keeps
its fields; only empty ones are filled in (an author, a date). firstseen.json records the
day each new save was first merged, which the weekly digest reads (not with --backfill, for a
first import of an old list, so it doesn't show up as this week's saves). Text is added when missing
or when the new copy is longer. Nothing is deleted: saves you removed on the site are only
counted, in a full run.

Safety net (add): the data is checked against schema.py before anything is written, and a
sync on broken data stops (exit 2). A snapshot of every file it may change goes to
DATA/snapshots/ first (safe.py, newest 5 kept). After the build the data and the page's
library.json are checked again and no platform may shrink; if either fails, the snapshot is
put back and the run exits 3. Each run writes DATA/sync-reports/<time>.json with new,
updated and failed counts per site and plain flags: signed out, read nothing, empty pages,
retries, stopped before reaching saves you already have.
"""
import argparse, json, os, re, sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from keys import norm, rec_key  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
FILES = {'LinkedIn': 'linkedin', 'Medium': 'medium', 'Substack': 'substack', 'Instagram': 'instagram', 'X': 'x'}
FIELDS = ['platform', 'title', 'gist', 'author', 'source', 'url', 'published', 'saved']
FILL = ['author', 'gist', 'source', 'published', 'saved']
POSTS = {'LinkedIn', 'Instagram', 'X'}


def data_dir():
    return os.environ.get('OMNISAVE_DATA', os.path.join(ROOT, 'data', 'omnisave'))


def pdir(d):
    p = os.path.join(d, 'platforms')
    return p if os.path.isdir(p) else d


def load(path, default):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


SURROGATE = re.compile('[\ud800-\udfff]')


def scrub(v):
    """v with every lone surrogate (half an emoji or math letter, left by a cut in the collector or
    by a \\ud835 escape in what a site sent) taken out, so it can always be written as UTF-8. Two halves
    that sit side by side are joined back into one character first. Works on nested dicts and lists."""
    if isinstance(v, str):
        if not SURROGATE.search(v):
            return v
        v = v.encode('utf-16-le', 'surrogatepass').decode('utf-16-le', 'surrogatepass')
        return SURROGATE.sub('', v)
    if isinstance(v, dict):
        return {scrub(k): scrub(x) for k, x in v.items()}
    if isinstance(v, list):
        return [scrub(x) for x in v]
    return v


def save(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(scrub(obj), fh, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, path)


TEXTY = FIELDS + ['key', 'text', 'topic']


def clean_items(items):
    """The entries that look like saves, with every field as text. A broken entry (not an object, a list
    where a title goes) is skipped and counted, so one bad entry cannot stop a whole import."""
    good, bad = [], 0
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            bad += 1
            continue
        it = dict(it)
        for f in TEXTY:
            v = it.get(f)
            if v is None or isinstance(v, str):
                continue
            it[f] = str(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else ''
        url = (it.get('url') or '').strip()
        if url and not re.match(r'https?://\S+\.\S', url, re.I):
            it['url'] = url = ''
        if not (url or (it.get('key') or '').strip()):
            bad += 1
            continue
        good.append(it)
    return good, bad


def read_collected(paths):
    """Returns {platform: {'items': [...], 'complete': bool, 'mode': str}}."""
    out = {}
    for f in paths:
        raw = open(f, encoding='utf-8').read()
        texts = []
        try:
            d = json.loads(raw)
            if isinstance(d, dict) and 'items' in d:
                if d.get('platform') not in FILES:
                    continue
                o = out.setdefault(d['platform'], {'items': [], 'complete': False, 'mode': d.get('mode', '')})
                good, bad = clean_items(d['items'])
                o['items'] += good
                o['skipped'] = o.get('skipped', 0) + bad
                o['health'] = d.get('health') or o.get('health')
                o['complete'] = o['complete'] or bool(d.get('complete'))
                continue
            texts = [p.get('text', '') for p in d if isinstance(p, dict)] if isinstance(d, list) else [raw]
        except ValueError:
            texts = [raw]
        for t in texts:
            for m in re.finditer(r'OSBEGIN (\w+)\n(.*?)\nOSEND \1', t, re.S):
                lines = m.group(2).split('\n')
                head = json.loads(lines[0])
                o = out.setdefault(head['platform'], {'items': [], 'complete': False, 'mode': head.get('mode', ''), 'parts': set(), 'of': head.get('of')})
                o.setdefault('parts', set()).add(head['part'])
                o['health'] = head.get('health') or o.get('health')
                o['complete'] = o['complete'] or bool(head.get('complete'))
                rows = []
                for x in lines[1:]:
                    if x.strip():
                        try:
                            rows.append(json.loads(x))
                        except ValueError:
                            rows.append(None)
                good, bad = clean_items(rows)
                o['items'] += good
                o['skipped'] = o.get('skipped', 0) + bad
    for p, o in out.items():
        o['items'] = scrub(o['items'])
        if o.get('of') and len(o.get('parts', ())) != o['of']:
            missing = sorted(set(range(o['of'])) - o['parts'])
            sys.exit(f'{p}: parts {missing} of {o["of"]} are missing; show and save them, then run again')
    return out


def known(top):
    d = data_dir()
    res = {}
    for p, f in FILES.items():
        rs = load(os.path.join(pdir(d), f + '.json'), [])
        ks = [norm(r.get('url', ''), p) for r in rs]
        ks = [k for k in ks if k]
        res[p] = ks[:top] if top else ks
    return res


def merge(collected, d, dry=False, backfill=False):
    posts = load(os.path.join(d, 'posts.json'), {})
    first = load(os.path.join(d, 'firstseen.json'), {})
    today = date.today().isoformat()
    full = load(os.path.join(d, 'fulltext.json'), {})
    pv = full.setdefault('_pv', {})
    report = {}
    for p, o in collected.items():
        if p not in FILES:
            continue
        path = os.path.join(pdir(d), FILES[p] + '.json')
        recs = load(path, [])
        idx = {norm(r.get('url', ''), p): r for r in recs}
        rep = {'read': 0, 'new': 0, 'filled': {}, 'text': 0, 'gone': None}
        new, seen = [], set()
        for it in o['items']:
            k = it.get('key') or norm(it.get('url', ''), p)
            if not k or k in seen:
                continue
            seen.add(k)
            rep['read'] += 1
            r = idx.get(k)
            if r is None:
                r = {f: (it.get(f) or '') for f in FIELDS}
                r['platform'] = p
                if not r['title']:
                    r['title'] = p + ' post'
                new.append(r)
                idx[k] = r
                if not backfill:
                    first.setdefault(k, today)
            else:
                for f in FILL:
                    if not r.get(f) and it.get(f):
                        r[f] = it[f]
                        rep['filled'][f] = rep['filled'].get(f, 0) + 1
            t = (it.get('text') or '').strip()
            # a post is short by nature, so any post text counts; article text must be more than a line
            if len(t) > (0 if p in POSTS else 40):
                key = rec_key(r)
                store = posts if p in POSTS else full
                if len(t) > len(store.get(key) or ''):
                    store[key] = t
                    rep['text'] += 1
                    if p not in POSTS:
                        if it.get('preview'):
                            pv[key] = 'preview'
                        else:
                            pv.pop(key, None)
        rep['new'] = len(new)
        if o.get('complete'):
            rep['gone'] = sum(1 for k in idx if k and k not in seen)
        report[p] = rep
        if not dry and (new or rep['filled']):
            save(path, new + recs)
    if not dry:
        save(os.path.join(d, 'posts.json'), posts)
        save(os.path.join(d, 'fulltext.json'), full)
        save(os.path.join(d, 'firstseen.json'), first)
        save(os.path.join(d, 'meta.json'), {'collected': today})
    return report


def health_flags(p, o, rep, known_n):
    """Plain-word warnings about a site's read: signed out, empty pages, cut short, text failures."""
    h = o.get('health') or {}
    flags = []
    if h.get('signedOut'):
        flags.append('signed out: sign in on the site and run it again')
    if h.get('err'):
        flags.append('stopped early: ' + str(h['err'])[:120])
    if rep['read'] == 0 and known_n:
        flags.append('read nothing: the saved list came back empty (signed out, or the page changed)')
    elif o.get('mode') == 'new' and known_n and rep['read'] and not h.get('stopped') and not o.get('complete'):
        flags.append('never reached saves you already have, so the read may be cut short')
    if h.get('emptyPages'):
        flags.append(f"{h['emptyPages']} empty pages along the way")
    if h.get('retries'):
        flags.append(f"{h['retries']} retries after the site throttled")
    if o.get('skipped'):
        n = o['skipped']
        flags.append(f"{n} {'entry' if n == 1 else 'entries'} skipped: not saves (no link, or broken)")
    if h.get('textErrors'):
        flags.append(f"{h['textErrors']} texts could not be read")
    return flags


def write_report(d, rep, collected, status, problems):
    rd = os.path.join(d, 'sync-reports')
    os.makedirs(rd, exist_ok=True)
    from datetime import datetime
    out = {'at': datetime.now().isoformat(timespec='seconds'), 'status': status, 'problems': problems, 'platforms': {}}
    for p, r in rep.items():
        o = collected.get(p, {})
        out['platforms'][p] = dict(r, mode=o.get('mode', ''), complete=bool(o.get('complete')), health=o.get('health') or {}, flags=r.get('flags', []))
    path = os.path.join(rd, out['at'].replace(':', '') + '.json')
    save(path, out)
    for f in sorted(os.listdir(rd))[:-30]:
        os.remove(os.path.join(rd, f))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    k = sub.add_parser('known')
    k.add_argument('--top', type=int, default=60, help='newest N keys per site (0 = all)')
    a = sub.add_parser('add')
    a.add_argument('files', nargs='+')
    a.add_argument('--out', default=os.path.join(ROOT, 'apps', 'omnisave-web'), help='where the page reads library.json')
    a.add_argument('--no-build', action='store_true')
    a.add_argument('--dry-run', action='store_true')
    a.add_argument('--backfill', action='store_true', help='first import of an old list: do not count these saves as new this week')
    args = ap.parse_args(argv)
    if args.cmd == 'known':
        print(json.dumps(known(args.top), separators=(',', ':')))
        return 0
    import schema, safe
    d = data_dir()
    page = None if args.no_build else args.out
    collected = read_collected(args.files)
    before = schema.counts(d)
    pre = schema.check_all(d)
    if pre.errors:
        # Refuse to build on top of broken files: fix or restore them first (safe.py restore).
        for e in pre.errors[:10]:
            print('error before sync:', e)
        print('Nothing written. Restore the last good snapshot with: python3 tools/omnisave/sync/safe.py restore')
        return 2
    snap = None if args.dry_run else safe.snapshot(d, page)
    rep = merge(collected, d, args.dry_run, args.backfill)
    for p, r in rep.items():
        r['flags'] = health_flags(p, collected[p], r, before.get(p) or 0)
    if not args.dry_run and not args.no_build:
        os.environ['OMNISAVE_DATA'] = d
        import combine
        combine.D, combine.PDIR = d, pdir(d)
        combine.main(args.out)
    status, problems = 'ok', []
    if not args.dry_run:
        post = schema.check_all(d, page)
        problems = post.errors + schema.compare_counts(before, schema.counts(d))
        if problems:
            put = safe.restore(snap, d, page)
            status = 'rolled back'
            print(f'Sync rolled back ({len(put)} files restored from {os.path.basename(snap)}):')
            for e in problems[:10]:
                print('  ', e)
    for p, r in rep.items():
        gone = '' if r['gone'] is None else f", {r['gone']} no longer in your saved list (kept)"
        fill = ', '.join(f'{n} {f}' for f, n in r['filled'].items()) or 'nothing'
        print(f"{p}: read {r['read']}, {r['new']} new, filled {fill}, {r['text']} texts added{gone}")
        for f in r['flags']:
            print(f'  ! {p}: {f}')
    if not args.dry_run:
        print('report:', write_report(d, rep, collected, status, problems))
        after = schema.counts(d)
        print('saves:', ', '.join(f'{p} {after[p]}' for p in schema.PLATFORMS if after.get(p) is not None))
    return 0 if status == 'ok' else 3


if __name__ == '__main__':
    sys.exit(main())
