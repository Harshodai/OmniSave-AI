#!/usr/bin/env python3
"""OmniSave MCP server: your saved posts from LinkedIn, Medium, Substack, Instagram and X,
searchable from Claude (or any MCP client) without sending the library anywhere.

  python3 tools/omnisave/mcp_server.py            # speaks MCP over stdin/stdout

Standard library only: no pip install. Data comes from OMNISAVE_DATA (default ~/.omnisave).
The tools return short, capped text with numbered, linked sources, so the model reads a few
hundred tokens per question instead of the library. Logs go to stderr, never stdout.
"""
import json, os, sys, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import api  # noqa: E402

NAME, VERSION = 'omnisave', '0.1.0'
PROTOCOLS = ['2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05']

INSTRUCTIONS = (
    "OmniSave holds the user's own saved posts and articles from LinkedIn, Medium, Substack, Instagram and X, "
    "on their computer. To answer a question from their saves, call find_passages and answer only from the "
    "numbered passages, citing them as [n] with their links. To find or list saves, use search_saves or "
    "list_saves; open one with read_save only when the passage is not enough. Each save has a short id. "
    "Dates mean when it was saved or first seen, else when it went up. Never invent a save."
)

FILTERS = {
    'platform': {'type': 'string', 'enum': ['LinkedIn', 'Medium', 'Substack', 'Instagram', 'X'],
                 'description': 'Only saves from this site.'},
    'since': {'type': 'string', 'description': 'From this day: 2026-11-30, 2026-11 or 2026.'},
    'until': {'type': 'string', 'description': 'Up to this day, same forms as since.'},
    'days': {'type': 'integer', 'minimum': 1, 'description': 'Only the last N days (7 = this week).'},
    'author': {'type': 'string', 'description': 'Part of the author or publication name.'},
    'topic': {'type': 'string', 'description': 'A topic label, such as "AI agents", "Data engineering", "Career & interviews".'},
}
RO = {'readOnlyHint': True, 'openWorldHint': False}

TOOLS = [
    {'name': 'find_passages',
     'title': 'Find cited passages in my saves',
     'description': 'Use this to answer a question from the saves (what did people I follow say about X, '
                    'summarise my saves on Y, prep me on Z). Returns the best passage from each of the most '
                    'relevant saves, numbered [1]..[n] with title, author, date and link. Answer only from them.',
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
     'description': 'The stored text of one save (article, post or caption), in pages of max_chars. '
                    'Use only when a passage is not enough.',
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
     'description': 'Every save from the last N days grouped by topic, numbered with links and short excerpts, '
                    'ready to summarise.',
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
]
BY_NAME = {t['name']: t for t in TOOLS}


def log(*a):
    print('[omnisave]', *a, file=sys.stderr, flush=True)


def handle(msg):
    """One JSON-RPC message in, the response dict out (None for notifications)."""
    method, mid, params = msg.get('method'), msg.get('id'), msg.get('params') or {}
    if mid is None:   # notification: notifications/initialized, cancelled, ...
        return None
    if method == 'initialize':
        asked = params.get('protocolVersion')
        return {'protocolVersion': asked if asked in PROTOCOLS else PROTOCOLS[0],
                'capabilities': {'tools': {'listChanged': False}},
                'serverInfo': {'name': NAME, 'title': 'OmniSave', 'version': VERSION},
                'instructions': INSTRUCTIONS}
    if method == 'ping':
        return {}
    if method == 'tools/list':
        return {'tools': [{k: v for k, v in t.items() if k != 'fn'} for t in TOOLS]}
    if method == 'tools/call':
        t = BY_NAME.get(params.get('name'))
        if t is None:
            raise RpcError(-32602, f"Unknown tool: {params.get('name')}")
        args = params.get('arguments') or {}
        allowed = set(t['inputSchema']['properties'])
        try:
            text = t['fn'](**{k: v for k, v in args.items() if k in allowed and v not in (None, '')})
            return {'content': [{'type': 'text', 'text': text}], 'isError': False}
        except (ValueError, TypeError) as e:
            return {'content': [{'type': 'text', 'text': f'Could not run {t["name"]}: {e}'}], 'isError': True}
    if method in ('resources/list', 'prompts/list'):
        return {method.split('/')[0]: []}
    raise RpcError(-32601, f'Method not found: {method}')


class RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def serve(inp=sys.stdin, out=sys.stdout):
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
        msgs = msg if isinstance(msg, list) else [msg]
        replies = []
        for m in msgs:
            if not isinstance(m, dict) or 'method' not in m:
                continue   # a response to us; we send no requests
            try:
                res = handle(m)
                if res is not None:
                    replies.append({'jsonrpc': '2.0', 'id': m['id'], 'result': res})
            except RpcError as e:
                replies.append({'jsonrpc': '2.0', 'id': m.get('id'), 'error': {'code': e.code, 'message': str(e)}})
            except Exception as e:  # keep serving after a bug, but say what broke
                log(traceback.format_exc())
                replies.append({'jsonrpc': '2.0', 'id': m.get('id'), 'error': {'code': -32603, 'message': f'Internal error: {e}'}})
        for r in replies:
            out.write(json.dumps(r, ensure_ascii=False) + '\n')
        out.flush()


if __name__ == '__main__':
    if '--data' in sys.argv[1:-1]:   # `mcp_server.py --data PATH`, for clients that can't set env vars
        os.environ['OMNISAVE_DATA'] = os.path.expanduser(sys.argv[sys.argv.index('--data') + 1])
    serve()
