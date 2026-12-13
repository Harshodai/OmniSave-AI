"""Answers from your saves with a small model running on your own computer, through Ollama.

Nothing leaves the machine: the search index finds the passages, and a local model (for
example llama3.2:3b) writes the cited answer. Standard library only (urllib); Ollama
itself is a separate app the user installs from ollama.com.

  ollama pull llama3.2:3b
  omnisave local                       # checks that Ollama runs and the model is pulled
  omnisave ask --local how do I evaluate a RAG system
  omnisave serve --model llama3.2:3b   # the library page's Ask, briefs and summaries use it too

OLLAMA_HOST (default http://127.0.0.1:11434) and OMNISAVE_MODEL (default llama3.2:3b) can be set.
"""
import json, os, re, sys, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import api, store  # noqa: E402

DEFAULT_MODEL = 'llama3.2:3b'
SMALL = [('llama3.2:3b', '2.0 GB', 'the default: good answers on most laptops'),
         ('qwen2.5:3b', '1.9 GB', 'similar size, strong at following the citation rules'),
         ('llama3.2:1b', '1.3 GB', 'for older laptops; shorter, plainer answers'),
         ('qwen2.5:1.5b', '1.0 GB', 'the smallest that still cites well')]

RULES = ("You answer questions from the reader's own saved posts and articles. Use only the numbered passages "
         "below. Put the passage number in square brackets after each claim, like [2]. If the passages do not "
         "answer the question, say so in one sentence and do not answer from memory. Keep it under 200 words.")


class LocalModelError(Exception):
    pass


def host():
    h = os.environ.get('OLLAMA_HOST') or 'http://127.0.0.1:11434'
    if not h.startswith('http'):
        h = 'http://' + h
    return h.rstrip('/')


def model_name(m=None):
    return m or os.environ.get('OMNISAVE_MODEL') or DEFAULT_MODEL


def _req(path, body=None, timeout=10):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(host() + path, data=data, headers={'Content-Type': 'application/json'},
                               method='POST' if data else 'GET')
    try:
        return urllib.request.urlopen(r, timeout=timeout)
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode() or '{}').get('error') or str(e)
        except ValueError:
            msg = str(e)
        raise LocalModelError(msg) from None
    except (urllib.error.URLError, OSError) as e:
        raise LocalModelError(f'Ollama is not running at {host()} ({getattr(e, "reason", e)}). '
                              'Install it from https://ollama.com and start it.') from None


def models():
    """Names of the models Ollama has pulled."""
    with _req('/api/tags') as r:
        return [m.get('name', '') for m in json.load(r).get('models', [])]


def has(m, names):
    return m in names or (':' not in m and f'{m}:latest' in names)


def status(m=None):
    """A short report: is Ollama running, is the model pulled, what to run next."""
    m = model_name(m)
    try:
        names = models()
    except LocalModelError as e:
        return False, f'{e}\n\nThen run:\n  ollama pull {m}\n  ./omnisave local'
    if not has(m, names):
        got = ', '.join(names) or 'none yet'
        return False, (f'Ollama is running at {host()}, but {m} is not pulled (pulled: {got}).\n'
                       f'Run:\n  ollama pull {m}\nor use one you have: OMNISAVE_MODEL=<name> ./omnisave ask --local ...')
    return True, (f'Ready: {m} on Ollama at {host()}.\n'
                  f'  ./omnisave ask --local how do I evaluate a RAG system\n'
                  f'  ./omnisave serve --model {m}   # the library page answers with it too')


def chat(messages, m=None, on_text=None, fmt=None, timeout=300):
    """Stream a reply from Ollama's /api/chat. Returns (text, truncated)."""
    if isinstance(messages, str):
        messages = [{'role': 'user', 'content': messages}]
    body = {'model': model_name(m), 'messages': messages, 'stream': True, 'options': {'temperature': 0.2}}
    if fmt:
        body['format'] = fmt
    text, truncated = '', False
    with _req('/api/chat', body, timeout) as r:
        for line in r:
            line = line.strip()
            if not line:
                continue
            ev = json.loads(line)
            if ev.get('error'):
                raise LocalModelError(ev['error'])
            piece = (ev.get('message') or {}).get('content') or ''
            if piece:
                text += piece
                if on_text:
                    on_text(piece)
            if ev.get('done'):
                truncated = ev.get('done_reason') == 'length'
                break
    return text, truncated


def answer(question, m=None, on_text=None, **flt):
    """find_passages, then a local model writes the cited answer. Returns the full text with sources."""
    passages = api.find_passages(question, **flt)
    if not re.match(r'\d+ passages? from', passages):
        return passages            # empty library or nothing matched: no model call needed
    prompt = f'{RULES}\n\nQuestion: {question}\n\nPassages:\n{passages.split(chr(10), 1)[1].strip()}'
    text, cut = chat([{'role': 'user', 'content': prompt}], m, on_text)
    links = re.findall(r'^\[(\d+)\] (.+) \([^\n]*\) id \S+\n(https?://\S+)', passages, re.M)
    tail = '\n\nSources:\n' + '\n'.join(f'[{n}] {t} {u}' for n, t, u in links)
    if on_text:
        on_text(tail)
    return text.strip() + (' (cut short)' if cut else '') + tail
