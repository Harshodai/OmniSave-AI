"""Build semantic.json, the term table that lets Ask search saves by meaning.

  python3 tools/omnisave/semantic.py [--data DIR] [--out DIR] [--dims 256] [--terms 24000]

Latent semantic analysis over your own saves: TF-IDF on passages of every saved post and
article, then a truncated SVD, so words that show up in the same kind of passage end up
close together ("grounding" near "rag" and "retrieval", "partition" near "shard"). The page
loads the term table, folds each passage and each question into the same space, and ranks
passages by cosine similarity alongside the keyword (BM25) ranking. No model or network is
needed at question time, and new saves are covered without a rebuild (their words just
have to be in the table).

Needs numpy, scipy and scikit-learn. Reads library.json, posts.json and fulltext.json from
--data. The tokenizer below must match toks() in apps/omnisave-web/index.html.
"""
import argparse, base64, json, os, re, sys, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from keys import rec_key  # noqa: E402

STOPW = set("a an the and or of to in on for with about from by is are was were be been it its this that these those what which who whom how why when where do does did i me my we our you your they them their can could should would will any some all more most than then so as at into over under via vs not no yes up out just also get got have has had there here saved saves save post posts tell show give list find based like really think thinking um uh okay ok kind sort maybe actually if but because want need please don doesn didn isn aren wasn weren won wouldn couldn shouldn im ive ve ll re let very much too only own same such each both while until again once ever still already even".split())
NONWORD = re.compile(r'[^\w]+|_')


def stem(w):
    if len(w) > 5 and w.endswith('ing'):
        return w[:-3]
    if len(w) > 4 and w.endswith('ies'):
        return w[:-3] + 'y'
    if len(w) > 4 and re.search(r'(ss|x|ch|sh)es$', w):
        return w[:-2]
    if len(w) > 3 and w.endswith('s') and not w.endswith('ss'):
        return w[:-1]
    if len(w) > 5 and w.endswith('ed'):
        return w[:-2]
    return w


def fold(s):
    """Same as fold() on the page: no accents, no fancy Unicode letters, lower case, c++ and c# kept."""
    s = unicodedata.normalize('NFKD', str(s or ''))
    s = ''.join(ch for ch in s if not 0x300 <= ord(ch) <= 0x36f)
    s = unicodedata.normalize('NFKC', s).lower()
    s = re.sub(r'(^|[^\w])c\+\+', r'\1 cpp ', s)
    s = re.sub(r'(^|[^\w])([cf])#', lambda m: m.group(1) + (' csharp ' if m.group(2) == 'c' else ' fsharp '), s)
    s = re.sub(r'(^|[^\w])\.net\b', r'\1 dotnet ', s)
    return s


def toks(s):
    s = NONWORD.sub(' ', fold(s))
    return [stem(w) for w in s.split() if len(w) > 1 and w not in STOPW]


def passages(text, size=1300):
    out, cur, n = [], [], 0
    for p in text.split('\n'):
        p = p.strip()
        if not p:
            continue
        if cur and n + len(p) > size:
            out.append(' '.join(cur))
            cur, n = [], 0
        cur.append(p)
        n += len(p)
    if cur:
        out.append(' '.join(cur))
    return out


def load(p, d):
    try:
        with open(p, encoding='utf-8') as fh:
            return json.load(fh)
    except FileNotFoundError:
        return d


def build(data, dims=256, max_terms=24000, min_df=3):
    import numpy as np
    from sklearn.decomposition import TruncatedSVD
    from sklearn.feature_extraction.text import TfidfVectorizer
    lib = load(os.path.join(data, 'library.json'), [])
    texts = dict(load(os.path.join(data, 'posts.json'), {}))
    for k, v in load(os.path.join(data, 'fulltext.json'), {}).items():
        if isinstance(v, str):
            texts[k] = v
    docs = []
    for r in lib:
        head = ' '.join([r.get('title', '')] * 2 + [r.get('gist', ''), r.get('topic', '')])
        t = texts.get(rec_key(r))
        if t and len(t) > 40:
            docs += [head + ' ' + p for p in passages(t)]
        else:
            docs.append(head)
    vec = TfidfVectorizer(analyzer=toks, sublinear_tf=True, min_df=min_df, max_df=0.5, max_features=max_terms, norm='l2')
    X = vec.fit_transform(docs)
    svd = TruncatedSVD(n_components=dims, algorithm='randomized', n_iter=7, random_state=7)
    svd.fit(X)
    # terms x dims, weighted by the square root of each dimension's strength
    V = (svd.components_.T * np.sqrt(svd.singular_values_)).astype('float32')
    terms = vec.get_feature_names_out().tolist()
    idf = vec.idf_.astype('float32')
    # one int8 row per term with its own scale; the page multiplies back
    scale = np.abs(V).max(axis=1) / 127.0
    scale[scale == 0] = 1.0
    q = np.round(V / scale[:, None]).clip(-127, 127).astype('int8')
    return dict(v=1, dims=dims, docs=len(docs), terms=terms,
                idf=[round(float(x), 3) for x in idf], scale=[float('%.4g' % x) for x in scale],
                vec=base64.b64encode(q.tobytes()).decode('ascii')), (vec, svd, X, docs)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--data', default=os.environ.get('OMNISAVE_DATA', os.path.join(ROOT, 'data', 'omnisave')))
    ap.add_argument('--out', default=os.path.join(ROOT, 'apps', 'omnisave-web'))
    ap.add_argument('--dims', type=int, default=256)
    ap.add_argument('--terms', type=int, default=24000)
    a = ap.parse_args(argv)
    table, _ = build(a.data, a.dims, a.terms)
    os.makedirs(a.out, exist_ok=True)
    p = os.path.join(a.out, 'semantic.json')
    with open(p, 'w', encoding='utf-8') as fh:
        json.dump(table, fh, separators=(',', ':'))
    print(p, len(table['terms']), 'terms,', table['docs'], 'passages,', os.path.getsize(p), 'bytes')


if __name__ == '__main__':
    main()
