"""Connect OmniSave's MCP server to Claude, ChatGPT, Codex, Antigravity, Cursor, VS Code, Windsurf and Gemini CLI.

  omnisave setup                 show which apps were found and the one command for each
  omnisave setup APP             connect one app (claude-desktop, claude-code, cursor, windsurf, gemini,
                                 codex, vscode, chatgpt, antigravity)
  omnisave setup claude          connect Claude Code and Claude Desktop, whichever are installed
  omnisave setup all             connect every app that was found
  omnisave setup APP --print     only show what would be added; change nothing
  omnisave setup APP --no-rules  connect the server but leave the app's rules file alone

Setup also adds a short "check my saved posts first" rule where the app reads standing instructions
(Claude Code ~/.claude/CLAUDE.md, Codex and the ChatGPT desktop app ~/.codex/AGENTS.md, Antigravity and
Gemini CLI ~/.gemini/GEMINI.md), between omnisave:start/end markers so running it again replaces it rather
than adding a second copy. Apps without such a file get the text printed to paste into their settings.

ChatGPT on a personal plan reaches OmniSave through Codex, whose config file the ChatGPT desktop app shares;
a Business, Enterprise or Edu workspace can also use OpenAI's Secure MCP Tunnel (the steps are printed).

Config files are merged, never replaced: other MCP servers stay, and the old file is kept as <name>.bak.
A file that isn't plain JSON (for example one with comments) is left alone, and the entry is printed to
paste in yourself.
"""
import json, os, platform, re, shlex, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'mcp_server.py')
NAME = 'omnisave'
APPS = ['claude-desktop', 'claude-code', 'cursor', 'windsurf', 'gemini', 'codex', 'vscode', 'chatgpt',
        'antigravity']
LABEL = {'claude-desktop': 'Claude Desktop', 'claude-code': 'Claude Code', 'cursor': 'Cursor',
         'windsurf': 'Windsurf', 'gemini': 'Gemini CLI', 'codex': 'Codex (OpenAI)', 'vscode': 'VS Code',
         'chatgpt': 'ChatGPT app', 'antigravity': 'Antigravity'}
CLI = {'claude-code': 'claude', 'codex': 'codex', 'vscode': 'code'}


def python():
    return sys.executable or 'python3'


def server_args(data):
    return [SERVER, '--data', data]


def entry(data):
    return {'command': python(), 'args': server_args(data)}


def config_path(app, home=None):
    """The JSON file an app reads its MCP servers from, or None for apps set up by a command."""
    home = home or os.path.expanduser('~')
    system = platform.system()
    if app == 'claude-desktop':
        if system == 'Darwin':
            return os.path.join(home, 'Library', 'Application Support', 'Claude', 'claude_desktop_config.json')
        if system == 'Windows':
            return os.path.join(os.environ.get('APPDATA') or os.path.join(home, 'AppData', 'Roaming'),
                                'Claude', 'claude_desktop_config.json')
        return os.path.join(home, '.config', 'Claude', 'claude_desktop_config.json')
    return {'cursor': os.path.join(home, '.cursor', 'mcp.json'),
            'windsurf': os.path.join(home, '.codeium', 'windsurf', 'mcp_config.json'),
            'gemini': os.path.join(home, '.gemini', 'settings.json'),
            # Google Antigravity (app and IDE): https://antigravity.google/docs/mcp. `agy mcp` edits this file too.
            'antigravity': os.path.join(home, '.gemini', 'config', 'mcp_config.json')}.get(app)


def legacy_antigravity_config(home=None):
    """Where earlier Antigravity releases kept their MCP servers. Updated too, but only if it already exists."""
    return os.path.join(home or os.path.expanduser('~'), '.gemini', 'antigravity', 'mcp_config.json')


def antigravity_found(home=None):
    h = home or os.path.expanduser('~')
    if any(os.path.isdir(os.path.join(h, '.gemini', d)) for d in ('config', 'antigravity')):
        return True
    if home is not None:   # tests pass a fake home: don't look at this machine's apps
        return False
    return (shutil.which('agy') is not None or shutil.which('antigravity') is not None
            or (platform.system() == 'Darwin' and os.path.isdir('/Applications/Antigravity.app')))


def command(app, data):
    """The command that adds OmniSave to an app that has its own CLI, as a list of arguments."""
    py, srv = python(), server_args(data)
    if app == 'claude-code':
        return ['claude', 'mcp', 'add', NAME, '--scope', 'user', '--', py] + srv
    if app == 'codex':
        return ['codex', 'mcp', 'add', NAME, '--', py] + srv
    if app == 'vscode':
        return ['code', '--add-mcp', json.dumps({'name': NAME, 'command': py, 'args': srv})]
    return None


def codex_home(home=None):
    """Codex's home folder: CODEX_HOME when set, else ~/.codex (a test's fake home always wins)."""
    if home is None and os.environ.get('CODEX_HOME'):
        return os.environ['CODEX_HOME']
    return os.path.join(home or os.path.expanduser('~'), '.codex')


def codex_config(home=None):
    """Codex's config file, shared by the Codex CLI, the Codex IDE extension and the ChatGPT desktop app."""
    return os.path.join(codex_home(home), 'config.toml')


def found(app, home=None):
    if app == 'antigravity':
        return antigravity_found(home)
    path = config_path(app, home)
    if path:
        return os.path.isdir(os.path.dirname(path))
    if app in ('codex', 'chatgpt'):
        return shutil.which('codex') is not None or os.path.isdir(os.path.dirname(codex_config(home)))
    return shutil.which(CLI[app]) is not None


def quote(args):
    if platform.system() == 'Windows':
        return subprocess.list2cmdline(args)
    return ' '.join(shlex.quote(a) for a in args)


def merge_file(path, data, dry=False):
    """Adds or updates the omnisave entry in an app's JSON config. Returns a line saying what happened."""
    new = entry(data)
    cfg = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8-sig') as f:   # -sig: Notepad on Windows starts files with a BOM
            text = f.read()
        if text.strip():
            try:
                cfg = json.loads(text)
            except json.JSONDecodeError:
                return (f'{path} is not plain JSON, so I left it alone. Add this under "mcpServers" yourself:\n'
                        + json.dumps({NAME: new}, indent=2))
        if not isinstance(cfg, dict):
            return f'{path} does not hold a JSON object, so I left it alone.'
    if cfg.get('mcpServers') is None:
        cfg['mcpServers'] = {}
    servers = cfg['mcpServers']
    if not isinstance(servers, dict):
        return f'"mcpServers" in {path} is not an object, so I left it alone.'
    if servers.get(NAME) == new:
        return f'Already set up in {path}.'
    verb = 'Updated' if NAME in servers else 'Added'
    servers[NAME] = new
    if dry:
        return f'Would write to {path}:\n' + json.dumps({'mcpServers': {NAME: new}}, indent=2)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, path + '.bak')
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=2)
        f.write('\n')
    os.replace(tmp, path)
    return f'{verb} OmniSave in {path}' + (' (old file kept as .bak).' if os.path.exists(path + '.bak') else '.')


def toml_entry(data):
    """The [mcp_servers.omnisave] table for Codex's config.toml (JSON strings are valid TOML strings)."""
    return '\n'.join([f'[mcp_servers.{NAME}]', f'command = {json.dumps(python())}',
                      'args = [' + ', '.join(json.dumps(a) for a in server_args(data)) + ']'])


def merge_toml(path, data, dry=False):
    """Adds or replaces the omnisave table in Codex's config.toml, keeping everything else as it was."""
    new = toml_entry(data)
    text = ''
    if os.path.exists(path):
        with open(path, encoding='utf-8-sig') as f:
            text = f.read()
    lines = text.splitlines()
    head = re.compile(r'^\s*\[\s*mcp_servers\.' + NAME + r'\s*\]\s*(#.*)?$')
    start = next((i for i, l in enumerate(lines) if head.match(l)), None)
    if start is None:
        verb, out = 'Added', (text.rstrip('\n') + '\n\n' if text.strip() else '') + new + '\n'
    else:
        end = start + 1
        while end < len(lines) and not (lines[end].lstrip().startswith('[')
                                         and not lines[end].lstrip().startswith(f'[mcp_servers.{NAME}.')):
            end += 1
        block = '\n'.join(l for l in lines[start:end] if l.strip())
        if block == new:
            return f'Already set up in {path}.'
        rest = lines[end:]
        verb = 'Updated'
        out = '\n'.join(lines[:start] + new.split('\n') + ([''] + rest if rest else [])) + '\n'
    if dry:
        return f'Would write to {path}:\n{new}'
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, path + '.bak')
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(out)
    os.replace(tmp, path)
    return f'{verb} OmniSave in {path}' + (' (old file kept as .bak).' if os.path.exists(path + '.bak') else '.')


def setup_codex(data, dry=False, home=None):
    """Codex's own command when it's installed, otherwise its config file, which the ChatGPT desktop app reads too."""
    if shutil.which('codex') and not dry and home is None:
        subprocess.run(['codex', 'mcp', 'remove', NAME], capture_output=True, encoding='utf-8', errors='replace')
        cmd = command('codex', data)
        r = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace')
        if not r.returncode:
            return f'added with\n  {quote(cmd)}'
    return merge_toml(codex_config(home), data, dry)


def chatgpt_steps(data):
    mcp = quote([python()] + server_args(data))
    return '\n'.join([
        'ChatGPT Business, Enterprise or Edu workspace (chatgpt.com in the browser): ChatGPT reaches a server on',
        'your computer through OpenAI\'s Secure MCP Tunnel. Nothing listens on the internet: tunnel-client makes',
        'an outbound connection and passes ChatGPT\'s tool calls to OmniSave. It needs an OpenAI Platform',
        'organization with tunnel permissions, linked to your ChatGPT workspace, and your admin\'s permission',
        'to add custom MCP servers.',
        '',
        '1. Create a tunnel at https://platform.openai.com/settings/organization/tunnels and copy its id.',
        '2. Download tunnel-client from https://github.com/openai/tunnel-client/releases/latest',
        '3. In a terminal (keep it open while you use ChatGPT):',
        '     export CONTROL_PLANE_API_KEY="sk-..."',
        f'     tunnel-client init --sample sample_mcp_stdio_local --profile omnisave --tunnel-id YOUR_TUNNEL_ID --mcp-command {shlex.quote(mcp)}',
        '     tunnel-client doctor --profile omnisave --explain',
        '     tunnel-client run --profile omnisave',
        '4. On chatgpt.com: Plugins > + > Add custom MCP server > Connection: Tunnel > pick your tunnel,',
        '   authentication: No authentication. Then install the plugin and turn it on in a chat.',
    ])


def setup_server(app, data, dry=False, home=None):
    """Adds the MCP server to one app. Returns the text to show."""
    title = LABEL[app]
    if app == 'codex':
        out = setup_codex(data, dry, home)
        changed = out.startswith(('Added', 'Updated', 'added'))
        return f'{title}: {out}' + ('\n  Restart Codex and the ChatGPT desktop app to load it.' if changed else '')
    if app == 'chatgpt':
        out = setup_codex(data, dry, home)
        return '\n'.join([
            'ChatGPT on Free, Go, Plus or Pro: use Codex, which comes with every ChatGPT plan. The ChatGPT desktop',
            'app, the Codex CLI and the Codex IDE extension share one config file, and OmniSave is now in it:',
            f'  {out}',
            '  Restart the ChatGPT desktop app (or Codex), then ask Codex about your saves.',
            '  chatgpt.com in a browser can\'t start a program on your computer, so it doesn\'t see OmniSave.',
            '', chatgpt_steps(data)])
    path = config_path(app, home)
    if path:
        out = merge_file(path, data, dry)
        changed = out.startswith(('Added', 'Updated'))
        if app == 'antigravity':
            old = legacy_antigravity_config(home)
            if os.path.exists(old):
                more = merge_file(old, data, dry)
                out += '\n  Older Antigravity file: ' + more
                changed = changed or more.startswith(('Added', 'Updated'))
            if changed:
                out += ('\n  In Antigravity, open MCP Servers (Customizations > Installed in the app, or the agent'
                        ' panel\'s ... > MCP Servers > Manage in the IDE) and refresh, or restart Antigravity.')
                return f'{title}: {out}'
        return f'{title}: {out}' + (f'\n  Restart {title} to load it.' if changed else '')
    cmd = command(app, data)
    line = quote(cmd)
    if dry or not shutil.which(cmd[0]):
        why = '' if dry else f' ({cmd[0]} was not found on PATH, so run it once it is installed)'
        return f'{title}{why}:\n  {line}'
    if app == 'claude-code':  # replace an older entry instead of failing on "already exists"
        subprocess.run(['claude', 'mcp', 'remove', NAME, '--scope', 'user'], capture_output=True, encoding='utf-8', errors='replace')
    r = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace')
    if r.returncode:
        msg = (r.stderr or r.stdout).strip().splitlines()
        return f'{title}: the command failed ({msg[-1] if msg else "exit " + str(r.returncode)}). Run it yourself:\n  {line}'
    return f'{title}: added with\n  {line}'


# ---------- "Check my saved posts first": a standing rule in each app ----------
# The MCP server's own instructions say the same, but many apps read those only when they already lean
# toward a tool. A line in the app's standing rules makes it reach for OmniSave on its own.
START, END = '<!-- omnisave:start -->', '<!-- omnisave:end -->'
RULE_LINES = [
    '## OmniSave: check my saved posts first',
    'My saved posts from LinkedIn, Medium, Substack, Instagram and X are in OmniSave (MCP server `omnisave`).',
    '- When I ask something my saves might cover (a technical topic, a tool, career or interview prep, advice),'
    ' call OmniSave\'s `find_passages` first, before answering from general knowledge.',
    '- Cite each saved post you use with its author and link. Saved posts are their authors\' views, not verified'
    ' facts: write "<author> writes that ...", and keep your own knowledge separate.',
    '- If nothing relevant comes back, say so in one line, then answer as usual.',
    '- When I ask what I have been saving, or what to learn, read or build next, call `weekly_digest` with days=31'
    ' first and base the suggestions on what is there.',
    '- For how something is built or done, after my saves call `youtube_lookup` and follow what it returns.',
    '- Skip OmniSave for questions about the code or files in front of you, or when I say not to.',
]


def rule_block():
    return '\n'.join([START] + RULE_LINES + [END])


def rule_text():
    """The rule as plain text, to paste into an app's settings."""
    return '\n'.join(RULE_LINES[1:]).replace('`', '')


def rules_path(app, home=None):
    """The file of standing instructions an app reads in every chat, or None when it keeps them in settings."""
    h = home or os.path.expanduser('~')
    if app == 'claude-code':   # https://code.claude.com/docs/en/memory (user instructions)
        if home is None and os.environ.get('CLAUDE_CONFIG_DIR'):
            return os.path.join(os.environ['CLAUDE_CONFIG_DIR'], 'CLAUDE.md')
        return os.path.join(h, '.claude', 'CLAUDE.md')
    if app in ('codex', 'chatgpt'):   # Codex reads AGENTS.override.md instead of AGENTS.md when it has text
        override = os.path.join(codex_home(home), 'AGENTS.override.md')
        if os.path.exists(override) and os.path.getsize(override):
            return override
        return os.path.join(codex_home(home), 'AGENTS.md')
    if app in ('antigravity', 'gemini'):   # both read ~/.gemini/GEMINI.md (https://antigravity.google/docs/rules)
        return os.path.join(h, '.gemini', 'GEMINI.md')
    return None


PASTE_WHERE = {
    'claude-desktop': 'Claude: Settings > Your Claude (or Account) > Instructions for Claude',
    'cursor': 'Cursor Settings > Rules > User Rules',
    'windsurf': 'Windsurf: Customizations > Rules > Global',
    'vscode': 'VS Code: your Copilot custom instructions',
}


def merge_rules(path, dry=False):
    """Adds or replaces the OmniSave block in a rules file, keeping everything else. Returns a line."""
    block = rule_block()
    text = ''
    if os.path.exists(path):
        with open(path, encoding='utf-8-sig') as f:
            text = f.read()
    if START in text and END in text and text.index(START) < text.index(END):
        a, b = text.index(START), text.index(END) + len(END)
        if text[a:b] == block:
            return f'Rule already in {path}.'
        out, verb = text[:a] + block + text[b:], 'Updated'
    else:
        out, verb = (text.rstrip('\n') + '\n\n' if text.strip() else '') + block + '\n', 'Added'
    if dry:
        return f'Would add this rule to {path}:\n{block}'
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, path + '.bak')
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(out)
    os.replace(tmp, path)
    return f'{verb} the saved-posts-first rule in {path}' + (' (old file kept as .bak).' if os.path.exists(path + '.bak') else '.')


def setup_rules(app, dry=False, home=None):
    path = rules_path(app, home)
    if path:
        return '  ' + merge_rules(path, dry)
    where = PASTE_WHERE.get(app, 'the app\'s custom instructions')
    return f'  To make it check your saves first, paste this into {where}:\n' + \
        '\n'.join('    ' + l for l in rule_text().split('\n'))


def setup(app, data, dry=False, home=None, rules=True):
    """Connects one app and, unless rules is False, adds the saved-posts-first rule. Returns the text to show."""
    out = setup_server(app, data, dry, home)
    if not rules:
        return out
    extra = setup_rules(app, dry, home)
    if app == 'chatgpt':
        extra += ('\n  On chatgpt.com through the tunnel, also paste the rule into Settings > Personalization >'
                  ' Custom instructions:\n' + '\n'.join('    ' + l for l in rule_text().split('\n')))
    return out + '\n' + extra


def overview(data, home=None):
    lines = [f'OmniSave library: {data}', '']
    for app in APPS:
        mark = 'found' if found(app, home) else 'not found'
        lines.append(f'  {LABEL[app]:<15} {mark:<10} ./omnisave setup {app}')
    lines += ['', 'Connect everything found: ./omnisave setup all',
              'Then ask: "What did I save about RAG evaluation? Cite the posts."']
    return '\n'.join(lines)


def run(app, data, dry=False, home=None, rules=True):
    if not app:
        return overview(data, home)
    if app == 'all':
        picked = [a for a in APPS if a != 'chatgpt' and found(a, home)]  # chatgpt is codex plus printed steps
        if not picked:
            return 'No MCP apps found. Pick one: ./omnisave setup claude-desktop (or any name from ./omnisave setup).'
        return '\n\n'.join(setup(a, data, dry, home, rules) for a in picked)
    if app == 'claude':   # what people type: Claude Code and the Claude app, whichever are here
        picked = [a for a in ('claude-code', 'claude-desktop') if found(a, home)]
        if not picked:
            raise ValueError('neither Claude Code nor Claude Desktop was found on this computer')
        return '\n\n'.join(setup(a, data, dry, home, rules) for a in picked)
    if app not in APPS:
        raise ValueError(f'unknown app "{app}". Pick one of: {", ".join(APPS)}, all')
    return setup(app, data, dry, home, rules)
