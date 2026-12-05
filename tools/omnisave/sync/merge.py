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
"""
import argparse, json, os, re, sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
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
        with open(path) as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


def save(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w') as fh:
        json.dump(obj, fh, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, path)


def read_collected(paths):
    """Returns {platform: {'items': [...], 'complete': bool, 'mode': str}}."""
    out = {}
    for f in paths:
        raw = open(f, encoding='utf-8').read()
        texts = []
        try:
            d = json.loads(raw)
            if isinstance(d, dict) and 'items' in d:
                o = out.setdefault(d['platform'], {'items': [], 'complete': False, 'mode': d.get('mode', '')})
                o['items'] += d['items']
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
                o['complete'] = o['complete'] or bool(head.get('complete'))
                o['items'] += [json.loads(x) for x in lines[1:] if x.strip()]
    for p, o in out.items():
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
        return
    d = data_dir()
    rep = merge(read_collected(args.files), d, args.dry_run, args.backfill)
    for p, r in rep.items():
        gone = '' if r['gone'] is None else f", {r['gone']} no longer in your saved list (kept)"
        fill = ', '.join(f'{n} {f}' for f, n in r['filled'].items()) or 'nothing'
        print(f"{p}: read {r['read']}, {r['new']} new, filled {fill}, {r['text']} texts added{gone}")
    if not args.dry_run and not args.no_build:
        os.environ['OMNISAVE_DATA'] = d
        import combine
        combine.D, combine.PDIR = d, pdir(d)
        combine.main(args.out)


if __name__ == '__main__':
    main()
