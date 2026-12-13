"""omnisave eval: how well search finds the right save, and what an answer costs in tokens.

  omnisave eval                                   # the made-up labelled set in tests/fixtures
  omnisave eval --questions my.jsonl              # your own questions against your own library

A questions file has one JSON object per line: {"q": "...", "expect": "part of the link or title",
"platform": "Medium" (optional)}. The built-in set has 30 made-up saves and 40 questions: direct
ones, paraphrases that share few words with the save, and ones filtered to one site.

Reported: Recall@1/3/5 (the expected save is in the top k passages find_passages returns),
MRR (mean of 1/rank), median and 95th percentile time per question, and tokens: what one
find_passages answer costs against pasting the whole library into the prompt. Tokens are
estimated as characters / 4, the usual rule of thumb for English, not a tokenizer count.
"""
import argparse, json, os, statistics, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import api, store  # noqa: E402

CORPUS = os.path.join(ROOT, 'tests', 'fixtures', 'eval_corpus.json')


def build_corpus(path, corpus):
    """Write a corpus file's saves as a library in PATH (the same files an import writes)."""
    by, posts, full = {}, {}, {}
    for s in corpus['saves']:
        r = {k: s.get(k, '') for k in ('platform', 'title', 'gist', 'author', 'source', 'url', 'published', 'saved')}
        r['published'] = r['published'] or '2026-11-01'
        by.setdefault(s['platform'], []).append(r)
        (posts if s['platform'] in store.POSTS else full)[store.rec_key(r)] = s['text']
    os.makedirs(path, exist_ok=True)
    for p in store.PLATFORMS:
        with open(os.path.join(path, store.FILES[p] + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(by.get(p, []), fh)
    for name, obj in (('posts.json', posts), ('fulltext.json', full)):
        with open(os.path.join(path, name), 'w', encoding='utf-8') as fh:
            json.dump(obj, fh)
    return {s['id']: s['url'] for s in corpus['saves']}


def ranked_urls(question, platform='', limit=5):
    db = store.connect(store.data_dir())
    rows, _, _ = store.search(db, question, limit, 'passages', platform=platform)
    db.close()
    return [s['url'] for s, _ in rows]


def run(questions, expect_url, limit=5):
    per_kind, ranks, times, sizes = {}, [], [], []
    misses = []
    for q in questions:
        t = time.perf_counter()
        urls = ranked_urls(q['q'], q.get('platform', ''), limit)
        times.append((time.perf_counter() - t) * 1000)
        sizes.append(len(api.find_passages(q['q'], platform=q.get('platform', ''))))
        want = expect_url(q['expect'])
        rank = next((i for i, u in enumerate(urls, 1) if want(u)), None)
        ranks.append(rank)
        per_kind.setdefault(q.get('kind', 'direct'), []).append(rank)
        if rank != 1:
            misses.append((q['q'], rank))
    return ranks, per_kind, times, sizes, misses


def recall(ranks, k):
    return sum(1 for r in ranks if r and r <= k) / len(ranks)


def mrr(ranks):
    return sum(1 / r for r in ranks if r) / len(ranks)


def library_tokens(d):
    n = 0
    for f in ('library.json', 'posts.json', 'fulltext.json') + tuple(store.FILES[p] + '.json' for p in store.PLATFORMS):
        for base in (d, store.pdir(d)):
            p = os.path.join(base, f)
            if os.path.exists(p):
                n += os.path.getsize(p)
                break
    return n // 4


def report(ranks, per_kind, times, sizes, misses, lib_tokens, title):
    pct = lambda x: f'{x * 100:.0f}%'
    times = sorted(times)
    p95 = times[min(len(times) - 1, int(round(0.95 * (len(times) - 1))))]
    out = [f'## {title}', '', f'{len(ranks)} questions.', '',
           '| Questions | Count | Recall@1 | Recall@3 | Recall@5 | MRR |', '|---|---|---|---|---|---|']
    for kind, rs in [('All', ranks)] + sorted(per_kind.items()):
        out.append(f'| {kind} | {len(rs)} | {pct(recall(rs, 1))} | {pct(recall(rs, 3))} | {pct(recall(rs, 5))} | {mrr(rs):.2f} |')
    answer = int(statistics.median(sizes) / 4)
    out += ['', '| Cost per question | Value |', '|---|---|',
            f'| Search time, median | {statistics.median(times):.1f} ms |',
            f'| Search time, 95th percentile | {p95:.1f} ms |',
            f'| find_passages answer, median | about {answer:,} tokens |',
            f'| Pasting this whole library instead | about {lib_tokens:,} tokens |']
    if misses:
        out += ['', 'Not ranked first: ' + '; '.join(f'"{q}" ({"rank " + str(r) if r else "not in top 5"})' for q, r in misses)]
    return '\n'.join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='omnisave eval', description=__doc__.split('\n')[0])
    ap.add_argument('--questions', help='JSON lines file of {"q", "expect", "platform"} (default: the built-in made-up set)')
    ap.add_argument('--corpus', default=CORPUS, help=argparse.SUPPRESS)
    ap.add_argument('--json', action='store_true', help='print the numbers as JSON')
    a = ap.parse_args(argv)
    if a.questions:
        with open(a.questions, encoding='utf-8') as fh:
            questions = [json.loads(x) for x in fh if x.strip()]
        d = store.data_dir()
        expect_url = lambda e: (lambda u: e.lower() in (u or '').lower())
        title = f'OmniSave retrieval on your library ({d})'
        ranks, per_kind, times, sizes, misses = run(questions, expect_url)
    else:
        with open(a.corpus, encoding='utf-8') as fh:
            corpus = json.load(fh)
        with tempfile.TemporaryDirectory() as d:
            os.environ['OMNISAVE_DATA'] = d
            ids = build_corpus(d, corpus)
            expect_url = lambda e: (lambda u: u == ids[e])
            ranks, per_kind, times, sizes, misses = run(corpus['questions'], expect_url)
            lib = library_tokens(d)
        title = f'OmniSave retrieval on the made-up eval set ({len(corpus["saves"])} saves)'
    if a.questions:
        lib = library_tokens(store.data_dir())
    if a.json:
        print(json.dumps({'questions': len(ranks), 'recall@1': recall(ranks, 1), 'recall@3': recall(ranks, 3),
                          'recall@5': recall(ranks, 5), 'mrr': mrr(ranks),
                          'by_kind': {k: {'recall@3': recall(v, 3), 'mrr': mrr(v)} for k, v in per_kind.items()},
                          'median_ms': statistics.median(times), 'answer_tokens': int(statistics.median(sizes) / 4),
                          'library_tokens': lib}, indent=2))
    else:
        print(report(ranks, per_kind, times, sizes, misses, lib, title))
    return 0


if __name__ == '__main__':
    sys.exit(main())
