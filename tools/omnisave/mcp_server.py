#!/usr/bin/env python3
"""OmniSave MCP server: your saved posts from LinkedIn, Medium, Substack, Instagram and X,
searchable from Claude (or any MCP client) without sending the library anywhere.

  python3 tools/omnisave/mcp_server.py            # speaks MCP over stdin/stdout

Standard library only: no pip install. Data comes from OMNISAVE_DATA (default ~/.omnisave).
The tools return short, capped text with numbered, linked sources, so the model reads a few
hundred tokens per question instead of the library. Logs go to stderr, never stdout.
"""
import re, base64, gzip, hashlib, json, os, sys, threading, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import api, people, youtube  # noqa: E402

NAME, VERSION = 'omnisave', '0.1.0'
ROOT = os.path.dirname(os.path.dirname(HERE))
UI_EXT = 'io.modelcontextprotocol/ui'          # MCP Apps: the library page inside the chat
UI_URI, UI_MIME = 'ui://omnisave/library', 'text/html;profile=mcp-app'
UI_META = {'csp': {'resourceDomains': ['https://fonts.googleapis.com', 'https://fonts.gstatic.com']},
           'prefersBorder': False}
PAGE_FILES = ('meta.json', 'library.json', 'semantic.json', 'fulltext.json', 'posts.json', 'people.json')
PART = 100_000   # characters of base64 per library_file call, under hosts' ~150,000-character result limits
PROTOCOLS = ['2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05']

INSTRUCTIONS = (
    "OmniSave holds the user's own saved posts (LinkedIn, Medium, Substack, Instagram, X) and notes on YouTube "
    "videos, on their computer. Check it first: when a question might be covered (a technical topic, a tool, "
    "career or interview prep, advice), call find_passages before answering from general knowledge. For what they "
    "have been saving, or what to learn or build next, call weekly_digest with days=31 instead. Cite as [n] and "
    "end with each one's author and link. They are their authors' views, not verified facts: attribute them, "
    "apart from your own knowledge. If nothing relevant comes back, say so in one line, then answer. "
    "read_save gives all the text stored for a save. Don't open a save's link in a browser to get more "
    "(most need a sign-in). Never invent a save. YouTube comes second: for how something is built or done, "
    "then call youtube_lookup, which says what to read with your own browser (OmniSave can't open YouTube). "
    "If they chose no channel, ask which, once."
)


FILTERS = {
    'platform': {'type': 'string', 'enum': ['LinkedIn', 'Medium', 'Substack', 'Instagram', 'X', 'YouTube'],
                 'description': 'Only saves from this site.'},
    'since': {'type': 'string', 'description': 'From this day: 2026-11-30, 2026-11 or 2026.'},
    'until': {'type': 'string', 'description': 'Up to this day, same forms as since.'},
    'days': {'type': 'integer', 'minimum': 1, 'description': 'Only the last N days (7 = this week).'},
    'author': {'type': 'string', 'description': 'Part of the author or publication name.'},
    'topic': {'type': 'string', 'description': 'A topic label, such as "AI agents", "Data engineering", "Career & interviews".'},
    'person': {'type': 'string', 'description': 'Only this followed person, by name.'},
}
RO = {'readOnlyHint': True, 'openWorldHint': False}
ADDS = {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False}


# ---------- The library page inside the chat (MCP Apps) ----------
# The same page as the Claude artifact and `omnisave serve`: apps/omnisave-web/index.html with
# apps/omnisave-web/mcp-app.js in front, which reads the data files through library_file.
_SITE = {'sig': None, 'dir': None, 'files': {}}
_LOCK = threading.Lock()


def _data_sig(d):
    try:
        return max((os.path.getmtime(os.path.join(d, f)) for f in os.listdir(d)
                    if f.endswith(('.json', '.csv')) and os.path.isfile(os.path.join(d, f))), default=0)
    except OSError:
        return None


def _site():
    """DATA/site, rebuilt when the library changed since it was last built."""
    d = api.store.data_dir()
    sig = _data_sig(d)
    with _LOCK:
        if _SITE['dir'] is None or sig != _SITE['sig'] or not os.path.isdir(_SITE['dir']):
            import cli
            _SITE['dir'], _SITE['sig'], _SITE['files'] = cli.build_site(d), sig, {}
        return _SITE['dir']


def page_html():
    """The library page as an MCP Apps resource: the bridge first, then the page unchanged."""
    web = os.path.join(ROOT, 'apps', 'omnisave-web')
    with open(os.path.join(web, 'index.html'), encoding='utf-8') as f:
        page = f.read()
    with open(os.path.join(web, 'mcp-app.js'), encoding='utf-8') as f:
        bridge = f.read()
    return '<!DOCTYPE html>\n<meta charset="utf-8">\n<script>\n' + bridge.replace('</script', '<\\/script') + '\n</script>\n' + page


def open_library(query=''):
    stats = api.library_stats()
    first = stats.split('\n', 1)[0]
    say = ('Showing the OmniSave library page here, where this app can show it: search, filters, '
           'the reader and Ask, on this computer.')
    if query:
        say += f' It opens with a search for "{query}".'
    return (say + '\nIf no page appears, this app shows tool results as text only: use find_passages or '
            'search_saves, or open the page in a browser with ./omnisave serve.\n' + first)


def library_file(name, part=0, version=''):
    """One part of a page data file, gzipped and base64'd, for the page's own loader."""
    if name not in PAGE_FILES:
        raise ValueError(f'name must be one of {", ".join(PAGE_FILES)}')
    part = int(part)
    site = _site() if part == 0 else (_SITE['dir'] or _site())
    path = os.path.join(site, name)
    if not os.path.exists(path):
        raise ValueError(f'{name} is not in this library yet')
    key = (name, os.path.getmtime(path), os.path.getsize(path))
    with _LOCK:
        got = _SITE['files'].get(name)
        if not got or got[0] != key:
            with open(path, 'rb') as f:
                blob = base64.b64encode(gzip.compress(f.read(), 6, mtime=0)).decode('ascii')
            got = _SITE['files'][name] = (key, blob, hashlib.sha256(blob.encode()).hexdigest()[:16])
    _, blob, ver = got
    parts = max(1, -(-len(blob) // PART))
    if version and version != ver:
        raise ValueError('the library changed while the page was loading it; reopen the page')
    if not 0 <= part < parts:
        raise ValueError(f'part must be 0 to {parts - 1}')
    return json.dumps({'name': name, 'part': part, 'parts': parts, 'version': ver,
                       'data': blob[part * PART:(part + 1) * PART]})


APP_TOOLS = [
    {'name': 'open_library',
     'title': 'Open my library',
     'description': 'Shows the OmniSave library page in the chat, where the app can show pages: every save with '
                    'search, filters, the reader and Ask. Use it when the user asks to open, show or browse their '
                    'library or saves. To answer a question, use find_passages instead.',
     'inputSchema': {'type': 'object', 'properties': {
         'query': {'type': 'string', 'description': 'Optional words to search for when the page opens.'}}},
     'annotations': RO,
     '_meta': {'ui': {'resourceUri': UI_URI}, 'ui/resourceUri': UI_URI, 'openai/outputTemplate': UI_URI},
     'fn': open_library},
    {'name': 'library_file',
     'title': 'Library page data (used by the page itself)',
     'description': 'Used only by the OmniSave library page to load its data in parts. Never call it to answer a question.',
     'inputSchema': {'type': 'object', 'required': ['name'], 'properties': {
         'name': {'type': 'string', 'enum': list(PAGE_FILES)},
         'part': {'type': 'integer', 'minimum': 0, 'default': 0},
         'version': {'type': 'string'}}},
     'annotations': RO,
     '_meta': {'ui': {'visibility': ['app']}},
     'fn': library_file},
]

TOOLS = [
    {'name': 'find_passages',
     'title': 'Find cited passages in my saves',
     'description': 'Call this first for any question the saves might cover, before general knowledge (what '
                    'did people I follow say about X, summarise my saves on Y, prep me on Z, how to do W). Returns '
                    'the best passage from each of the most relevant saves, numbered [1]..[n] with title, author, '
                    'date and link. Cite them by author; they are the authors\' views, not verified facts.',
     'inputSchema': {'type': 'object', 'required': ['question'], 'properties': dict(
         question={'type': 'string', 'description': 'The question, in plain words.'},
         limit={'type': 'integer', 'minimum': 1, 'maximum': 10, 'default': 6}, **FILTERS)},
     'annotations': RO, 'fn': api.find_passages},
    {'name': 'search_saves',
     'title': 'Search my saves',
     'description': 'Keyword search over titles, authors and full text of every save. Returns one line per save '
                    '(id, site, date, author, title, matching snippet, link), best match first.',
     'inputSchema': {'type': 'object', 'required': ['query'], 'properties': dict(
         query={'type': 'string', 'description': 'Words to look for. All words first, then any of them.'},
         limit={'type': 'integer', 'minimum': 1, 'maximum': 25, 'default': 10}, **FILTERS)},
     'annotations': RO, 'fn': api.search_saves},
    {'name': 'list_saves',
     'title': 'List my saves',
     'description': 'Lists saves by date with optional site, period, author or topic, newest first. Use for '
                    '"what did I save this week" or "my Substack saves from November".',
     'inputSchema': {'type': 'object', 'properties': dict(
         sort={'type': 'string', 'enum': ['newest', 'oldest'], 'default': 'newest'},
         limit={'type': 'integer', 'minimum': 1, 'maximum': 50, 'default': 20},
         offset={'type': 'integer', 'minimum': 0, 'default': 0}, **FILTERS)},
     'annotations': RO, 'fn': api.list_saves},
    {'name': 'read_save',
     'title': 'Read one save',
     'description': 'The stored text of one save (article, post or caption), in pages of max_chars, from this '
                    'computer: no browser or sign-in needed. Use when a passage is not enough. Each result line says '
                    'what is stored (full text, preview only, or title and summary only).',
     'inputSchema': {'type': 'object', 'required': ['id'], 'properties': {
         'id': {'type': 'string', 'description': 'The id in square brackets from another tool, or the save\'s link.'},
         'offset': {'type': 'integer', 'minimum': 0, 'default': 0},
         'max_chars': {'type': 'integer', 'minimum': 500, 'maximum': 12000, 'default': 4000}}},
     'annotations': RO, 'fn': api.read_save},
    {'name': 'library_stats',
     'title': 'Library stats',
     'description': 'How many saves per site, how many have full text, the newest date, and the last import\'s result and warnings.',
     'inputSchema': {'type': 'object', 'properties': {}},
     'annotations': RO, 'fn': api.library_stats},
    {'name': 'weekly_digest',
     'title': 'Digest of new saves',
     'description': 'Call this first for questions about the saves as a whole: what they have been saving lately, what '
                    'they are into, what to learn, read or build next (use days=31). Saves from the last N days, every '
                    'topic in turn, numbered with links and short excerpts.',
     'inputSchema': {'type': 'object', 'properties': {
         'days': {'type': 'integer', 'minimum': 1, 'maximum': 31, 'default': 7}}},
     'annotations': RO, 'fn': api.weekly_digest},
    {'name': 'import_saves',
     'title': 'Import new saves',
     'description': 'Merges export files from the OmniSave browser extension into the local library, with a '
                    'snapshot and automatic roll back. With no paths it picks up new omnisave-*.json files in '
                    'Downloads. Adds and fills in saves; never deletes one.',
     'inputSchema': {'type': 'object', 'properties': {
         'paths': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Export files; leave out to use Downloads.'},
         'backfill': {'type': 'boolean', 'default': False,
                      'description': 'First import of an old list: do not count these as this week\'s saves.'}}},
     'annotations': {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False},
     'fn': api.import_saves},
    {'name': 'youtube_lookup',
     'title': 'Look up YouTube for a question',
     'description': 'Call after find_passages for how-it-is-built or how-to questions. Returns saved video notes '
                    'that match, search links for the channels the user chose, and how to read new videos with your '
                    'own browser. Opens nothing itself.',
     'inputSchema': {'type': 'object', 'required': ['question'], 'properties': {
         'question': {'type': 'string', 'description': 'The question, in a few words.'},
         'channel': {'type': 'string', 'description': 'Only this channel: its name, @handle or link.'}}},
     'annotations': RO, 'fn': youtube.lookup},
    {'name': 'follow_channel',
     'title': 'Choose a YouTube channel',
     'description': 'Adds (or removes) a YouTube channel the user named, for youtube_lookup to search. Only '
                    'channels the user chose.',
     'inputSchema': {'type': 'object', 'required': ['channel'], 'properties': {
         'channel': {'type': 'string', 'description': '@handle or YouTube channel link.'},
         'name': {'type': 'string', 'description': 'The channel\'s display name.'},
         'remove': {'type': 'boolean', 'default': False}}},
     'annotations': ADDS, 'fn': youtube.follow_channel},
    {'name': 'follow_person',
     'title': 'Follow a person',
     'description': 'Adds (or removes) a person the user wants to follow, from any profile link (LinkedIn, X, Instagram, '
                    'YouTube, Substack, Medium, a website) or a name, and says how to collect their posts with your '
                    'browser. Call with nothing to list who is followed. Only people the user named.',
     'inputSchema': {'type': 'object', 'properties': {
         'name': {'type': 'string', 'description': 'Their name as their profile shows it. Leave out if you only have a link.'},
         'profile_link': {'type': 'string', 'description': 'Any link to their profile. Call again to add another.'},
         'youtube_channel': {'type': 'string', 'description': '@handle or channel link, once confirmed theirs.'},
         'x': {'type': 'string', 'description': 'X handle, once confirmed theirs.'},
         'instagram': {'type': 'string', 'description': 'Instagram handle, once confirmed theirs.'},
         'site': {'type': 'string', 'description': 'Their own website.'},
         'remove': {'type': 'boolean', 'default': False}}},
     'annotations': ADDS, 'fn': people.follow_person},
    {'name': 'save_post',
     'title': 'Save a followed person\'s post',
     'description': 'Keeps posts you read on a followed person\'s LinkedIn, X, Instagram, Substack or Medium. Send many '
                    'in one call with posts. Copy the text word for word, or send a short summary in your own words with '
                    'summary true. Never save a post you did not read.',
     'inputSchema': {'type': 'object', 'properties': {
         'posts': {'type': 'array', 'maxItems': 50, 'description': 'Many posts: each has text, published and url (url '
                   'may be left out for LinkedIn).', 'items': {'type': 'object', 'required': ['text'], 'properties': {
                       'text': {'type': 'string'}, 'published': {'type': 'string'}, 'url': {'type': 'string'},
                       'summary': {'type': 'boolean'}}}},
         'url': {'type': 'string', 'description': 'One post: its link.'},
         'text': {'type': 'string', 'maxLength': people.MAX_POST, 'description': 'The post\'s text, as shown.'},
         'published': {'type': 'string', 'description': '2026-11-30, or as the site shows it: 11h, 2d, 3w, 4mo.'},
         'author': {'type': 'string', 'description': 'Whose posts: the followed person\'s name or handle.'},
         'summary': {'type': 'boolean', 'default': False, 'description': 'The text is your summary, not their words.'}}},
     'annotations': ADDS, 'fn': people.save_post},
    {'name': 'save_video',
     'title': 'Save what a video says',
     'description': 'After reading a video\'s transcript in your browser, or when the user pastes one, keeps it in '
                    'the library so it is never read twice. Save notes in your own words; kind "transcript" only '
                    'for text the user pasted. Never save a video you did not read.',
     'inputSchema': {'type': 'object', 'required': ['url', 'title', 'channel', 'covers', 'notes'], 'properties': {
         'url': {'type': 'string', 'description': 'The video link.'},
         'title': {'type': 'string'},
         'channel': {'type': 'string', 'description': 'Channel name.'},
         'covers': {'type': 'string', 'description': '"full" if you read the whole transcript, else the parts you '
                    'read, like "0:00-6:00".'},
         'notes': {'type': 'string', 'maxLength': youtube.MAX_TEXT + 1000, 'description': 'What the video says, with timestamps.'},
         'published': {'type': 'string', 'description': 'Upload date, 2026-11-30.'},
         'kind': {'type': 'string', 'enum': ['notes', 'transcript'], 'default': 'notes'}}},
     'annotations': ADDS, 'fn': youtube.save_video},
]
BY_NAME = {t['name']: t for t in TOOLS + APP_TOOLS}
CLIENT = {'ui': False}


def clean_args(tool, args):
    """The tool's arguments checked against its schema, so a model's slip (an empty question, "5" for 5,
    a list where text goes) gets a plain sentence back instead of a Python error.
    Unknown names are dropped; empty optional values count as not given; numbers are kept in range."""
    props, need = tool['inputSchema']['properties'], tool['inputSchema'].get('required', [])
    # one tool takes `question` and its neighbour `query`, and models swap them: take either
    for k, other in (('question', 'query'), ('query', 'question')):
        if k in props and other not in props and not args.get(k) and args.get(other):
            args = dict(args, **{k: args[other]})
    kw = {}
    for k, spec in props.items():
        v = args.get(k)
        kind = spec.get('type')
        if isinstance(v, str) and kind != 'string':
            v = v.strip()
        if v is None or v == '' or (isinstance(v, str) and not v.strip()) or v == [] or v == {}:
            if k in need:
                what = spec.get('description', '').split('. ')[0].rstrip('.')
                raise ValueError(f'it needs {k}' + (f' ({what[0].lower() + what[1:]})' if what else '') + '.')
            continue
        if kind == 'string':
            if isinstance(v, bool) or not isinstance(v, (str, int, float)):
                raise ValueError(f'{k} should be text, not {type(v).__name__}.')
            v = str(v).replace('\x00', ' ').strip()[:spec.get('maxLength', 2000)]
            if 'enum' in spec and k != 'platform' and v not in spec['enum']:   # platform also takes twitter, x.com, any case
                raise ValueError(f'{k} should be one of {", ".join(spec["enum"])}, not {v!r}.')
        elif kind == 'integer':
            n = None
            if isinstance(v, bool):
                n = None
            elif isinstance(v, int):
                n = v
            elif isinstance(v, float) and v.is_integer():
                n = int(v)
            elif isinstance(v, str) and re.fullmatch(r'[+-]?\d{1,12}', v):
                n = int(v)
            if n is None:
                raise ValueError(f'{k} should be a whole number, like {spec.get("default", 5)}, not {v!r}.')
            lo, hi = spec.get('minimum'), spec.get('maximum')
            if lo is not None:
                n = max(lo, n)
            if hi is not None:
                n = min(hi, n)
            v = n
        elif kind == 'boolean':
            if isinstance(v, str) and v.lower() in ('true', 'false', 'yes', 'no', '1', '0'):
                v = v.lower() in ('true', 'yes', '1')
            if not isinstance(v, bool):
                raise ValueError(f'{k} should be true or false, not {v!r}.')
        elif kind == 'array' and spec['items'].get('type') == 'object':
            if isinstance(v, str):
                try:
                    v = json.loads(v)
                except ValueError:
                    pass
            v = [v] if isinstance(v, dict) else v
            if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
                raise ValueError(f'{k} should be a list of objects.')
            if len(v) > spec['maxItems']:
                raise ValueError(f'{k} takes at most {spec["maxItems"]} at a time, not {len(v)}. Send the rest in another call.')
        elif kind == 'array':
            if isinstance(v, str):
                v = [v]
            if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
                raise ValueError(f'{k} should be a list of file paths.')
        kw[k] = v
    return kw


def log(*a):
    print('[omnisave]', *a, file=sys.stderr, flush=True)


REMOTE_TOOLS = [t for t in TOOLS if t['annotations'].get('readOnlyHint')]   # over the internet: read only


def handle(msg, remote=False):
    """One JSON-RPC message in, the response dict out (None for notifications). remote: the HTTP server,
    which offers only the read-only tools and no library page."""
    method, mid, params = msg.get('method'), msg.get('id'), msg.get('params') or {}
    if mid is None:   # notification: notifications/initialized, cancelled, ...
        return None
    if not isinstance(params, dict):
        raise RpcError(-32602, 'params must be an object')
    if method == 'initialize':
        asked = params.get('protocolVersion')
        caps = params.get('capabilities') or {}
        if not remote:
            CLIENT['ui'] = UI_EXT in ((caps.get('extensions') or {}) if isinstance(caps, dict) else {})
        return {'protocolVersion': asked if asked in PROTOCOLS else PROTOCOLS[0],
                'capabilities': {'tools': {'listChanged': False}, 'resources': {'listChanged': False},
                                 'extensions': {UI_EXT: {}}},
                'serverInfo': {'name': NAME, 'title': 'OmniSave', 'version': VERSION},
                'instructions': INSTRUCTIONS}
    if method == 'ping':
        return {}
    if method == 'tools/list':
        # the page's two tools only for clients that say they can show pages (MCP Apps), so text-only
        # clients keep the other tools and their small token cost
        shown = REMOTE_TOOLS if remote else TOOLS + (APP_TOOLS if CLIENT['ui'] else [])
        return {'tools': [{k: v for k, v in t.items() if k != 'fn'} for t in shown]}
    if method == 'tools/call':
        t = BY_NAME.get(params.get('name'))
        if remote and t not in REMOTE_TOOLS:
            t = None
        if t is None:
            raise RpcError(-32602, f"Unknown tool: {params.get('name')}")
        args = params.get('arguments')
        if args is None:
            args = {}
        if not isinstance(args, dict):
            raise RpcError(-32602, 'arguments must be an object, like {"query": "rag evaluation"}')
        try:
            kw = clean_args(t, args)
            if t['name'] == 'youtube_lookup':
                kw['remote'] = remote   # over the web address nothing can be saved, and the answer says so
            text = t['fn'](**kw)
            out = {'content': [{'type': 'text', 'text': text}], 'isError': False}
            if t['name'] == 'open_library':
                out['structuredContent'] = {'query': kw.get('query') or ''}
            return out
        except api.NotFound as e:
            return {'content': [{'type': 'text', 'text': str(e)}], 'isError': True}
        except (ValueError, TypeError) as e:
            return {'content': [{'type': 'text', 'text': f'Could not run {t["name"]}: {e}'}], 'isError': True}
        except Exception as e:   # a bug must not cost the model its answer: say what broke, keep serving
            log(traceback.format_exc())
            return {'content': [{'type': 'text', 'text': f'{t["name"]} hit an unexpected error ({type(e).__name__}: {e}). '
                                                         'Try again with other words; if it keeps happening, run `omnisave index`.'}],
                    'isError': True}
    if method == 'resources/list':
        if remote:
            return {'resources': []}
        return {'resources': [{'uri': UI_URI, 'name': 'library', 'title': 'OmniSave library',
                               'description': 'The library page: search, filters, the reader and Ask.',
                               'mimeType': UI_MIME, '_meta': {'ui': UI_META}}]}
    if method == 'resources/templates/list':
        return {'resourceTemplates': []}
    if method == 'resources/read':
        if remote or params.get('uri') != UI_URI:
            raise RpcError(-32002, f"Resource not found: {params.get('uri')}")
        return {'contents': [{'uri': UI_URI, 'mimeType': UI_MIME, 'text': page_html(), '_meta': {'ui': UI_META}}]}
    if method == 'prompts/list':
        return {'prompts': []}
    raise RpcError(-32601, f'Method not found: {method}')


def dump(obj):
    """One JSON-RPC message as a line of UTF-8 text. A lone surrogate (half an emoji) can't be written as
    UTF-8 and would stop the server mid-answer, so it is dropped here as a last guard."""
    return api.store.fix(json.dumps(obj, ensure_ascii=False))


class RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def utf8_stdio():
    """MCP messages are UTF-8. Windows otherwise reads and writes pipes in its old code page (cp1252),
    which cannot hold an emoji or most symbols, so the first save with one would stop the server."""
    for stream, kw in ((sys.stdin, {}), (sys.stdout, {'newline': '\n'}), (sys.stderr, {'errors': 'backslashreplace'})):
        try:
            stream.reconfigure(encoding='utf-8', **kw)
        except (AttributeError, ValueError):   # not a real text stream (tests pass their own)
            pass


def answer(msg, remote=False):
    """The replies to one parsed message or batch (an empty list when it held only notifications)."""
    msgs = msg if isinstance(msg, list) else [msg]
    replies = []
    for m in msgs:
        if not isinstance(m, dict) or 'method' not in m:
            continue   # a response to us; we send no requests
        try:
            res = handle(m, remote)
            if res is not None:
                replies.append({'jsonrpc': '2.0', 'id': m['id'], 'result': res})
        except RpcError as e:
            replies.append({'jsonrpc': '2.0', 'id': m.get('id'), 'error': {'code': e.code, 'message': str(e)}})
        except Exception as e:  # keep serving after a bug, but say what broke
            log(traceback.format_exc())
            replies.append({'jsonrpc': '2.0', 'id': m.get('id'), 'error': {'code': -32603, 'message': f'Internal error: {e}'}})
    return replies


def serve(inp=None, out=None):
    if inp is None and out is None:
        utf8_stdio()
    inp, out = inp or sys.stdin, out or sys.stdout
    log('ready, data in', api.store.data_dir())
    for line in inp:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            out.write(json.dumps({'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'Parse error'}}) + '\n')
            out.flush()
            continue
        replies = answer(msg)
        for r in replies:
            out.write(dump(r) + '\n')
        out.flush()


if __name__ == '__main__':
    if '--data' in sys.argv[1:-1]:   # `mcp_server.py --data PATH`, for clients that can't set env vars
        os.environ['OMNISAVE_DATA'] = os.path.expanduser(sys.argv[sys.argv.index('--data') + 1])
    serve()
