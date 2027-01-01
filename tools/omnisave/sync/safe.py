"""Snapshots for a sync: copy every file a sync may change before it writes, and put them back
if the result fails its checks. Snapshots are gzip tarballs in DATA/snapshots/, newest KEEP kept.

  python3 tools/omnisave/sync/safe.py list
  python3 tools/omnisave/sync/safe.py restore [NAME] [--page DIR]   # NAME defaults to the newest
"""
import argparse, io, os, sys, tarfile
from datetime import datetime

KEEP = 5
DATA_FILES = ['linkedin.json', 'medium.json', 'substack.json', 'instagram.json', 'x.json', 'youtube.json',
              'posts.json', 'fulltext.json', 'firstseen.json', 'people.json', 'channels.json', 'meta.json', 'library.json', 'library.csv']
PAGE_FILES = ['library.json', 'meta.json']


def snapdir(d):
    return os.path.join(d, 'snapshots')


def _pdir(d):
    p = os.path.join(d, 'platforms')
    return p if os.path.isdir(p) else d


def _members(d, page):
    pd = _pdir(d)
    for f in DATA_FILES:
        base = pd if f.split('.')[0] in ('linkedin', 'medium', 'substack', 'instagram', 'x', 'youtube') else d
        yield 'data/' + f, os.path.join(base, f)
    if page:
        for f in PAGE_FILES:
            yield 'page/' + f, os.path.join(page, f)


def snapshot(d, page=None, label='sync'):
    os.makedirs(snapdir(d), exist_ok=True)
    name = datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + label + '.tar.gz'
    path = os.path.join(snapdir(d), name)
    with tarfile.open(path + '.tmp', 'w:gz') as tf:
        for arc, src in _members(d, page):
            if os.path.exists(src):
                tf.add(src, arcname=arc)
    os.replace(path + '.tmp', path)
    prune(d)
    return path


def prune(d, keep=KEEP):
    snaps = list_snaps(d)
    for s in snaps[:-keep]:
        os.remove(os.path.join(snapdir(d), s))


def list_snaps(d):
    try:
        return sorted(f for f in os.listdir(snapdir(d)) if f.endswith('.tar.gz'))
    except FileNotFoundError:
        return []


def restore(path, d, page=None):
    """Puts back every file the snapshot holds. Files it doesn't hold are left alone."""
    targets = dict(_members(d, page))
    put = []
    with tarfile.open(path, 'r:gz') as tf:
        for m in tf.getmembers():
            dst = targets.get(m.name)
            if not dst or not m.isfile():
                continue  # only the known file names, never a path from inside the archive
            data = tf.extractfile(m).read()
            tmp = dst + '.restore'
            with open(tmp, 'wb') as fh:
                fh.write(data)
            os.replace(tmp, dst)
            put.append(m.name)
    return put


def main(argv=None):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap = argparse.ArgumentParser(description='List or restore OmniSave sync snapshots')
    ap.add_argument('cmd', choices=['list', 'restore'])
    ap.add_argument('name', nargs='?')
    ap.add_argument('--page')
    a = ap.parse_args(argv)
    d = os.environ.get('OMNISAVE_DATA', 'data/omnisave')
    snaps = list_snaps(d)
    if a.cmd == 'list':
        print('\n'.join(snaps) or 'no snapshots')
        return 0
    if not snaps:
        print('no snapshots')
        return 1
    name = a.name or snaps[-1]
    print('restored', restore(os.path.join(snapdir(d), name), d, a.page))
    return 0


if __name__ == '__main__':
    sys.exit(main())
