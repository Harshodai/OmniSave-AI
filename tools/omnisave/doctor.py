"""omnisave doctor: why an app can't read your saves, in plain lines, with the fix for each.

It checks this computer's library (is it there, does it hold post text, is it current), reads a save
back through the same code the MCP server uses, then starts OmniSave exactly the way each connected app's
config says (its Python, its script, its --data folder) and asks it for a save, as the app would.
It changes nothing.
"""
import json, os, platform, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import api, bundle, setup_clients, store  # noqa: E402

OK, BAD, WARN = 'ok  ', 'FIX ', 'note'
# GUI apps on a Mac start servers with a short PATH, not the one a terminal has
APP_PATH = '/usr/bin:/bin:/usr/sbin:/sbin'


def app_entries(home=None):
    """{app label: (command, args)} for every app config that has an omnisave entry."""
    home = home or os.path.expanduser('~')
    found = {}
    for app in ('claude-desktop', 'cursor', 'windsurf', 'gemini', 'antigravity'):
        paths = [setup_clients.config_path(app, home)]
        if app == 'antigravity':
            paths.append(setup_clients.legacy_antigravity_config(home))
        for p in paths:
            e = (_json(p).get('mcpServers') or {}).get(setup_clients.NAME) if p else None
            if isinstance(e, dict) and e.get('command'):
                found[f'{setup_clients.LABEL[app]} ({p})'] = (e['command'], [str(a) for a in e.get('args') or []])
    # Claude Code keeps user-scope servers in ~/.claude.json
    e = (_json(os.path.join(home, '.claude.json')).get('mcpServers') or {}).get(setup_clients.NAME)
    if isinstance(e, dict) and e.get('command'):
        found[f'Claude Code ({os.path.join(home, ".claude.json")})'] = (e['command'], [str(a) for a in e.get('args') or []])
    toml = setup_clients.codex_config(None if home == os.path.expanduser('~') else home)
    got = _toml_entry(toml)
    if got:
        found[f'Codex and the ChatGPT app ({toml})'] = got
    return found


def _json(path):
    try:
        with open(path, encoding='utf-8-sig') as fh:
            v = json.load(fh)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def _toml_entry(path):
    """command and args of [mcp_servers.omnisave] in Codex's config.toml (only the two lines setup writes)."""
    try:
        with open(path, encoding='utf-8-sig') as fh:
            text = fh.read()
    except OSError:
        return None
    m = re.search(r'^\s*\[\s*mcp_servers\.omnisave\s*\]\s*$(.*?)(?=^\s*\[|\Z)', text, re.M | re.S)
    if not m:
        return None
    cmd = re.search(r'^\s*command\s*=\s*(".*?")\s*$', m.group(1), re.M)
    args = re.search(r'^\s*args\s*=\s*(\[.*?\])\s*$', m.group(1), re.M | re.S)
    try:
        return json.loads(cmd.group(1)), [str(a) for a in json.loads(args.group(1))] if args else []
    except (AttributeError, ValueError):
        return None


def data_arg(args):
    if '--data' in args[:-1]:
        return os.path.abspath(os.path.expanduser(args[args.index('--data') + 1]))
    return None


def probe(command, args, timeout=45, home=None):
    """Starts the server as an app would and asks it for library_stats.
    Returns (ok, first line of what came back, or why it failed)."""
    msgs = [
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
         'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'omnisave-doctor', 'version': '1'}}},
        {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'library_stats', 'arguments': {}}},
    ]
    env = {'PATH': APP_PATH, 'HOME': home or os.path.expanduser('~')}
    if platform.system() == 'Windows':
        env = dict(os.environ)
    try:
        r = subprocess.run([command] + args, input=''.join(json.dumps(m) + '\n' for m in msgs),
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, env=env)
    except FileNotFoundError:
        return False, f'the app\'s command {command} does not exist on this computer'
    except PermissionError:
        return False, f'macOS or the file system would not let it run {command}'
    except subprocess.TimeoutExpired:
        return False, f'it did not answer within {timeout} seconds'
    replies = {}
    for line in r.stdout.splitlines():
        try:
            m = json.loads(line)
            replies[m.get('id')] = m
        except ValueError:
            return False, 'it printed something that is not MCP on its output: ' + line[:120]
    if 2 not in replies:
        err = [l for l in r.stderr.strip().splitlines() if l.strip()]
        return False, 'it stopped before answering' + (f': {err[-1][:200]}' if err else f' (exit {r.returncode})')
    stats = ((replies[2].get('result') or {}).get('content') or [{}])[0].get('text', '')
    return True, stats.split('\n', 1)[0]


def protected(path):
    """True when path is in a Mac folder that apps need permission to read (Desktop, Documents, Downloads, iCloud)."""
    if platform.system() != 'Darwin':
        return False
    home = os.path.expanduser('~')
    spots = [os.path.join(home, f) for f in ('Desktop', 'Documents', 'Downloads', 'Library/Mobile Documents')]
    return any(os.path.abspath(path).startswith(s + os.sep) for s in spots)


def run(d=None, home=None, start_apps=True):
    d = d or store.data_dir()
    lines, fixes = [], []

    def say(mark, text, fix=None):
        lines.append(f'{mark} {text}')
        if fix:
            fixes.append(fix)

    v = sys.version_info
    say(OK if v >= (3, 10) else BAD, f'Python {v[0]}.{v[1]} at {sys.executable}',
        None if v >= (3, 10) else 'Install Python 3.10 or newer (brew install python), then run setup again with it.')
    say(OK, f'OmniSave code in {os.path.dirname(os.path.dirname(HERE))}')
    if protected(HERE):
        say(WARN, 'OmniSave is inside Desktop, Documents, Downloads or iCloud, which macOS guards: an app may be '
            'stopped from starting it without asking.',
            'Move the OmniSave-AI folder to your home folder (for example ~/OmniSave-AI) and run ./omnisave setup all again.')

    # the library
    db = store.connect(d)
    total, with_text = db.execute('SELECT COUNT(*), SUM(text_len > 0) FROM saves').fetchone()
    with_text = with_text or 0
    zips = bundle.found_bundles()
    if not total:
        say(BAD, f'The library in {d} is empty, so every app gets "no saves" back.',
            f'Import your library: ./omnisave import "{zips[0]}"' if zips else
            'Put your library zip (omnisave-library-<date>.zip) in Downloads and run ./omnisave import, '
            'or collect with the browser extension and run ./omnisave import.')
    else:
        say(OK if with_text >= total / 2 else BAD, f'Library {d}: {total} saves, {with_text} with their text',
            None if with_text >= total / 2 else 'Most saves have no text here: import a full library zip with ./omnisave import FILE.zip.')
        meta = store.load(os.path.join(d, 'meta.json'), {})
        age = bundle.age_days(meta.get('collected') if isinstance(meta, dict) else '')
        if age is not None and age > 7:
            say(WARN, f'Last collected {age} days ago.', 'Import a newer library zip, or collect again with the extension.')
        done = store.load(os.path.join(d, 'imported.json'), {})
        fresh = [z for z in zips if api._sha(z) not in done]
        if fresh:
            say(WARN, f'{os.path.basename(fresh[0])} in Downloads is not imported yet.', f'./omnisave import "{fresh[0]}"')
        row = db.execute('SELECT id FROM saves WHERE text_len > 0 ORDER BY text_len DESC LIMIT 1').fetchone()
        if row:
            out = api.read_save(row['id'], max_chars=500)
            ok = '--- text 0–' in out
            say(OK if ok else BAD, 'A save\'s text reads back here' if ok else 'A save\'s text did not read back',
                None if ok else 'Run ./omnisave index to rebuild the search index, then ./omnisave doctor again.')
    db.close()

    # each connected app, started the way its config says
    entries = app_entries(home)
    if not entries:
        say(BAD, 'No app has OmniSave in its MCP settings.', 'Connect your apps: ./omnisave setup all')
    for label, (command, args) in entries.items():
        script = next((a for a in args if a.endswith('mcp_server.py')), None)
        where = data_arg(args)
        if script and not os.path.exists(script):
            say(BAD, f'{label}: points to {script}, which is gone (the folder moved?).',
                f'Run ./omnisave setup again from this folder so {label.split(" (")[0]} points here.')
            continue
        if where and os.path.abspath(where) != os.path.abspath(d):
            say(WARN, f'{label}: reads the library in {where}, not {d}.')
        if not start_apps:
            continue
        name = label.split(' (')[0]
        ok, what = probe(command, args, home=home)
        if ok and 'is empty' in what:
            say(BAD, f'{label}: starts, but reads an empty library ({where or "its default folder"}).',
                f'Point {name} at your library: ./omnisave setup again (it writes --data {d}), then restart {name}.')
        elif ok:
            say(OK, f'{label}: started it and got "{what[:120]}"')
        else:
            say(BAD, f'{label}: {what}', f'Run ./omnisave setup again, restart {name}, then ./omnisave doctor.')

    lines.append('')
    lines.append('Where OmniSave works: apps on this computer that start MCP servers (Claude Desktop, Claude Code, '
                 'Codex and the ChatGPT desktop app, Cursor, VS Code, Windsurf, Antigravity, Gemini CLI). claude.ai '
                 'in a browser, Claude in Chrome and the phone apps cannot start a program on this computer: for '
                 'those, run ./omnisave remote (see docs/MCP.md).')
    if fixes:
        lines += ['', 'To fix, in order:'] + [f'  {n}. {f}' for n, f in enumerate(dict.fromkeys(fixes), 1)]
    else:
        lines += ['', 'Everything checks out. If an app still answers without your saves, restart it and ask: '
                      '"What did I save about RAG evaluation? Cite the posts."']
    return '\n'.join(lines), not any(l.startswith(BAD) for l in lines)
