"""Keys shared by the OmniSave tools and the web page.

hk(url)   - the page's record key: FNV-1a over the UTF-16 code units, in base 36.
norm(url) - the dedupe key: one save, one key, whatever form the link took.
"""
import re
from urllib.parse import urlsplit

def hk(s):
    b = s.encode('utf-16-le')
    h = 2166136261
    for i in range(0, len(b), 2):
        h ^= int.from_bytes(b[i:i + 2], 'little')
        h = (h * 16777619) & 0xffffffff
    d = '0123456789abcdefghijklmnopqrstuvwxyz'
    o = ''
    while True:
        o = d[h % 36] + o
        h //= 36
        if h == 0:
            return o

def rec_key(r):
    """The key the page gives a record (see hk in apps/omnisave-web/index.html)."""
    return hk(r.get('url') or (r.get('platform', '') + '|' + r.get('title', '')))

LI = re.compile(r'(?:urn:li:(?:activity|ugcPost|share):|linkedin\.com/posts/[^?#]*-(?:activity|ugcPost|share)-)(\d+)')
LP = re.compile(r'linkedin\.com/(?:p/([A-Za-z0-9_-]+)|[^?#]*#post-([0-9a-z]+))')   # short links keep their case
IG = re.compile(r'instagram\.com/(?:[^/]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)')
XS = re.compile(r'(?:^|[/.])(?:x|twitter)\.com/(?:[^/]+|i/web)/status(?:es)?/(\d+)')
MD = re.compile(r'-([0-9a-f]{8,12})(?:[/?#]|$)')
YT = re.compile(r'(?:youtu\.be/|youtube\.com/(?:watch\?(?:[^#]*&)?v=|shorts/|live/))([A-Za-z0-9_-]{11})')

def norm(url, platform=''):
    u = (url or '').strip()
    if not u:
        return ''
    m = YT.search(u)
    if m:
        return 'yt:' + m.group(1)
    m = LI.search(u)
    if m:
        return 'li:' + m.group(1)
    m = LP.search(u)
    if m:
        return 'lp:' + (m.group(1) or '#' + m.group(2))
    m = IG.search(u)
    if m:
        return 'ig:' + m.group(1)
    m = XS.search(u)
    if m:
        return 'x:' + m.group(1)
    if platform == 'Medium' or 'medium.com' in u:
        m = MD.search(u.split('?')[0])
        if m:
            return 'md:' + m.group(1)
    p = urlsplit(u)
    return (p.netloc.lower().removeprefix('www.') + p.path.rstrip('/')).lower()
