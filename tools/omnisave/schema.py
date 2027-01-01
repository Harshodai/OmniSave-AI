"""The one data shape every OmniSave tool writes and checks before it trusts a file.

Platform files (linkedin.json ...): a list of dicts with string FIELDS, one per save.
Data library.json / library.csv: the same dicts plus 'topic' (combine.py).
Page library.json (apps/omnisave-web or the published page): a list of ARRAYS in PAGE_KEYS
order. The page reads arrays; a list of dicts here is what blanked the page on Dec 5.
posts.json / fulltext.json: {record key: text}; fulltext.json may also hold '_pv'.

  python3 tools/omnisave/schema.py check [DATA_DIR] [--page DIR]   # exit 1 on any error
"""
import json, os, sys

PLATFORMS = ['LinkedIn', 'Medium', 'Substack', 'Instagram', 'X', 'YouTube']
FILES = {'LinkedIn': 'linkedin', 'Medium': 'medium', 'Substack': 'substack', 'Instagram': 'instagram', 'X': 'x', 'YouTube': 'youtube'}
FIELDS = ['platform', 'title', 'gist', 'author', 'source', 'url', 'published', 'saved']
PAGE_KEYS = FIELDS + ['topic']


class Problems:
    def __init__(self):
        self.errors, self.warnings = [], []

    def err(self, m):
        self.errors.append(m)

    def warn(self, m):
        self.warnings.append(m)

    @property
    def ok(self):
        return not self.errors


def _load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def check_platform(platform, recs, pr, where=''):
    from keys import norm
    where = where or FILES[platform] + '.json'
    if not isinstance(recs, list):
        pr.err(f'{where}: expected a list of saves, got {type(recs).__name__}')
        return
    keys = set()
    for i, r in enumerate(recs):
        if not isinstance(r, dict):
            pr.err(f'{where}[{i}]: expected an object, got {type(r).__name__}')
            continue
        bad = [f for f in FIELDS if not isinstance(r.get(f, ''), str)]
        if bad:
            pr.err(f'{where}[{i}]: fields {bad} are not text')
        if r.get('platform') != platform:
            pr.err(f'{where}[{i}]: platform is {r.get("platform")!r}, not {platform}')
        if not (r.get('url') or r.get('title')):
            pr.err(f'{where}[{i}]: has neither a link nor a title')
        k = norm(r.get('url', ''), platform)
        if not k:
            pr.warn(f'{where}[{i}]: no link, so it cannot be deduplicated')
        elif k in keys:
            pr.err(f'{where}[{i}]: the same save twice ({k})')
        keys.add(k)
        if len(pr.errors) > 20:
            pr.err(f'{where}: too many problems, stopped checking')
            return


def check_page_library(rows, pr, where='page library.json'):
    """What the page's loader needs: arrays in PAGE_KEYS order, a known platform, text everywhere."""
    if not isinstance(rows, list) or not rows:
        pr.err(f'{where}: expected a non-empty list')
        return
    n_bad = 0
    for i, a in enumerate(rows):
        if not isinstance(a, list):
            pr.err(f'{where}[{i}]: is a {type(a).__name__}; the page reads arrays in {PAGE_KEYS} order')
            return
        if len(a) != len(PAGE_KEYS) or not all(isinstance(v, str) for v in a):
            pr.err(f'{where}[{i}]: needs {len(PAGE_KEYS)} text values, has {len(a)}')
            n_bad += 1
        elif a[0] not in PLATFORMS:
            pr.err(f'{where}[{i}]: unknown platform {a[0]!r}')
            n_bad += 1
        elif not (a[1] or a[5]):
            pr.err(f'{where}[{i}]: no title and no link')
            n_bad += 1
        if n_bad > 20:
            pr.err(f'{where}: too many problems, stopped checking')
            return


def check_text_store(obj, pr, where):
    if not isinstance(obj, dict):
        pr.err(f'{where}: expected an object of key -> text')
        return
    for k, v in obj.items():
        if k == '_pv':
            continue
        if not isinstance(v, str):
            pr.err(f'{where}[{k}]: text is a {type(v).__name__}')
            return


def counts(d, pdir=None):
    """Saves per platform in the data folder (None when the file is missing or unreadable)."""
    pdir = pdir or (os.path.join(d, 'platforms') if os.path.isdir(os.path.join(d, 'platforms')) else d)
    out = {}
    for p, f in FILES.items():
        try:
            v = _load(os.path.join(pdir, f + '.json'))
            out[p] = len(v) if isinstance(v, list) else None
        except (OSError, ValueError):
            out[p] = None
    return out


def check_all(d, page=None):
    """Checks every file a sync writes. Returns Problems."""
    pr = Problems()
    pdir = os.path.join(d, 'platforms') if os.path.isdir(os.path.join(d, 'platforms')) else d
    total = 0
    for p, f in FILES.items():
        path = os.path.join(pdir, f + '.json')
        if not os.path.exists(path):
            if p != 'YouTube':   # only there once a video has been saved
                pr.warn(f'{f}.json is missing')
            continue
        try:
            recs = _load(path)
        except ValueError as e:
            pr.err(f'{f}.json is not valid JSON ({e})')
            continue
        check_platform(p, recs, pr)
        total += len(recs) if isinstance(recs, list) else 0
    for name in ('posts.json', 'fulltext.json'):
        path = os.path.join(d, name)
        if os.path.exists(path):
            try:
                check_text_store(_load(path), pr, name)
            except ValueError as e:
                pr.err(f'{name} is not valid JSON ({e})')
    lib = os.path.join(d, 'library.json')
    if os.path.exists(lib):
        try:
            rows = _load(lib)
            if not isinstance(rows, list) or (rows and not isinstance(rows[0], dict)):
                pr.err('data library.json: expected a list of objects')
            elif total and len(rows) < total * 0.98:
                pr.err(f'data library.json has {len(rows)} saves, the platform files {total}')
        except ValueError as e:
            pr.err(f'data library.json is not valid JSON ({e})')
    if page:
        path = os.path.join(page, 'library.json')
        try:
            rows = _load(path)
            check_page_library(rows, pr)
            if isinstance(rows, list) and total and len(rows) < total * 0.98:
                pr.err(f'page library.json has {len(rows)} saves, the platform files {total}')
        except (OSError, ValueError) as e:
            pr.err(f'page library.json could not be read ({e})')
    return pr


def compare_counts(before, after, max_drop=0.0):
    """A sync never deletes saves, so a platform that shrinks means something went wrong."""
    errs = []
    for p in PLATFORMS:
        b, a = before.get(p), after.get(p)
        if b and a is None:
            errs.append(f'{p}: file vanished (had {b})')
        elif b and a is not None and a < b * (1 - max_drop):
            errs.append(f'{p}: dropped from {b} to {a} saves')
    return errs


def main(argv=None):
    import argparse
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description='Check the OmniSave data files')
    ap.add_argument('cmd', choices=['check'])
    ap.add_argument('data', nargs='?', default=os.environ.get('OMNISAVE_DATA', 'data/omnisave'))
    ap.add_argument('--page', help='folder holding the page library.json')
    a = ap.parse_args(argv)
    pr = check_all(a.data, a.page)
    for w in pr.warnings[:10]:
        print('warning:', w)
    for e in pr.errors:
        print('error:', e)
    print('ok' if pr.ok else f'{len(pr.errors)} problems', counts(a.data))
    return 0 if pr.ok else 1


if __name__ == '__main__':
    sys.exit(main())
