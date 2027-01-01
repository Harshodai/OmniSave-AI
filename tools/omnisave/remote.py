"""omnisave remote: your saves for apps that can't start a program on this computer.

claude.ai in a browser, the Claude phone apps and ChatGPT's developer mode reach MCP servers by web
address. This serves OmniSave's read-only tools (find, search, list, read, stats, digest, YouTube lookup; never
import or save) over
MCP's Streamable HTTP, on 127.0.0.1 only, at a secret address:

  omnisave remote               serve on http://127.0.0.1:8766/mcp/<secret>; print what to do next
  omnisave remote --tunnel      also open a Cloudflare quick tunnel (needs cloudflared) and print the
                                https address to paste into the app's "Add custom connector"
  omnisave remote --new-secret  make a new secret, so an address you gave out stops working

Anyone who has the full address can read your saves while this runs, so treat it like a password. It
stops when you press Ctrl+C or close the terminal, and your saves never leave this computer except as the
answers to the tool calls the app makes.
"""
import hmac, json, os, re, secrets, shutil, subprocess, sys, threading, uuid
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mcp_server, store  # noqa: E402

MAX_BODY = 1_000_000
# browsers send Origin; an app's servers calling the address usually don't. Pages anywhere else are refused.
ORIGINS = ('claude.ai', 'claude.com', 'chatgpt.com', 'openai.com', 'localhost', '127.0.0.1')


def secret(d, new=False):
    """The secret part of the address, kept in DATA/remote-secret (readable by you only)."""
    path = os.path.join(d, 'remote-secret')
    if not new:
        try:
            with open(path, encoding='ascii') as fh:
                s = fh.read().strip()
            if re.fullmatch(r'[A-Za-z0-9_-]{32,}', s):
                return s
        except OSError:
            pass
    s = secrets.token_urlsafe(32)
    fd = os.open(path + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='ascii') as fh:
        fh.write(s)
    os.replace(path + '.tmp', path)
    return s


def origin_ok(origin):
    if not origin:
        return True
    host = (urlsplit(origin).hostname or '').lower()
    return any(host == o or host.endswith('.' + o) for o in ORIGINS)


def handler_for(key):
    import http.server
    path = '/mcp/' + key

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def _send(self, code, body=b'', ctype='application/json', extra=None):
            self.send_response(code)
            if body:
                self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _mine(self):
            # constant-time check of the secret; any other path looks like nothing is here
            return hmac.compare_digest(self.path.split('?', 1)[0].rstrip('/').encode(), path.encode())

        def do_POST(self):
            if not self._mine():
                return self._send(404, b'{"error":"not found"}')
            if not origin_ok(self.headers.get('Origin')):
                return self._send(403, b'{"error":"forbidden origin"}')
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                n = -1
            if not 0 < n <= MAX_BODY:
                return self._send(413 if n > MAX_BODY else 400, b'{"error":"bad length"}')
            try:
                msg = json.loads(self.rfile.read(n).decode('utf-8'))
            except (ValueError, UnicodeDecodeError):
                return self._send(400, mcp_server.dump({'jsonrpc': '2.0', 'id': None,
                                                        'error': {'code': -32700, 'message': 'Parse error'}}).encode())
            replies = mcp_server.answer(msg, remote=True)
            if not replies:
                return self._send(202)   # only notifications
            extra = {}
            if any(isinstance(m, dict) and m.get('method') == 'initialize' for m in (msg if isinstance(msg, list) else [msg])):
                extra['Mcp-Session-Id'] = uuid.uuid4().hex
            body = replies if isinstance(msg, list) else replies[0]
            return self._send(200, mcp_server.dump(body).encode('utf-8'), extra=extra)

        def do_GET(self):
            # no server-to-client stream: answers come back on each POST
            if not self._mine():
                return self._send(404, b'{"error":"not found"}')
            return self._send(405, b'{"error":"use POST"}', extra={'Allow': 'POST'})

        def do_DELETE(self):
            return self._send(200 if self._mine() else 404)

    return Handler


def start_tunnel(port, out=print):
    """Starts a Cloudflare quick tunnel to the port; returns (process, https base) or (None, reason)."""
    exe = shutil.which('cloudflared')
    if not exe:
        return None, 'cloudflared is not installed (on a Mac: brew install cloudflared)'
    p = subprocess.Popen([exe, 'tunnel', '--no-autoupdate', '--url', f'http://127.0.0.1:{port}'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors='replace')
    found = {}
    done = threading.Event()

    def read():
        for line in p.stderr:
            m = re.search(r'https://[a-z0-9-]+\.trycloudflare\.com', line)
            if m and 'url' not in found:
                found['url'] = m.group(0)
                done.set()
        done.set()
    threading.Thread(target=read, daemon=True).start()
    done.wait(40)
    if 'url' not in found:
        p.terminate()
        return None, 'cloudflared did not report an address within 40 seconds'
    return p, found['url']


def serve(port=8766, tunnel=False, new_secret=False, out=print):
    import http.server
    d = store.data_dir()
    key = secret(d, new_secret)
    if not 0 < port < 65536:
        raise ValueError(f'port must be 1 to 65535, not {port}')
    try:
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), handler_for(key))
    except OSError as e:
        raise ValueError(f'port {port} is busy or not allowed ({e.strerror or e}). Try: omnisave remote --port {port + 1}')
    local = f'http://127.0.0.1:{port}/mcp/{key}'
    out(f'OmniSave remote MCP (read only) for the library in {d}')
    out(f'  On this computer: {local}')
    proc = None
    if tunnel:
        proc, got = start_tunnel(port, out)
        if proc:
            out(f'  For claude.ai, the Claude phone apps or ChatGPT: {got}/mcp/{key}')
            out('  Paste that whole address into the app: claude.ai > Settings > Connectors > Add custom connector '
                '(no OAuth). It changes each time you start a quick tunnel; a named Cloudflare tunnel keeps one address.')
        else:
            out(f'  No tunnel: {got}. Expose http://127.0.0.1:{port} with any HTTPS tunnel and add /mcp/<secret>.')
    else:
        out('  For claude.ai or your phone, run with --tunnel (needs cloudflared), or put any HTTPS tunnel in '
            f'front of http://127.0.0.1:{port} and add /mcp/<secret> from the address above.')
    out('  Anyone with the full address can read your saves while this runs. Ctrl+C stops it; '
        '--new-secret retires old addresses.')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        out('')
    finally:
        srv.server_close()
        if proc:
            proc.terminate()
