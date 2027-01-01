"""The OmniSave actions, as short plain text. The MCP server and the command line both
call these, so Claude and a person at a terminal get the same answers.

Every answer is capped (MAX_CHARS, about 2,000 tokens) and gives each save a short id
that read_save takes, so a model can look first and read only what it needs.
"""
import glob, hashlib, io, json, os, re, sys, contextlib
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import store  # noqa: E402

MAX_CHARS = 8000
SIGN_IN = 'LinkedIn, Instagram, X and members-only Medium or Substack pages need the user\'s own sign-in.'


class NotFound(ValueError):
    """An id that matches no save: the MCP server reports it as an error, the command line exits 2."""


def _words(text, what):
    text = re.sub(r'\s+', ' ', str(text or '').replace('\x00', ' ')).strip()[:2000]
    if not re.search(r'\w', text):
        raise ValueError(f'give some {what} to look for, like "rag evaluation".')
    return text


def _cap(text, limit=MAX_CHARS):
    if len(text) <= limit:
        return text
    cut = text[:limit]
    return cut[:cut.rfind('\n')] + '\n… (cut to keep this short: ask for fewer results or use offset)'


def _q(text):
    return text if len(text) <= 80 else text[:77] + '…'


def has(s):
    """What OmniSave holds of a save, in a few words, so a model knows whether read_save will help."""
    n = s['text_len'] or 0
    if not n:
        return 'title and summary only'
    if s['platform'] == 'YouTube':
        return f"{s['source']}, {n:,} chars"
    if s['preview']:
        return f'preview only, {n:,} chars (paywalled)'
    return f"{'text' if s['platform'] in store.POSTS else 'full text'}, {n:,} chars"


def _one(s, extra=''):
    when = s['day'] or s['published'] or 'no date'
    who = f" · {s['author']}" if s['author'] else ''
    line = f"[{s['id']}] {s['platform']} · {when}{who} · {has(s)}\n  {s['title']}"
    if extra:
        line += f"\n  {extra}"
    return line + f"\n  {s['url']}"


def _ids(person):
    if not person:
        return None
    import people
    return people.by_person(person, store.data_dir())


def _scope(platform='', since='', until='', days=None, author='', topic='', person=''):
    bits = [x for x in (store.platform_name(platform), f'by {author}' if author else '', f'from {person}' if person else '', f'topic {topic}' if topic else '') if x]
    lo, hi = store.period(since, until, days)
    if lo or hi:
        bits.append(f"{lo or '…'} to {hi or 'now'}")
    return (' (' + ', '.join(bits) + ')') if bits else ''


def _topic(db, topic):
    """(the topic to filter on, a note). Models make up labels ("LLM evals"); filtering on one that no save has
    would answer "nothing saved" about a well covered subject, so it is dropped and the real ones are named."""
    t = str(topic or '').strip()
    if not t or db.execute('SELECT 1 FROM saves WHERE topic LIKE ? LIMIT 1', ('%' + t + '%',)).fetchone():
        return t, ''
    have = [r[0] for r in db.execute("SELECT topic FROM saves WHERE topic != '' GROUP BY topic ORDER BY COUNT(*) DESC LIMIT 20")]
    return '', f'(No topic is called "{_q(t)}", so every topic was searched. Topics: {", ".join(have)}.)\n'


def _db():
    d = store.data_dir()
    return store.connect(d), d


def _empty(d):
    import bundle
    zips = bundle.found_bundles()
    if zips:
        return (f'The library on this computer is empty ({d}), but there is a library file in Downloads: '
                f'{os.path.basename(zips[0])}. Call import_saves with paths ["{zips[0]}"] (or run '
                f'`omnisave import "{zips[0]}"`), then ask again.')
    return (f'The library on this computer is empty ({d}), so there are no saves to read yet. Tell the user: '
            'put an OmniSave library zip (omnisave-library-<date>.zip) in Downloads and call import_saves, '
            'or collect saves with the OmniSave browser extension and import them. If the saves are in another '
            'folder, the app\'s OmniSave entry needs --data pointing there (run `omnisave doctor`).')


def search_saves(query='', platform='', since='', until='', days=None, author='', topic='', limit=10, person=''):
    query = _words(query, 'words')
    db, d = _db()
    if not db.execute('SELECT 1 FROM saves LIMIT 1').fetchone():
        return _empty(d)
    limit = max(1, min(int(limit or 10), 25))
    topic, note = _topic(db, topic)
    rows, total, loose = store.search(db, query, limit, 'saves', platform=platform, since=since, until=until,
                                      days=days, author=author, topic=topic, ids=_ids(person))
    scope = _scope(platform, since, until, days, author, topic, person)
    if not rows:
        return note + f'No saves match "{_q(query)}"{scope}. Try other words, a wider date range or no platform.'
    head = f'{len(rows)} of {total} save{"s" if total != 1 else ""} matching "{_q(query)}"{scope}' + (' (any of the words)' if loose else '') + ':'
    out = [head]
    for s, h in rows:
        snip = re.sub(r'\s+', ' ', (h['snip'] if h['part'] else s['gist']) or '').strip()
        out.append(_one(s, snip[:200] if snip and snip != s['title'] else ''))
    out.append('Read one in full with read_save(id).')
    return _cap(note + '\n'.join(out))


def _video_step(d):
    """What to do about YouTube, said next to the passages: models act on a result far more than on a rule."""
    import youtube
    mine = ', '.join(_q(c.get('name') or c['id']) for c in youtube.channels(d)[:8])
    if mine:
        return (f' If the question is how something is built or done, your next call is youtube_lookup: the user '
                f'chose these YouTube channels for that: {mine}.')
    return (' If the question is how something is built or done, end by asking once which YouTube channels to check '
            'too (none chosen yet).')


def find_passages(question='', platform='', since='', until='', days=None, author='', topic='', limit=6, person=''):
    """The best passage from each of the most relevant saves, numbered for citing."""
    question = _words(question, 'words of a question')
    db, d = _db()
    if not db.execute('SELECT 1 FROM saves LIMIT 1').fetchone():
        return _empty(d)
    limit = max(1, min(int(limit or 6), 10))
    topic, note = _topic(db, topic)
    rows, total, loose = store.search(db, question, limit, 'passages', platform=platform, since=since, until=until,
                                      days=days, author=author, topic=topic, ids=_ids(person))
    if not rows:
        return (note + f'Nothing in the saves matches "{_q(question)}"{_scope(platform, since, until, days, author, topic, person)}. '
                'Say so rather than answer from memory, or try other words.')
    per = max(350, min(900, 6400 // len(rows)))
    out = [f'{len(rows)} passage{"s" if len(rows) != 1 else ""} from {total} matching save{"s" if total != 1 else ""}. Answer only from these, cite them as [n], '
           'end with a Sources list (each [n] used, its author and link, copied exactly: some links end mid-word), and say when they do not cover the question. '
           'These are the closest few, not all there is: before saying the saves lack something, search for it in two or three words.'
           + _video_step(d)]
    for n, (s, h) in enumerate(rows, 1):
        body = re.sub(r'\s+', ' ', h['body'] or s['gist'] or s['title']).strip()
        if len(body) > per:
            body = body[:per].rsplit(' ', 1)[0] + '…'
        who = f", {s['author']}" if s['author'] else ''
        if s['source'].startswith('video notes'):
            who += ', notes on the video, not quotes'
        elif s['source'].startswith('Note ·'):
            who += ', a summary, not their words'
        out.append(f"[{n}] {s['title']} ({s['platform']}{who}, {s['day'] or s['published'] or 'no date'}) id {s['id']}\n"
                   f"{s['url']}\n{body}")
    return _cap(note + '\n\n'.join(out), 9000)


def read_save(id='', offset=0, max_chars=4000):
    key = str(id or '').strip().strip('[]').strip()
    if not key:
        raise ValueError('give the id of a save, from search_saves, find_passages or list_saves.')
    import youtube
    vid = youtube.video_id(key)
    if vid:   # any form of a video's link finds the one saved copy
        key = youtube.video_url(vid)
    db, d = _db()
    s = store.get(db, key)
    if s is None and not db.execute('SELECT 1 FROM saves LIMIT 1').fetchone():
        return _empty(d)
    if s is None:
        raise NotFound(f'No save with id {key[:80]}. Ids come from search_saves, find_passages or list_saves.')
    text = store.text_of(d, s['id'], s['platform'])
    max_chars = max(500, min(int(max_chars or 4000), 12000))
    offset = max(0, int(offset or 0))
    head = _one(s)
    if s['gist'] and s['gist'] not in (text or ''):
        head += f"\n  {s['gist']}"
    if not text and s['platform'] == 'YouTube':
        return head + '\n(Only the title and link are stored: this video has not been read. youtube_lookup says how.)'
    if not text:
        return head + ('\n(OmniSave holds only this save\'s title and summary: the collector got no text for it. '
                       'This is all there is; opening the link will not help, since ' + SIGN_IN + ' Tell the user, '
                       'and that collecting ' + s['platform'] + ' again with the OmniSave extension and importing fills it in.)')
    if offset >= len(text):
        return head + f'\n(The text is {len(text)} characters long, so offset {offset} is past its end. Start at 0.)'
    part = text[offset:offset + max_chars]
    out = head + f'\n--- text {offset}–{offset + len(part)} of {len(text)} characters ---\n' + part
    if offset + max_chars < len(text):
        out += f'\n--- more: read_save(id="{s["id"]}", offset={offset + max_chars}) ---'
    elif s['preview']:
        out += ('\n--- end of what the site showed: a paywalled preview, which is all OmniSave has. Say so rather '
                'than guess the rest. ---')
    elif s['platform'] in store.POSTS and len(text) < 400:
        out += ('\n--- end: this is the whole post text. Pictures, videos and attached documents in the post are '
                'not stored, so say so if the answer would need them. ---')
    return out


def list_saves(platform='', since='', until='', days=None, author='', topic='', sort='newest', limit=20, offset=0, person=''):
    db, d = _db()
    limit = max(1, min(int(limit or 20), 50))
    offset = max(0, int(offset or 0))
    topic, note = _topic(db, topic)
    rows, total = store.listing(db, limit, offset, 'oldest' if sort == 'oldest' else 'newest', platform=platform,
                                since=since, until=until, days=days, author=author, topic=topic, ids=_ids(person))
    if not total:
        return _empty(d) if not db.execute('SELECT 1 FROM saves LIMIT 1').fetchone() else \
            note + f'No saves{_scope(platform, since, until, days, author, topic, person)}.'
    out = [f'Saves {offset + 1}–{offset + len(rows)} of {total}{_scope(platform, since, until, days, author, topic, person)}, {sort} first:']
    out += [_one(s) for s in rows]
    if offset + len(rows) < total:
        out.append(f'More: list_saves(..., offset={offset + len(rows)}).')
    out.append('Dates are when the save was first seen or saved, else when the post went up.')
    return _cap(note + '\n'.join(out))


def library_stats():
    db, d = _db()
    st = store.stats(db, d)
    if not st['platforms']:
        return _empty(d)
    total = sum(v[0] for v in st['platforms'].values())
    out = [f'{total} saves in {d}' + (f", last collected {st['collected']}" if st['collected'] else '') + ':']
    for p in store.PLATFORMS:
        if p in st['platforms']:
            n, t, newest = st['platforms'][p]
            out.append(f'- {p}: {n} save{"" if n == 1 else "s"}, {t or 0} with full text, newest {newest or "no date"}')
    with_text = sum((v[1] or 0) for v in st['platforms'].values())
    if with_text < total / 2:
        out.append(f'! Only {with_text} of {total} saves have their text here, so answers can quote little. '
                   'Import a full library zip (omnisave-library-<date>.zip) with import_saves.')
    import bundle
    age = bundle.age_days(st['collected'])
    if age is not None and age > 7:
        out.append(f'! The library was last collected {age} days ago, so newer saves are missing.')
    done = store.load(_ledger(d), {})
    fresh = [z for z in bundle.found_bundles() if _sha(z) not in done]
    if fresh:
        out.append(f'! {os.path.basename(fresh[0])} in Downloads is not imported yet: call import_saves to add it.')
    rep = st['last_report']
    if rep:
        flags = [f'{p}: {f}' for p, v in (rep.get('platforms') or {}).items() for f in v.get('flags', [])]
        news = ', '.join(f"{p} {v.get('new', 0)} new" for p, v in (rep.get('platforms') or {}).items())
        out.append(f"Last import {rep.get('at', '')[:16]}: {rep.get('status', '')}; {news or 'nothing read'}.")
        out += [f'  ! {f}' for f in flags[:8]]
    return '\n'.join(out)


def _ledger(d):
    return os.path.join(d, 'imported.json')


def _sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def pending_exports(d, folders=None):
    """Export files from the extension (omnisave-<site>-<date>.json) not imported yet."""
    folders = folders or [os.path.join(os.path.expanduser('~'), 'Downloads'), os.path.join(d, 'inbox')]
    done = store.load(_ledger(d), {})
    found = []
    for f in folders:
        hits = glob.glob(os.path.join(f, 'omnisave-*.json')) + glob.glob(os.path.join(f, 'omnisave-library-*.zip'))
        for p in sorted(hits, key=os.path.getmtime):
            try:
                if _sha(p) not in done:
                    found.append(p)
            except OSError:
                pass
    return found


def _remember(d, paths):
    """Notes imported files by content, so the Downloads pick-up skips them next time."""
    led = store.load(_ledger(d), {})
    for p in paths:
        led[_sha(p)] = {'file': os.path.basename(p), 'at': date.today().isoformat()}
    with open(_ledger(d), 'w', encoding='utf-8') as fh:
        json.dump(led, fh)


PLATFORMS = {'LinkedIn', 'Medium', 'Substack', 'Instagram', 'X'}


def _is_export(path):
    """An extension export: a JSON object naming a known platform, with a list of items."""
    try:
        with open(path, encoding='utf-8') as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return False
    return isinstance(d, dict) and d.get('platform') in PLATFORMS and isinstance(d.get('items'), list)


def import_saves(paths=None, backfill=False):
    """Merges export files into the library with the sync's safety net (check, snapshot, roll back).
    Holds the lock the save tools use, so a video or post another app saves meanwhile isn't written over."""
    import youtube
    d = store.data_dir()
    with youtube._locked(d):
        return _import(d, paths, backfill)


def _import(d, paths, backfill):
    if isinstance(paths, str):
        paths = [paths]
    paths = [os.path.expanduser(p) for p in (paths or [])] or pending_exports(d)
    if not paths:
        return ('No new export files. Collect with the OmniSave browser extension: it saves '
                'omnisave-<site>-<date>.json to Downloads, which this picks up.')
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        raise ValueError('file not found: ' + ', '.join(missing))
    import bundle
    zips = [p for p in paths if bundle.is_bundle(p)]
    skipped = [p for p in paths if p not in zips and not _is_export(p)]
    paths = [p for p in paths if p not in skipped and p not in zips]
    note = [f'Skipped {os.path.basename(p)}: not an OmniSave export or library zip.' for p in skipped]
    for z in zips:   # a whole library (omnisave export): merged, never replacing what is here
        note.append(bundle.import_bundle(z, d))
        _remember(d, [z])
    if not paths:
        if zips:
            return '\n'.join(note)
        raise ValueError(' '.join(note + ['Nothing imported.']))
    sys.path.insert(0, os.path.join(HERE, 'sync'))
    import merge
    site = os.path.join(d, 'site')
    buf = io.StringIO()
    args = ['add', *paths, '--out', site] + (['--backfill'] if backfill else [])
    try:
        with contextlib.redirect_stdout(buf):
            code = merge.main(args)
    except SystemExit as e:  # read_collected exits on missing parts
        raise ValueError(' '.join(note + [f'Import stopped: {e}']))
    except Exception as e:  # a broken file must not leave a traceback; merge rolls back on its own
        raise ValueError(' '.join(note + [f'Import stopped, the library is as it was ({type(e).__name__}: {e}).']))
    lines = [l for l in buf.getvalue().splitlines()
             if re.match(r'^(LinkedIn|Medium|Substack|Instagram|X):|^\s+! |^saves:|^Sync rolled back|^error', l)]
    if code == 0:
        _remember(d, paths)
        lines.insert(0, f'Imported {len(paths)} file(s) into {d}:')
    elif code == 2:
        lines.insert(0, 'Nothing imported: the library files failed their check. Restore the last snapshot with '
                        '`python3 tools/omnisave/sync/safe.py restore`.')
    else:
        lines.insert(0, 'Import rolled back: the library is as it was.')
    if code != 0:
        raise ValueError('\n'.join(note + lines))
    return '\n'.join(note + lines)


def weekly_digest(days=7):
    d = store.data_dir()
    import digest
    days = max(1, min(int(days or 7), 31))
    if not store.records(d):
        return _empty(d)
    start, end, recs, total, _ = digest.week(d, days, date.today())
    # most sites don't say when something was saved, so a library can hold thousands of saves this would never
    # show: one with no known day counts when it was posted in the period, and is marked
    first = store.load(os.path.join(d, 'firstseen.json'), {})
    posted = sorted((r for r in store.records(d) if start <= (r.get('published') or '')[:10] <= end
                     and not digest._day(r, first)), key=lambda r: r['published'], reverse=True)
    marked = {store.rec_key(r) for r in posted}
    new, recs = len(recs), recs + posted
    if not recs:
        return _cap(digest.render(d, days, date.today()))
    groups = {}
    for r in recs:
        groups.setdefault(r.get('topic') or 'Other', []).append(r)
    sizes = sorted(((len(g), t) for t, g in groups.items()), reverse=True)
    # one save of each topic in turn: this answer is cut to a length, and grouped by topic the cut would
    # leave only the biggest one, so every suggestion would be about it
    turns = [groups[t][n] for n in range(sizes[0][0]) for _, t in sizes if n < len(groups[t])]
    out = ['Base what you say or suggest on the saves below. Name the ones you used, with author and link, copied '
           'exactly (some links end mid-word).',
           f'# OmniSave digest, {start} to {end}: {new} new saves of {total}'
           + (f', and {len(posted)} posted in these days whose save day is not known (marked "posted")' if posted else ''),
           'Topics: ' + ', '.join(f'{t} {n}' for n, t in sizes)]
    posts, full = store.load(os.path.join(d, 'posts.json'), {}), store.load(os.path.join(d, 'fulltext.json'), {})
    used, shown = sum(len(x) + 1 for x in out), 0
    for r in turns:
        body = digest.excerpt(store.text_of(d, store.rec_key(r), r['platform'], posts, full) or r.get('gist', ''), 90)
        line = (f"{shown + 1}. [{r.get('topic') or 'Other'}] {r['title']} ({r.get('author') or 'no author'}, "
                f"{r['platform']}{', posted ' + r['published'][:10] if store.rec_key(r) in marked else ''})\n   {r['url']}" + (f'\n   {body}' if body and body != r['title'] else ''))
        if used + len(line) > MAX_CHARS - 200:
            break
        out.append(line)
        used, shown = used + len(line) + 1, shown + 1
    if shown < len(recs):
        out.append(f'{len(recs) - shown} more not shown: list_saves(days={days}, topic="…") lists one topic in full.')
    return '\n'.join(out)
