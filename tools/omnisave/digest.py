"""Write the OmniSave weekly digest from the data files alone (no browser, no network).

  python3 tools/omnisave/digest.py [--data DIR] [--out DIR] [--days 7] [--today YYYY-MM-DD]

Reads library.json, firstseen.json, posts.json and fulltext.json from --data (default
OMNISAVE_DATA, then data/omnisave). A save counts as this week's when the sync first saw it
in the window (firstseen.json) or its saved date falls in it (Substack gives one). Writes
<out>/digest-<today>.md and prints its path. The file has the week's numbers, the topics,
and every save of the week with a numbered line, its link and a short excerpt, so whoever
writes the summary can cite saves by number. Standard library only, so a scheduled run
can copy this one file and run it.
"""
import argparse, json, os, re
from collections import Counter, defaultdict
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ORDER = ['LinkedIn', 'Medium', 'Substack', 'Instagram', 'X', 'YouTube']


def hk(s):  # same key as the page and tools/omnisave/keys.py
    b = s.encode('utf-16-le')
    h = 2166136261
    for i in range(0, len(b), 2):
        h = ((h ^ int.from_bytes(b[i:i + 2], 'little')) * 16777619) & 0xffffffff
    d, o = '0123456789abcdefghijklmnopqrstuvwxyz', ''
    while True:
        o, h = d[h % 36] + o, h // 36
        if h == 0:
            return o


LI = re.compile(r'(?:urn:li:(?:activity|ugcPost|share):|linkedin\.com/posts/[^?#]*-(?:activity|ugcPost|share)-)(\d+)')
LP = re.compile(r'linkedin\.com/(?:p/([A-Za-z0-9_-]+)|[^?#]*#post-([0-9a-z]+))')   # short links keep their case
IG = re.compile(r'instagram\.com/(?:[^/]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)')
XS = re.compile(r'(?:^|[/.])(?:x|twitter)\.com/(?:[^/]+|i/web)/status(?:es)?/(\d+)')
MD = re.compile(r'-([0-9a-f]{8,12})(?:[/?#]|$)')
YT = re.compile(r'(?:youtu\.be/|youtube\.com/(?:watch\?(?:[^#]*&)?v=|shorts/|live/))([A-Za-z0-9_-]{11})')


def norm(u, platform=''):  # same as keys.norm
    from urllib.parse import urlsplit
    u = (u or '').strip()
    if not u:
        return ''
    m = YT.search(u)
    if m:
        return 'yt:' + m.group(1)
    m = LI.search(u)
    if m:
        return 'li:' + m.group(1)
    m = LP.search(u)
    if m:
        return 'lp:' + (m.group(1) or '#' + m.group(2))
    m = IG.search(u)
    if m:
        return 'ig:' + m.group(1)
    m = XS.search(u)
    if m:
        return 'x:' + m.group(1)
    if platform == 'Medium' or 'medium.com' in u:
        m = MD.search(u.split('?')[0])
        if m:
            return 'md:' + m.group(1)
    p = urlsplit(u)
    return (p.netloc.lower().removeprefix('www.') + p.path.rstrip('/')).lower()


def load(path, default):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


def excerpt(text, n=220):
    t = re.sub(r'https?://\S+', '', text or '')
    t = re.sub(r'^(## |• |> )', '', t, flags=re.M)
    t = re.sub(r'\s+', ' ', t).strip()
    if len(t) <= n:
        return t
    cut = t[:n]
    return cut[:cut.rfind(' ')] + '…' if ' ' in cut else cut + '…'


UNDATED = ('Only Substack records the day you saved something. The other sites get a date once a sync runs '
           '(firstseen.json).')


def _day(r, first):
    """The day a save was made: first seen by a sync or dated by the site, '' when neither is known."""
    return max(first.get(norm(r.get('url', ''), r.get('platform', ''))) or '', r.get('saved') or '')


def week(data, days, today):
    lib = load(os.path.join(data, 'library.json'), [])
    first = load(os.path.join(data, 'firstseen.json'), {})
    start = (today - timedelta(days=days - 1)).isoformat()
    end = today.isoformat()
    picked = []
    for r in lib:
        d = _day(r, first)
        if d and start <= d <= end:
            picked.append((d, r))
    picked.sort(key=lambda x: (x[0], ORDER.index(x[1]['platform']) if x[1]['platform'] in ORDER else 9), reverse=True)
    return start, end, [r for _, r in picked], len(lib), bool(first)


def render(data, days, today):
    start, end, recs, total, has_first = week(data, days, today)
    texts = load(os.path.join(data, 'posts.json'), {})
    full = load(os.path.join(data, 'fulltext.json'), {})
    out = [f'# OmniSave digest, {start} to {end}', '']
    by_p = Counter(r['platform'] for r in recs)
    if not recs:
        out += [f'No new saves in these {days} days. The library holds {total} saves.', '']
        lib, first = load(os.path.join(data, 'library.json'), []), load(os.path.join(data, 'firstseen.json'), {})
        newest = max((d for d in (_day(r, first) for r in lib) if d and d <= end), default='')
        if newest:
            out += [f'The newest save with a known date is from {newest}: ask for more days to reach it.', '']
        if not has_first:
            out += [UNDATED, '']
        return '\n'.join(out) + '\n'
    out += [f'{len(recs)} new save{"" if len(recs) == 1 else "s"}: ' + ', '.join(f'{by_p[p]} {p}' for p in ORDER if by_p[p]) + f'. The library now holds {total}.', '']
    if not has_first:
        out += [UNDATED, '']
    topics = Counter(r.get('topic') or 'Other' for r in recs)
    out += ['## Topics', ''] + [f'- {t}: {n}' for t, n in topics.most_common()] + ['']
    authors = Counter(r.get('author') for r in recs if r.get('author'))
    top = [(a, n) for a, n in authors.most_common(5) if n > 1]
    if top:
        out += ['## Saved most from', ''] + [f'- {a}: {n}' for a, n in top] + ['']
    out += ['## Saves', '']
    groups = defaultdict(list)
    for r in recs:
        groups[r.get('topic') or 'Other'].append(r)
    n = 0
    for t, _ in topics.most_common():
        out += [f'### {t}', '']
        for r in groups[t]:
            n += 1
            k = hk(r.get('url') or (r['platform'] + '|' + r['title']))
            body = texts.get(k) or (full.get(k) if isinstance(full.get(k), str) else '') or r.get('gist', '')
            who = ' · '.join(x for x in (r.get('author'), r['platform'], r.get('source') if r['platform'] in ('Substack', 'Medium') else '') if x)
            out.append(f'{n}. [{r["title"]}]({r["url"]}) — {who}')
            ex = excerpt(body)
            if ex and ex != r['title']:
                out.append(f'   {ex}')
        out.append('')
    return '\n'.join(out) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--data', default=os.environ.get('OMNISAVE_DATA', os.path.join(ROOT, 'data', 'omnisave')))
    ap.add_argument('--out', default=None, help='folder for the digest (default: <data>/digests)')
    ap.add_argument('--days', type=int, default=7)
    ap.add_argument('--today', default=None)
    ap.add_argument('--print', action='store_true', help='also print the digest, so a scheduled run needs no second step to read it')
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else date.today()
    out = a.out or os.path.join(a.data, 'digests')
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, f'digest-{today.isoformat()}.md')
    text = render(a.data, a.days, today)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)
    print(path)
    if a.print:
        print(text)


if __name__ == '__main__':
    main()
