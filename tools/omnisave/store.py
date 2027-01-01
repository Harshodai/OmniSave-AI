"""OmniSave local library: where the data lives, and a small search index over it.

Everything here is Python's standard library (sqlite3 with FTS5), so the MCP server and the
command line need nothing installed. The data stays on your computer, in OMNISAVE_DATA
(default ~/.omnisave): the platform files, posts.json, fulltext.json, library.json and
firstseen.json that merge.py writes. index.db beside them is only a cache: it is rebuilt
by itself whenever those files change, and deleting it loses nothing.

Every function returns short plain text or small dicts, sized for a model's context: the
index does the reading, so a question costs a few hundred tokens, not the library.
"""
import json, os, re, sqlite3, time
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
PLATFORMS = ['LinkedIn', 'Medium', 'Substack', 'Instagram', 'X', 'YouTube']
FILES = {'LinkedIn': 'linkedin', 'Medium': 'medium', 'Substack': 'substack', 'Instagram': 'instagram', 'X': 'x', 'YouTube': 'youtube'}
POSTS = {'LinkedIn', 'Instagram', 'X'}
SCHEMA_VERSION = '1'
PASSAGE = 900          # characters per indexed passage
WORD = re.compile(r"[\w][\w'+#.-]*", re.U)
LONE = re.compile('[\ud800-\udfff]')   # half of an emoji or math letter that a site's text was cut through


def fix(s):
    """Text without lone surrogates. JSON can hold them, but UTF-8 (sqlite, the MCP pipe) cannot,
    so one cut emoji would otherwise stop the index build or the server's reply."""
    return LONE.sub('', s) if isinstance(s, str) and LONE.search(s) else s


def data_dir():
    """OMNISAVE_DATA if set, else ~/.omnisave (made on first use)."""
    d = (os.environ.get('OMNISAVE_DATA') or '').strip() or os.path.join(os.path.expanduser('~'), '.omnisave')
    # a full path, so `setup` writes one an app can use from any folder, and "~/x" in quotes still works
    d = os.path.abspath(os.path.expandvars(os.path.expanduser(d)))
    os.makedirs(d, exist_ok=True)
    os.environ['OMNISAVE_DATA'] = d   # merge.py and digest.py read the same variable
    return d


def pdir(d):
    p = os.path.join(d, 'platforms')
    return p if os.path.isdir(p) else d


def load(path, default):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (FileNotFoundError, ValueError):
        return default


def hk(s):
    """The record key the page uses: FNV-1a over UTF-16 code units, base 36 (same as keys.hk)."""
    b = s.encode('utf-16-le', 'surrogatepass')   # JS hashes a lone surrogate as one code unit too
    h = 2166136261
    for i in range(0, len(b), 2):
        h = ((h ^ int.from_bytes(b[i:i + 2], 'little')) * 16777619) & 0xffffffff
    digits, o = '0123456789abcdefghijklmnopqrstuvwxyz', ''
    while True:
        o, h = digits[h % 36] + o, h // 36
        if h == 0:
            return o


def rec_key(r):
    return hk(r.get('url') or (r.get('platform', '') + '|' + r.get('title', '')))


def records(d):
    """Every save, from library.json if a build made it, else straight from the platform files."""
    lib = load(os.path.join(d, 'library.json'), None)
    if isinstance(lib, list) and lib and isinstance(lib[0], dict):
        return lib
    out = []
    for p in PLATFORMS:
        out += [dict(r, platform=r.get('platform') or p) for r in load(os.path.join(pdir(d), FILES[p] + '.json'), [])]
    return out


def _sources(d):
    names = [os.path.join(d, f) for f in ('library.json', 'posts.json', 'fulltext.json', 'firstseen.json')]
    names += [os.path.join(pdir(d), FILES[p] + '.json') for p in PLATFORMS]
    sig = []
    for n in names:
        try:
            st = os.stat(n)
            sig.append(f'{os.path.basename(n)}:{st.st_size}:{int(st.st_mtime)}')
        except FileNotFoundError:
            pass
    return SCHEMA_VERSION + '|' + ';'.join(sig)


def chunks(text, size=PASSAGE):
    out, cur, n = [], [], 0
    for para in re.split(r'\n+', text or ''):
        para = para.strip()
        if not para:
            continue
        while len(para) > size * 1.5:          # one huge paragraph: cut on a space
            cut = para.rfind(' ', 0, size)
            cut = cut if cut > size // 2 else size
            if cur:
                out.append(' '.join(cur)); cur, n = [], 0
            out.append(para[:cut]); para = para[cut:].strip()
        if cur and n + len(para) > size:
            out.append(' '.join(cur)); cur, n = [], 0
        cur.append(para); n += len(para) + 1
    if cur:
        out.append(' '.join(cur))
    return out


def text_of(d, key, platform, posts=None, full=None):
    if platform in POSTS:
        posts = posts if posts is not None else load(os.path.join(d, 'posts.json'), {})
        t = posts.get(key)
    else:
        full = full if full is not None else load(os.path.join(d, 'fulltext.json'), {})
        t = full.get(key)
    return fix(t) if isinstance(t, str) else ''


def connect(d=None, rebuild=False):
    """Open index.db, rebuilding it first when the data files changed since it was built."""
    d = d or data_dir()
    path = os.path.join(d, 'index.db')
    sig = _sources(d)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        cur = db.execute("SELECT v FROM meta WHERE k='sources'").fetchone()
        fresh = cur and cur[0] == sig
    except sqlite3.Error:
        fresh = False
    if rebuild or not fresh:
        db.close()
        build(d, path, sig)
        db = sqlite3.connect(path)
        db.row_factory = sqlite3.Row
    return db


def build(d, path, sig):
    tmp = path + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.executescript('''
      CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
      CREATE TABLE saves(id TEXT PRIMARY KEY, platform TEXT, title TEXT, gist TEXT, author TEXT, source TEXT,
                         url TEXT, published TEXT, saved TEXT, firstseen TEXT, day TEXT, topic TEXT, text_len INT, preview INT);
      CREATE INDEX saves_day ON saves(day);
      CREATE INDEX saves_platform ON saves(platform);
      CREATE VIRTUAL TABLE docs USING fts5(id UNINDEXED, part UNINDEXED, title, author, body,
                                           tokenize='porter unicode61 remove_diacritics 2');
    ''')
    posts = load(os.path.join(d, 'posts.json'), {})
    full = load(os.path.join(d, 'fulltext.json'), {})
    pv = full.get('_pv', {}) if isinstance(full, dict) else {}
    first = load(os.path.join(d, 'firstseen.json'), {})
    norm = _norm()
    seen = set()
    for r in records(d):
        k = rec_key(r)   # from the record as stored, so it matches the keys in posts.json and fulltext.json
        r = {k2: fix(v) for k2, v in r.items()}
        p = r.get('platform') or ''
        if k in seen:
            continue
        seen.add(k)
        fs = first.get(norm(r.get('url', ''), p), '') if norm else ''
        saved = r.get('saved') or ''
        day = max(x for x in (fs, saved) if x) if (fs or saved) else (r.get('published') or '')
        text = text_of(d, k, p, posts, full)
        db.execute('INSERT INTO saves VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (k, p, r.get('title', ''), r.get('gist', ''), r.get('author', ''), r.get('source', ''), r.get('url', ''),
                    r.get('published', ''), saved, fs, day, r.get('topic', ''), len(text), 1 if pv.get(k) else 0))
        head = ' '.join(x for x in (r.get('gist', ''), r.get('source', ''), r.get('topic', '')) if x)
        db.execute('INSERT INTO docs VALUES (?,?,?,?,?)', (k, 0, r.get('title', ''), r.get('author', ''), head))
        for i, c in enumerate(chunks(text), 1):
            db.execute('INSERT INTO docs VALUES (?,?,?,?,?)', (k, i, r.get('title', ''), '', c))
    db.execute("INSERT INTO meta VALUES ('sources', ?)", (sig,))
    db.execute("INSERT INTO meta VALUES ('built', ?)", (time.strftime('%Y-%m-%d %H:%M'),))
    db.commit()
    db.close()
    os.replace(tmp, path)


def _norm():
    try:
        import sys
        sys.path.insert(0, HERE)
        from keys import norm
        return norm
    except ImportError:
        return None


# ---------- queries ----------

STOP = set('a an and are as at be by for from how i in is it me my of on or that the this to was what when where which who why with you your did do does about any have has saved save saves posts post'.split())


def fts_query(q, any_word=False):
    words = [w.strip(".'-+#").lower() for w in WORD.findall(q or '')]
    words = [w for w in words if w and (w not in STOP or len(words) <= 2)]
    if not words:
        return ''
    terms = ['"' + w.replace('"', '') + '"' + ('*' if len(w) >= 4 and i == len(words) - 1 else '') for i, w in enumerate(words)]
    return (' OR ' if any_word else ' AND ').join(terms)


def platform_name(p):
    if not p:
        return ''
    for name in PLATFORMS:
        if name.lower() == str(p).strip().lower() or (name == 'X' and str(p).strip().lower() in ('twitter', 'x.com')):
            return name
    raise ValueError(f'unknown platform {p!r}; use one of {", ".join(PLATFORMS)}')


def period(since='', until='', days=None):
    """Turns '2026-11', 'last 30 days' style inputs into ISO day bounds."""
    def day(s, end=False):
        s = str(s or '').strip()
        if not s:
            return ''
        if re.fullmatch(r'\d{4}', s):
            return s + ('-12-31' if end else '-01-01')
        if re.fullmatch(r'\d{4}-\d{2}', s):
            return s + ('-31' if end else '-01')
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', s):
            return s
        raise ValueError(f'dates look like 2026-11-30, 2026-11 or 2026, not {s!r}')
    lo, hi = day(since), day(until, True)
    if days:
        days = max(1, min(int(days), 36500))   # a century back is everything; more would overflow the date
        lo = max(lo, (date.today() - timedelta(days=days - 1)).isoformat())
    return lo, hi


def _filters(platform='', since='', until='', days=None, author='', topic='', ids=None):
    where, args = [], []
    if ids is not None:       # one followed person: a JSON list, so thousands of ids are one argument
        where.append('s.id IN (SELECT value FROM json_each(?))'); args.append(json.dumps(sorted(ids)))
    p = platform_name(platform)
    if p:
        where.append('s.platform = ?'); args.append(p)
    lo, hi = period(since, until, days)
    if lo:
        where.append('s.day >= ?'); args.append(lo)
    if hi:
        where.append("s.day <= ? AND s.day != ''"); args.append(hi)
    if author:
        where.append('s.author LIKE ?'); args.append('%' + str(author).strip() + '%')
    if topic:
        where.append('s.topic LIKE ?'); args.append('%' + str(topic).strip() + '%')
    return where, args


def search(db, query, limit=10, mode='saves', **flt):
    """Ranked saves (mode 'saves', one row per save) or passages (mode 'passages', the best
    passage of each save). Tries every word first, then any word, so a long question still finds
    something. Passages are then ranked all together. Returns (rows, total_matching_saves, used_any_word)."""
    where, args = _filters(**flt)
    extra = (' AND ' + ' AND '.join(where)) if where else ''
    body_only = " AND d.part > 0" if mode == 'passages' else ''
    best, order, loose = {}, [], False
    for any_word in (False, True):
        fq = fts_query(query, any_word)
        if not fq:
            return [], 0, False
        sql = f'''SELECT d.id, d.part, bm25(docs, 0, 0, 6.0, 2.0, 1.0) AS score,
                         snippet(docs, 4, '', '', '…', 40) AS snip, d.body AS body
                  FROM docs d JOIN saves s ON s.id = d.id
                  WHERE docs MATCH ?{body_only}{extra} ORDER BY score LIMIT 400'''
        try:
            hits = db.execute(sql, [fq] + args).fetchall()
            if mode == 'passages' and len({h['id'] for h in hits}) < limit:
                # saves with no text yet: fall back to their title and summary
                hits = list(hits) + db.execute(sql.replace(body_only, ''), [fq] + args).fetchall()
        except sqlite3.OperationalError:
            hits = []
        before = len(order)
        strict, order = order, []
        for h in hits:
            best.setdefault(h['id'], h)
            if h['id'] not in order:
                order.append(h['id'])
        # too few saves hold every word, so rank them with the rest: a long text that happens to hold
        # each word somewhere would otherwise come before a post that is about the question
        # (passages only: a keyword search promises the saves with every word first)
        rest = [k for k in strict if k not in order]
        order = order + rest if mode == 'passages' else strict + [k for k in order if k not in strict]
        if any_word and len(order) > before:
            loose = True
        # every word first; top up with any word when that finds too few
        if len(order) >= limit or len(fts_query(query, True).split(' OR ')) < 2:
            break
    rows = []
    for k in order[:limit]:
        s = db.execute('SELECT * FROM saves WHERE id=?', (k,)).fetchone()
        rows.append((s, best[k]))
    return rows, len(order), loose


def listing(db, limit=20, offset=0, sort='newest', **flt):
    where, args = _filters(**flt)
    w = ('WHERE ' + ' AND '.join(where)) if where else ''
    o = 'ASC' if sort == 'oldest' else 'DESC'
    total = db.execute(f'SELECT COUNT(*) FROM saves s {w}', args).fetchone()[0]
    rows = db.execute(f"SELECT * FROM saves s {w} ORDER BY (s.day = '') ASC, s.day {o}, s.rowid ASC LIMIT ? OFFSET ?",
                      args + [limit, offset]).fetchall()
    return rows, total


def get(db, key):
    key = str(key or '').strip()
    if not key:
        return None
    s = db.execute('SELECT * FROM saves WHERE id=?', (key,)).fetchone()
    if s is None:
        s = db.execute('SELECT * FROM saves WHERE url=?', (key,)).fetchone()
    if s is None and '/' in key and len(key) >= 12:
        # part of a link (no scheme, a trailing slash, tracking bits cut off); never a bare word, which would
        # match some random save
        esc = key.rstrip('/').replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        s = db.execute("SELECT * FROM saves WHERE url LIKE ? ESCAPE '\\'", ('%' + esc + '%',)).fetchone()
    return s


def stats(db, d):
    by = {r[0]: (r[1], r[2], r[3]) for r in db.execute(
        "SELECT platform, COUNT(*), SUM(text_len > 0), MAX(day) FROM saves GROUP BY platform")}
    meta = load(os.path.join(d, 'meta.json'), {})
    rep_dir = os.path.join(d, 'sync-reports')
    last = None
    if os.path.isdir(rep_dir):
        reps = sorted(f for f in os.listdir(rep_dir) if f.endswith('.json'))
        last = load(os.path.join(rep_dir, reps[-1]), None) if reps else None
    built = db.execute("SELECT v FROM meta WHERE k='built'").fetchone()
    return {'platforms': by, 'collected': meta.get('collected', ''), 'last_report': last,
            'index_built': built[0] if built else '', 'data': d}
