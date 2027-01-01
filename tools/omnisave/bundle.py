"""A whole library in one file, to move it between computers.

  omnisave export [FILE]     write omnisave-library-<date>.zip (default: in Downloads)
  omnisave import FILE.zip   merge a library zip into this one: adds saves and fills in text, never removes

The zip holds the data files only (the platform files, posts.json, fulltext.json, firstseen.json,
library.json, meta.json), flat. Importing merges rather than replaces, so saves collected on this computer
stay, and a save keeps the longer of its two texts. A snapshot is taken first and put back if anything fails.
"""
import json, os, re, sys, zipfile
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import store  # noqa: E402

PLATFORM_FILES = [store.FILES[p] + '.json' for p in store.PLATFORMS]
TEXT_FILES = ['posts.json', 'fulltext.json']
NAMES = PLATFORM_FILES + TEXT_FILES + ['library.json', 'firstseen.json', 'meta.json', 'channels.json', 'people.json']
MAX_BYTES = 1 << 30          # 1 GB unpacked: far above any real library, well below a zip bomb's damage
PATTERN = re.compile(r'^omnisave-library-.*\.zip$')


def is_bundle(path):
    """A zip that holds at least one library data file."""
    try:
        if not zipfile.is_zipfile(path):
            return False
        with zipfile.ZipFile(path) as z:
            return any(os.path.basename(n) in NAMES for n in z.namelist())
    except OSError:
        return False


def _path(d, name):
    return os.path.join(store.pdir(d) if name in PLATFORM_FILES else d, name)


def read_bundle(path):
    """{name: parsed JSON} for the known data files in the zip. Other entries, and any folders in the
    names, are ignored, so nothing in the zip can choose where a file is written."""
    out = {}
    with zipfile.ZipFile(path) as z:
        infos = [i for i in z.infolist() if not i.is_dir() and os.path.basename(i.filename) in NAMES]
        if sum(i.file_size for i in infos) > MAX_BYTES:
            raise ValueError(f'{os.path.basename(path)} unpacks to more than 1 GB, which no library needs.')
        for i in infos:
            name = os.path.basename(i.filename)
            try:
                out[name] = json.loads(z.read(i).decode('utf-8'))
            except (ValueError, UnicodeDecodeError) as e:
                raise ValueError(f'{name} in {os.path.basename(path)} is not valid JSON ({e}).')
    if not out:
        raise ValueError(f'{os.path.basename(path)} holds no OmniSave library files.')
    for name, v in out.items():
        want = list if name in PLATFORM_FILES or name in ('library.json', 'channels.json', 'people.json') else dict
        if not isinstance(v, want):
            raise ValueError(f'{name} in {os.path.basename(path)} should hold a JSON {want.__name__}.')
    return out


def _merge_records(mine, theirs):
    """Saves from both, keyed like the page keys them; a save in both keeps this library's fields and
    takes the other's for fields it has empty."""
    by, order = {}, []
    theirs = theirs if isinstance(theirs, list) else []
    for r in list(mine) + list(theirs):
        if not isinstance(r, dict):
            continue
        k = store.rec_key(r)
        if k not in by:
            by[k] = dict(r)
            order.append(k)
        else:
            cur = by[k]
            for f, v in r.items():
                if v and not cur.get(f):
                    cur[f] = v
    return [by[k] for k in order]


def _merge_text(mine, theirs, pv_mine=None, pv_theirs=None):
    """Each save keeps the longer text; a paywall-preview flag follows the text it belongs to."""
    out, pv, filled = dict(mine), dict(pv_mine or {}), 0
    for k, t in theirs.items():
        if k == '_pv' or not isinstance(t, str):
            continue
        old = out.get(k) if isinstance(out.get(k), str) else ''
        if len(t) > len(old):
            out[k] = t
            filled += 1
            if (pv_theirs or {}).get(k):
                pv[k] = True
            else:
                pv.pop(k, None)
    return out, pv, filled


def _keys(d):
    return {store.rec_key(r) for r in store.records(d)}


def merge_into(d, data):
    """Merges parsed bundle files into library d. Returns {'new': saves added, 'filled': texts added or longer}."""
    before = _keys(d)
    plat = [n for n in PLATFORM_FILES if n in data]
    for name in plat:
        mine = store.load(_path(d, name), [])
        _write(_path(d, name), _merge_records(mine if isinstance(mine, list) else [], data[name]))
    filled = 0
    for name in TEXT_FILES:
        if name not in data:
            continue
        mine = store.load(_path(d, name), {})
        mine = mine if isinstance(mine, dict) else {}
        if name == 'fulltext.json':
            out, pv, n = _merge_text(mine, data[name], mine.get('_pv'), data[name].get('_pv'))
            out['_pv'] = pv
        else:
            out, _, n = _merge_text(mine, data[name])
        filled += n
        _write(_path(d, name), out)
    if 'firstseen.json' in data:
        mine = store.load(_path(d, 'firstseen.json'), {})
        mine = mine if isinstance(mine, dict) else {}
        for k, v in data['firstseen.json'].items():
            if isinstance(v, str) and v and (not mine.get(k) or v < mine[k]):
                mine[k] = v
        _write(_path(d, 'firstseen.json'), mine)
    if 'channels.json' in data:
        mine = store.load(_path(d, 'channels.json'), [])
        mine = mine if isinstance(mine, list) else []
        have = {str(c.get('id', '')).lower() for c in mine if isinstance(c, dict)}
        _write(_path(d, 'channels.json'), mine + [c for c in data['channels.json']
                                                  if isinstance(c, dict) and str(c.get('id', '')).lower() not in have])
    if 'people.json' in data:
        mine = store.load(_path(d, 'people.json'), [])
        mine = mine if isinstance(mine, list) else []
        have = {str(p.get('name', '')).lower() for p in mine if isinstance(p, dict)}
        _write(_path(d, 'people.json'), mine + [p for p in data['people.json']
                                                if isinstance(p, dict) and str(p.get('name', '')).lower() not in have])
    mine = store.load(_path(d, 'meta.json'), {})
    mine = mine if isinstance(mine, dict) else {}
    theirs = str((data.get('meta.json') or {}).get('collected') or '')
    if theirs > str(mine.get('collected') or ''):
        mine['collected'] = theirs
        _write(_path(d, 'meta.json'), mine)
    if plat:
        # library.json (titles tidied, topics added) is built from the platform files, and the index reads it
        # first, so build it again from the merged files rather than trust either copy
        import combine, contextlib, io
        combine.D, combine.PDIR = d, store.pdir(d)
        with contextlib.redirect_stdout(io.StringIO()):
            combine.main(os.path.join(d, 'site'))
    elif 'library.json' in data:
        mine = store.load(_path(d, 'library.json'), [])
        _write(_path(d, 'library.json'), _merge_records(mine if isinstance(mine, list) else [], data["library.json"]))
    return {'new': len(_keys(d) - before), 'filled': filled}


def _write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh, ensure_ascii=False)
    os.replace(tmp, path)


def import_bundle(path, d=None):
    """Merges a library zip into d (default: the library in use), with a snapshot put back on failure."""
    d = d or store.data_dir()
    data = read_bundle(path)
    sys.path.insert(0, os.path.join(HERE, 'sync'))
    import safe
    snap = safe.snapshot(d, label='import')
    existed = {n for n in NAMES if os.path.exists(_path(d, n))}
    try:
        got = merge_into(d, data)
        db = store.connect(d, rebuild=True)
        total = db.execute('SELECT COUNT(*), SUM(text_len > 0) FROM saves').fetchone()
        db.close()
    except Exception as e:
        safe.restore(snap, d)
        for n in set(NAMES) - existed:   # files this import made: the snapshot can't put back their absence
            try:
                os.remove(_path(d, n))
            except OSError:
                pass
        raise ValueError(f'Import of {os.path.basename(path)} stopped and the library is as it was '
                         f'({type(e).__name__}: {e}).')
    return (f"Imported {os.path.basename(path)} into {d}: {got['new']} new save{'s' if got['new'] != 1 else ''}, "
            f"{got['filled']} text{'s' if got['filled'] != 1 else ''} added or made longer. "
            f"The library now has {total[0]} saves, {total[1] or 0} with text.")


def export_bundle(d=None, out=None):
    d = d or store.data_dir()
    if out is None:
        downloads = os.path.join(os.path.expanduser('~'), 'Downloads')
        out = os.path.join(downloads if os.path.isdir(downloads) else d, f'omnisave-library-{date.today().isoformat()}.zip')
    out = os.path.abspath(os.path.expanduser(out))
    names = [n for n in NAMES if os.path.exists(_path(d, n))]
    if not any(n in names for n in PLATFORM_FILES + ['library.json']):
        raise ValueError(f'There is no library to export in {d}.')
    tmp = out + '.tmp'
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for n in names:
            z.write(_path(d, n), n)
    os.replace(tmp, out)
    return out


def found_bundles(folders=None):
    """Library zips in Downloads (and the extra folders given), newest first."""
    folders = folders or [os.path.join(os.path.expanduser('~'), 'Downloads')]
    got = []
    for f in folders:
        try:
            got += [os.path.join(f, n) for n in os.listdir(f) if PATTERN.match(n)]
        except OSError:
            pass
    return sorted(got, key=lambda p: os.path.getmtime(p), reverse=True)


def age_days(collected, today=None):
    """Days since the library was last collected ('' or a bad date: None)."""
    try:
        y, m, dd = (int(x) for x in str(collected)[:10].split('-'))
        return ((today or date.today()) - date(y, m, dd)).days
    except (ValueError, TypeError):
        return None


