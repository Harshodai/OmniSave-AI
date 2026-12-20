/* OmniSave sync collector.
 *
 * Run it in a browser tab that is signed in to the site, on the page named
 * below, from the DevTools console or from an agent that can run page scripts.
 * It reads your saved list with the same requests the site's own page makes,
 * from inside your signed-in tab. It changes nothing on the site.
 *
 *   LinkedIn   https://www.linkedin.com/my-items/saved-posts/
 *   Instagram  any instagram.com page while signed in
 *   Medium     https://medium.com/@<you>/list/reading-list
 *   Substack   https://substack.com/inbox/saved
 *   X          https://x.com/i/history/likes (Likes) or https://x.com/i/bookmarks (Bookmarks);
 *              pass xList: 'likes' or 'bookmarks' to choose, else it follows the open tab
 *
 * Then:
 *   OMNI.start({mode: 'new', known: [...]})   // or mode 'full' to read the whole list
 *   OMNI.status()                             // poll until done is true
 *   OMNI.download()                           // by hand: saves omnisave-<site>-<date>.json
 *   OMNI.show(i)                              // agent: puts part i in the page as OSBEGIN/OSEND lines
 *   await OMNI.wait(40)                       // agent: waits up to 40 s, then returns part 0 as OSBEGIN/OSEND
 *                                             //   text (saves you already have as key and link only); OMNI.cpart(i) for the rest
 *   OMNI.resume()                             // after a reload: paste this file again, go on from the last page
 *   OMNI.clear()                              // remove the checkpoint from this site's localStorage when done
 *
 * Text (post text, or article text for Medium and Substack) is kept only for saves not in
 * `known`; pass text: 'all' to keep it for every save, or text: false to keep none.
 *
 * `known` holds dedupe keys from `merge.py known` (the newest saves you already
 * have). In mode 'new' the collector stops after `stopAfter` known saves in a
 * row, so a daily sync reads a page or two, not the whole list.
 * Each item: {platform, key, url, title, gist, author, source, published, saved, text, preview}.
 */
(() => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const host = location.hostname;
  const platform = /linkedin\.com$/.test(host) ? 'LinkedIn' : /instagram\.com$/.test(host) ? 'Instagram'
    : /substack\.com$/.test(host) ? 'Substack' : /medium\.com$/.test(host) ? 'Medium'
    : /(^|\.)(x|twitter)\.com$/.test(host) ? 'X' : '';
  const clean = s => String(s || '').replace(/[\t\r ]+/g, ' ').replace(/[ ]*\n[ ]*/g, '\n').trim();
  const line1 = s => clean(s).replace(/\n+/g, ' ');
  const split = t => { const ls = clean(t).split('\n').map(x => x.trim()).filter(Boolean);
    return { title: (ls[0] || '').slice(0, 160), gist: ls.slice(1).join(' ').slice(0, 160) }; };
  const isoDay = ms => ms ? new Date(ms).toISOString().slice(0, 10) : '';
  const norm = (u, p) => {
    u = String(u || '').trim(); if (!u) return '';
    let m = u.match(/urn:li:(?:activity|ugcPost|share):(\d+)/); if (m) return 'li:' + m[1];
    m = u.match(/instagram\.com\/(?:[^/]+\/)?(?:p|reel|reels|tv)\/([A-Za-z0-9_-]+)/); if (m) return 'ig:' + m[1];
    m = u.match(/(?:^|[/.])(?:x|twitter)\.com\/(?:[^/]+|i\/web)\/status(?:es)?\/(\d+)/); if (m) return 'x:' + m[1];
    if (p === 'Medium' || /medium\.com/.test(u)) { m = u.split('?')[0].match(/-([0-9a-f]{8,12})(?:[/?#]|$)/); if (m) return 'md:' + m[1]; }
    try { const x = new URL(u); return (x.host.toLowerCase().replace(/^www\./, '') + x.pathname.replace(/\/+$/, '')).toLowerCase(); } catch (e) { return u.toLowerCase(); }
  };
  const htmlText = html => {
    const d = new DOMParser().parseFromString(html || '', 'text/html');
    d.querySelectorAll('script,style,figure,iframe,svg,img,picture,.subscription-widget-wrap,.subscription-widget,.button-wrapper,.captioned-button-wrap,.footnote-anchor,.paywall,.image-link').forEach(e => e.remove());
    d.querySelectorAll('h1,h2,h3,h4,h5,h6').forEach(e => e.prepend('\u0001'));
    d.querySelectorAll('li').forEach(e => e.prepend('\u0002'));
    d.querySelectorAll('p,div,h1,h2,h3,h4,h5,h6,li,br,blockquote,pre,tr,ul,ol').forEach(e => e.after('\n'));
    return d.body.textContent.split('\n').map(s => s.replace(/[ \t ]+/g, ' ').trim()).filter(Boolean)
      .map(s => s.replace(/^\u0001\s*/, '## ').replace(/^\u0002\s*/, '• ').replace(/[\u0001\u0002]/g, ''))
      .filter(s => s !== '##' && s !== '•').join('\n');
  };

  const S = { platform, mode: 'new', stopped: false, phase: 'idle', pages: 0, n: 0, known: 0, texts: 0, err: null, done: false, complete: false, items: [] };
  let opts = { mode: 'new', known: [], stopAfter: 12, text: true, delay: 1200, maxPages: 400, maxEmpty: 8 };
  let knownSet = new Set(), run = 0, seen = new Set(), R = {};
  // A checkpoint after every page, in this site's localStorage, so a sync that is cut off (the tab
  // reloads or moves to another page) can go on with OMNI.resume() instead of starting over.
  const CKEY = 'omnisave-sync';
  const ck = cur => {
    R.cur = cur;
    try {
      localStorage.setItem(CKEY, JSON.stringify({ platform, at: new Date().toISOString(), cur, known: [...knownSet],
        opts: Object.assign({}, opts, { known: undefined }), S: Object.assign({}, S, { items: undefined }),
        items: opts.text === false ? S.items.map(it => Object.assign({}, it, { text: '' })) : S.items }));
      S.checkpoint = true;
    } catch (e) { S.checkpoint = false; }
  };
  // Returns false when the collector should stop (mode 'new' and enough known saves in a row).
  const add = it => {
    // A cut such as title.slice(0, 120) counts UTF-16 units, so it can end in half an emoji or a math
    // letter (a lone surrogate), which Python cannot write as UTF-8: drop any half left over.
    for (const f in it) if (typeof it[f] == 'string') it[f] = it[f].replace(/\p{Cs}/gu, '');
    it.platform = platform; it.key = norm(it.url, platform);
    if (!it.key || seen.has(it.key)) return true;
    seen.add(it.key); S.items.push(it); S.n = S.items.length;
    if (knownSet.has(it.key)) { run++; S.known++; } else run = 0;
    if (opts.mode === 'new' && run >= opts.stopAfter) { S.stopped = true; return false; }
    return true;
  };
  // Health of this read, reported with the result so merge.py can say what went wrong in plain words.
  const H = { retries: 0, emptyPages: 0, signedOut: false, textErrors: 0 };
  const signedOut = () => { H.signedOut = true; return new Error('signed out of ' + platform + ': sign in on the site, then run it again'); };
  const get = async (u, init) => {
    for (let a = 0; a < 6; a++) {
      let r;
      try { r = await fetch(u, Object.assign({ credentials: 'include' }, init || {})); }
      catch (e) { H.retries++; await sleep(2000 * 2 ** a + Math.random() * 1000); continue; }  // network blip
      if (r.status === 401 || r.status === 403) throw signedOut();
      if (r.redirected && /\/(login|signin|uas\/login|accounts\/login|i\/flow\/login)/i.test(r.url)) throw signedOut();
      if (r.status === 429 || r.status >= 500) { H.retries++; await sleep(4000 * 2 ** a + Math.random() * 2000); continue; }
      if (!r.ok) throw new Error('status ' + r.status);
      return r;
    }
    throw new Error('the site kept refusing (throttled); try again later');
  };
  // Capture one of the page's own requests so query ids and versions always match the site.
  const capture = (test, trigger, ms) => new Promise((res, rej) => {
    const of = window.fetch, oo = XMLHttpRequest.prototype.open, os = XMLHttpRequest.prototype.send;
    let done = false;
    const finish = v => { if (done) return; done = true; window.fetch = of; XMLHttpRequest.prototype.open = oo; XMLHttpRequest.prototype.send = os; v ? res(v) : rej(new Error('could not see the page load its list; scroll the saved list once and try again')); };
    window.fetch = function (i, o) { try { const u = typeof i === 'string' ? i : i.url; const b = o && o.body; if (test(u, b)) finish({ url: u, body: b }); } catch (e) {} return of.apply(this, arguments); };
    XMLHttpRequest.prototype.open = function (m, u) { this.__u = String(u); return oo.apply(this, arguments); };
    XMLHttpRequest.prototype.send = function (b) { try { if (test(this.__u, b)) finish({ url: this.__u, body: b }); } catch (e) {} return os.apply(this, arguments); };
    trigger(); setTimeout(() => finish(null), ms || 20000);
  });

  const C = {};
  C.LinkedIn = async () => {
    if (!/\/my-items\/saved-posts/.test(location.pathname)) throw new Error('open https://www.linkedin.com/my-items/saved-posts/ first');
    const cap = await capture(u => /voyager\/api\/graphql/.test(u) && /start:\d+/.test(decodeURIComponent(u)), () => {
      let k = 0; const t = setInterval(() => { const b = [...document.querySelectorAll('main button')].find(b => /Show more results/i.test(b.innerText)); if (b) b.click(); else window.scrollTo(0, document.body.scrollHeight); if (++k > 12) clearInterval(t); }, 1200);
    });
    const csrf = (document.cookie.match(/JSESSIONID="?([^";]+)/) || [])[1];
    const headers = { 'csrf-token': csrf, accept: 'application/vnd.linkedin.normalized+json+2.1', 'x-restli-protocol-version': '2.0.0' };
    let { start = 0, tok = null } = R.cur || {}, empty = 0;
    // LinkedIn sometimes returns empty pages in the middle of the list, so only a long run of them ends it.
    while (S.pages < opts.maxPages && empty < opts.maxEmpty) {
      const x = new URL(cap.url, location.href);
      // The captured request may be the first page, which has no paginationToken field: drop any token, then add ours after start.
      // Without the token LinkedIn ignores start and returns the first page again.
      const v = x.searchParams.get('variables').replace(/paginationToken:[^,)]+,?/, '').replace(/start:\d+/, 'start:' + start + (tok ? ',paginationToken:' + tok : ''));
      const enc = encodeURIComponent(v).replace(/%28/g, '(').replace(/%29/g, ')').replace(/%3A/g, ':').replace(/%2C/g, ',');
      const u = x.toString().replace(/variables=[^&]+/, 'variables=' + enc);
      const j = await (await get(u, { headers })).json(); S.pages++;
      const d = j.data && j.data.data || {}; const top = d[Object.keys(d).find(k => !k.startsWith('$'))];
      tok = top && top.metadata && top.metadata.paginationToken || tok;
      const ents = (j.included || []).filter(e => /EntityResultViewModel/.test(e.$type));
      empty = ents.length ? 0 : empty + 1; if (!ents.length) H.emptyPages++;
      for (const e of ents) {
        const url = (e.navigationUrl || '').split('?')[0]; if (!url) continue;
        const text = clean(e.summary && e.summary.text); const id = (url.match(/:(\d{15,})/) || [])[1];
        const s = split(text);
        if (!add({ url, title: s.title || 'LinkedIn post', gist: s.gist, author: line1(e.title && e.title.text), source: /\/pulse\//.test(url) ? 'article' : 'post',
          published: id ? isoDay(Number(BigInt(id) >> 22n)) : '', saved: '', text, preview: false })) return true;
      }
      start += 10; ck({ start, tok }); await sleep(opts.delay);
    }
    return empty >= opts.maxEmpty;
  };
  C.Instagram = async () => {
    const kind = m => m.product_type === 'clips' ? 'Reel' : m.media_type === 8 ? 'Carousel' : m.media_type === 2 ? 'Video' : 'Photo';
    let max = (R.cur || {}).max || null, more = true;
    while (more && S.pages < opts.maxPages) {
      const r = await get('/api/v1/feed/saved/posts/' + (max ? '?max_id=' + encodeURIComponent(max) : ''), { headers: { 'X-IG-App-ID': '936619743392459', 'X-Requested-With': 'XMLHttpRequest' } });
      const j = await r.json(); S.pages++;
      for (const it of j.items || []) {
        const m = it.media; if (!m || !m.code) continue;
        const cap = clean(m.caption && m.caption.text); const ls = cap.split('\n').map(x => x.trim()).filter(Boolean);
        const user = (m.user || {}).username || '';
        if (!add({ url: 'https://www.instagram.com/' + (m.product_type === 'clips' ? 'reel' : 'p') + '/' + m.code + '/',
          title: line1(ls[0] || '').slice(0, 120) || 'Post by @' + user, gist: line1(ls.slice(1).join(' ') || (ls[0] || '').slice(120)).slice(0, 160),
          author: '@' + user, source: kind(m), published: m.taken_at ? isoDay(m.taken_at * 1000) : '', saved: '', text: cap, preview: false })) return true;
      }
      more = !!j.more_available && !!j.next_max_id; max = j.next_max_id; ck({ max }); await sleep(opts.delay + 300);
    }
    return !more;
  };
  C.Substack = async () => {
    let cursor = (R.cur || {}).cursor || null, more = true;
    while (more && S.pages < opts.maxPages) {
      const j = await (await get('/api/v1/reader/posts?inboxType=saved&limit=20' + (cursor ? '&cursor=' + encodeURIComponent(cursor) : ''))).json(); S.pages++;
      const posts = {}, pubs = {}; (j.posts || []).forEach(p => posts[p.id] = p); (j.publications || []).forEach(p => pubs[p.id] = p);
      for (const it of j.inboxItems || []) {
        const p = posts[it.post_id]; if (!p) continue;
        const pub = pubs[p.publication_id] || {};
        const ok = add({ url: p.canonical_url, title: line1(p.title), gist: line1(p.subtitle || p.description || '').slice(0, 110),
          author: (p.publishedBylines || []).map(b => b.name).join(', '), source: pub.name || '', published: (p.post_date || '').slice(0, 10),
          saved: (it.saved_at || '').slice(0, 10), text: '', preview: false, _id: p.id, _aud: p.audience, _wc: p.wordcount });
        if (!ok) { more = false; break; }
      }
      if (more) { more = !!j.more && !!j.cursor; cursor = j.cursor; ck({ cursor }); await sleep(400); }
    }
    return !S.stopped && S.pages < opts.maxPages;
  };
  C.Medium = async () => {
    if (!/\/list\//.test(location.pathname)) throw new Error('open your Medium reading list (medium.com/@<you>/list/reading-list) first');
    const cap = await capture((u, b) => /\/_\/graphql/.test(u) && typeof b === 'string' && /UserCatalogMainContentQuery/.test(b), () => {
      let k = 0; const t = setInterval(() => { window.scrollTo(0, document.body.scrollHeight); if (++k > 12) clearInterval(t); }, 1200);
    });
    const tmpl = JSON.parse(cap.body);
    let cur = (R.cur || {}).cur || 'offset:0';
    while (cur && S.pages < opts.maxPages) {
      const q = JSON.parse(JSON.stringify(tmpl)); const op = Array.isArray(q) ? q[0] : q;
      op.variables.pagingOptions.cursor = { id: cur };
      const j = await (await get('/_/graphql', { method: 'POST', headers: { 'content-type': 'application/json', 'apollographql-client-name': 'lite' }, body: JSON.stringify(Array.isArray(q) ? [op] : op) })).json(); S.pages++;
      const c = (Array.isArray(j) ? j[0] : j).data.catalogById.itemsConnection;
      for (const it of c.items) {
        const e = it.entity || {}; const url = (e.mediumUrl || '').split('?')[0]; if (!url) continue;
        if (!add({ url, title: line1(e.title), gist: line1(e.extendedPreviewContent && e.extendedPreviewContent.subtitle).slice(0, 160), author: line1(e.creator && e.creator.name),
          source: line1(e.collection && e.collection.name), published: isoDay(e.firstPublishedAt), saved: '', text: '', preview: false, _id: e.id })) return true;
      }
      cur = c.paging && c.paging.nextPageCursor && c.paging.nextPageCursor.id; ck({ cur }); await sleep(500);
    }
    return !cur;
  };
  // X: the site signs every list request, so instead of replaying requests this reads the page's own
  // responses while it scrolls the list (Likes or Bookmarks), until a page comes back with no posts.
  const unesc = s => String(s || '').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>');
  const noTco = s => unesc(s).replace(/\s*https:\/\/t\.co\/\w+/g, '').trim();
  const xItem = r => {
    if (r.__typename === 'TweetWithVisibilityResults') r = r.tweet;
    if (!r || r.__typename !== 'Tweet' || !r.rest_id) return null;
    const uu = (r.core && r.core.user_results && r.core.user_results.result) || {}, u = uu.core || uu.legacy || {};
    const L = r.legacy || {}, nt = r.note_tweet && r.note_tweet.note_tweet_results && r.note_tweet.note_tweet_results.result;
    let q = r.quoted_status_result && r.quoted_status_result.result; if (q && q.tweet) q = q.tweet;
    const qu = q && q.core && q.core.user_results && q.core.user_results.result || {};
    const qtext = q && q.legacy ? (q.note_tweet && q.note_tweet.note_tweet_results && q.note_tweet.note_tweet_results.result || {}).text || q.legacy.full_text || '' : '';
    const art = r.article && r.article.article_results && r.article.article_results.result;
    const ms = (L.extended_entities || {}).media || [], media = ms.map(m => m.type);
    const alts = ms.map(m => m.ext_alt_text).filter(Boolean);
    // a link card's own title and description, so a post that is only a link still says what it links to
    const bv = {}; ((r.card && r.card.legacy && r.card.legacy.binding_values) || []).forEach(v => { if (v && v.value && v.value.string_value) bv[v.key] = v.value.string_value; });
    const cardText = [bv.title, bv.description].filter(Boolean).join(': ');
    const links = ((L.entities || {}).urls || []).map(x => x.expanded_url).filter(Boolean);
    return xRecord({ id: r.rest_id, sn: u.screen_name || '', name: u.name || '', created: L.created_at || '', text: (nt && nt.text) || L.full_text || '',
      qh: (qu.core || qu.legacy || {}).screen_name || '', qtext, art: art ? { title: art.title, preview: art.preview_text } : null, media, urls: links, alts, card: cardText });
  };
  // One saved post as a library item (exposed as OMNI._xRecord so tests and imports use the same rules).
  const xRecord = t => {
    const body = noTco(t.text), lines = body.split('\n').map(x => x.trim()).filter(Boolean);
    const kind = t.art ? 'Article' : t.qtext ? 'Quote' : t.media.some(m => m === 'video' || m === 'animated_gif') ? 'Video' : t.media.length ? 'Photo' : 'Post';
    let title = t.art && t.art.title ? line1(t.art.title) : line1(lines[0] || '');
    if (title.length > 120) title = title.slice(0, title.slice(0, 120).lastIndexOf(' ') > 40 ? title.slice(0, 120).lastIndexOf(' ') : 120).replace(/[ ,.;:-]+$/, '') + '…';
    if (!title) title = (t.qtext ? 'Quote' : kind) + ' by @' + t.sn;
    const parts = [body];
    if (t.art && t.art.preview) parts.push(clean(t.art.preview));
    if (t.card) parts.push('Link: ' + clean(t.card));
    if (t.urls.length) parts.push('Links: ' + t.urls.join(' '));
    if (t.alts && t.alts.length) parts.push('Image: ' + t.alts.map(clean).join(' / '));
    if (t.qtext) parts.push('Quoting @' + t.qh + ': ' + noTco(t.qtext));
    const text = clean(parts.filter(Boolean).join('\n\n'));
    const rest = line1(lines.slice(1).join(' ') || (t.qtext ? 'Quoting @' + t.qh + ': ' + noTco(t.qtext) : '')).slice(0, 160);
    return { url: 'https://x.com/' + t.sn + '/status/' + t.id, title, gist: rest, author: t.name ? t.name + ' (@' + t.sn + ')' : '@' + t.sn,
      source: kind, published: t.created ? isoDay(Date.parse(t.created)) : '', saved: '', text, preview: false };
  };
  // Reads posts from the drawn list: each <article> with a link to its own /user/status/id.
  const xDom = async () => {
    let idle = 0;
    window.scrollTo(0, 0); await sleep(1500);      // X unmounts posts scrolled past, so start at the top
    while (idle < (opts.maxIdle || 8) && S.pages < opts.maxPages) {
      let fresh = 0;
      for (const a of document.querySelectorAll('article')) {
        const l = [...a.querySelectorAll('a[href*="/status/"]')].map(x => x.getAttribute('href')).find(h => /^\/\w+\/status\/\d+$/.test(h));
        if (!l) continue;
        const [, sn, id] = l.match(/^\/(\w+)\/status\/(\d+)$/), key = 'x:' + id;
        if (seen.has(key)) continue;
        fresh++;
        const tt = a.querySelector('[data-testid="tweetText"]'), tm = a.querySelector('time');
        const all = clean(a.innerText).split('\n').filter(x => !/^[\d.,]+[KMB]?$/.test(x) && x !== '@' + sn);
        const body = tt ? clean(tt.innerText) : all.slice(2).join('\n');
        const lines = body.split('\n').filter(Boolean);
        const it = { url: 'https://x.com/' + sn + '/status/' + id, title: line1(lines[0] || '').slice(0, 120) || 'Post by @' + sn,
          gist: line1(lines.slice(1).join(' ')).slice(0, 160), author: (all[0] && all[0] !== sn ? all[0] + ' ' : '') + '(@' + sn + ')',
          source: a.querySelector('img[src*="/media/"],video') ? 'Photo' : 'Post',
          published: tm && tm.dateTime ? tm.dateTime.slice(0, 10) : isoDay(Number(BigInt(id) >> 22n) + 1288834974657), saved: '', text: body, preview: false };
        if (!add(it)) return true;
      }
      S.pages++;
      idle = fresh ? 0 : idle + 1;
      window.scrollTo(0, document.body.scrollHeight);
      await sleep(opts.delay + 1300);
    }
    return false;   // ran out of posts to draw without reaching a known run: not proof of the list's end
  };
  C.X = async () => {
    if (!/^\/i\/(history|bookmarks)/.test(location.pathname)) throw new Error('open https://x.com/i/history/likes (Likes) or https://x.com/i/bookmarks (Bookmarks) first');
    const which = opts.xList || (/\/likes/.test(location.pathname) ? 'likes' : 'bookmarks');
    const re = which === 'likes' ? /\/graphql\/[^/]+\/Likes\?/ : /\/graphql\/[^/]+\/Bookmarks\?/;
    const got = [], of = window.fetch, oo = XMLHttpRequest.prototype.open, os = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open = function (m, u) { this.__u = String(u); return oo.apply(this, arguments); };
    XMLHttpRequest.prototype.send = function () { if (re.test(this.__u || '')) this.addEventListener('load', () => { try { got.push(JSON.parse(this.responseText)); } catch (e) {} }); return os.apply(this, arguments); };
    window.fetch = async function (i) { const r = await of.apply(this, arguments); try { if (re.test(typeof i === 'string' ? i : i.url)) r.clone().json().then(j => got.push(j), () => {}); } catch (e) {} return r; };
    try {
      // The open tab loaded its first page before the hooks went in, so open the other tab and come back.
      const tab = h => [...document.querySelectorAll('a[href="' + h + '"]')][0];
      const mine = which === 'likes' ? '/i/history/likes' : '/i/history', other = which === 'likes' ? '/i/history' : '/i/history/likes';
      if (tab(other) && tab(mine)) { tab(other).click(); await sleep(2500); tab(mine).click(); }
      else { location.assign(mine); throw new Error('opened ' + mine + '; paste this file again and start once it has loaded'); }
      let done = 0, idle = 0, end = false;
      while (!end && idle < (opts.maxIdle || 8) && S.pages < opts.maxPages) {
        await sleep(opts.delay + 1300);
        if (done === got.length) idle++; else idle = 0;
        // Since Dec 2026 X loads Likes through api.x.com/1.1/flow/timeline.json, whose answer page
        // scripts can't read (it comes back empty), so when no list answer shows up, read the posts
        // the page draws instead.
        if (!got.length && idle >= 3 && document.querySelector('article a[href*="/status/"]')) { H.dom = true; return await xDom(); }
        for (; done < got.length; done++) {
          S.pages++; let n = 0;
          const walk = o => { if (!o || typeof o !== 'object') return; if (Array.isArray(o.instructions)) { o.instructions.forEach(ins => (ins.entries || []).forEach(e => {
            if (!/^tweet-/.test(e.entryId || '')) return; n++;
            const it = xItem(e.content && e.content.itemContent && e.content.itemContent.tweet_results && e.content.itemContent.tweet_results.result);
            if (it && !add(it)) end = 'stopped';
          })); return; } Object.values(o).forEach(walk); };
          walk(got[done]);
          if (end) return true;
          if (!n) end = true;
        }
        if (!end && got.length) window.scrollTo(0, document.body.scrollHeight);   // don't scroll the drawn list away before xDom reads it
      }
      return end === true;
    } finally { window.fetch = of; XMLHttpRequest.prototype.open = oo; XMLHttpRequest.prototype.send = os; }
  };
  // Full text for articles (Medium and Substack). Only for saves that are not yet known.
  const T = {};
  T.Substack = async it => {
    const p = (await (await get('/api/v1/posts/by-id/' + it._id)).json()).post || {};
    it.text = htmlText(p.body_html); it.preview = !!(it._aud && it._aud !== 'everyone' && it.text.length < (p.wordcount || 0) * 5 * 0.6);
    if (!it.text && (p.subtitle || p.description)) { it.text = clean(p.subtitle || p.description); it.preview = true; }
  };
  T.Medium = async it => {
    const s = await (await get('/p/' + it._id + '?format=json')).text(); const v = JSON.parse(s.slice(s.indexOf('{'))).payload.value;
    const out = [];
    for (const p of v.content.bodyModel.paragraphs) {
      const t = clean(p.text); if (!t || p.type === 4 || p.type === 8) continue;
      out.push(p.type === 3 || p.type === 13 ? '## ' + t : p.type === 9 || p.type === 10 ? '• ' + t : p.type === 6 || p.type === 7 ? '> ' + t : t);
    }
    it.text = out.join('\n'); it.preview = !!v.isLockedPreviewOnly;
  };

  const go = () => {
    (async () => {
      try {
        if (!(R.cur && R.cur.listDone)) {
          const end = await C[platform]();
          S.complete = end && !S.stopped;
          ck({ listDone: true });
        }
        if (opts.text && T[platform]) {
          S.phase = 'text'; let k = 0;
          for (const it of S.items) {
            if (it.text || it.textErr || (knownSet.has(it.key) && opts.text !== 'all')) continue;
            try { await T[platform](it); S.texts++; } catch (e) { it.textErr = String(e.message || e).slice(0, 80); H.textErrors++; }
            if (++k % 10 === 0) ck({ listDone: true });
            await sleep(300);
          }
        }
      } catch (e) { S.err = String(e.message || e).slice(0, 200); }
      S.items.forEach(it => { delete it._id; delete it._aud; delete it._wc; });
      S.phase = 'done'; S.done = true; ck({ listDone: true, done: true });
    })();
  };

  window.OMNI = {
    platform,
    _xRecord: t => xRecord(Object.assign({ text: '', qtext: '', qh: '', art: null, media: [], urls: [], created: '', name: '' }, t)),
    start(o) {
      if (!platform) throw new Error('open LinkedIn, Instagram, Medium, Substack or X first');
      if (S.phase === 'list' || S.phase === 'text') return 'already running';
      opts = Object.assign(opts, o || {}); knownSet = new Set(opts.known || []); run = 0; seen = new Set(); R = {}; Object.assign(H, { retries: 0, emptyPages: 0, signedOut: false, textErrors: 0 });
      Object.assign(S, { mode: opts.mode, phase: 'list', pages: 0, n: 0, known: 0, texts: 0, err: null, done: false, complete: false, stopped: false, items: [], startedAt: new Date().toISOString() });
      go();
      return 'started ' + platform;
    },
    // Go on from the last checkpoint on this site (after a reload, or after you open the saved list again).
    resume() {
      if (S.phase === 'list' || S.phase === 'text') return 'already running';
      let c; try { c = JSON.parse(localStorage.getItem(CKEY) || 'null'); } catch (e) { c = null; }
      if (!c || c.platform !== platform) return 'no checkpoint for ' + (platform || 'this site');
      opts = Object.assign(opts, c.opts || {}); knownSet = new Set(c.known || []); run = 0; R = { cur: c.cur };
      Object.assign(S, c.S, { items: c.items || [], err: null });
      seen = new Set(S.items.map(it => it.key)); S.n = S.items.length;
      if (c.cur && c.cur.done) { S.phase = 'done'; S.done = true; return 'already finished; ' + S.n + ' saves restored'; }
      S.phase = 'list'; S.done = false; go();
      return 'resumed ' + platform + ' at ' + S.n + ' saves, page ' + S.pages;
    },
    checkpoint() { try { const c = JSON.parse(localStorage.getItem(CKEY) || 'null'); return c && { platform: c.platform, at: c.at, saves: (c.items || []).length, pages: c.S && c.S.pages, cur: c.cur }; } catch (e) { return null; } },
    clear() { try { localStorage.removeItem(CKEY); } catch (e) {} return 'cleared'; },
    status() { const { items, ...s } = S; s.newItems = items.filter(i => !knownSet.has(i.key)).length; s.health = Object.assign({}, H); return s; },
    health() { return Object.assign({}, H, { pages: S.pages, read: S.n, stopped: S.stopped, err: S.err }); },
    result() { return { platform, mode: S.mode, complete: S.complete, collectedAt: new Date().toISOString(), health: this.health(), items: S.items }; },
    download() {
      const b = new Blob([JSON.stringify(this.result())], { type: 'application/json' });
      const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = 'omnisave-' + platform.toLowerCase() + '-' + new Date().toISOString().slice(0, 10) + '.json';
      document.body.appendChild(a); a.click(); a.remove(); return a.download;
    },
    // Parts of about `max` characters: a header line, then one JSON item per line.
    // slim: a save you already have goes as its key and link only, which is all merge.py needs to count it.
    parts(max, slim) {
      max = max || 55000; const ps = []; let cur = [], len = 0;
      const keep = it => opts.text === false ? false : opts.text === 'all' || !knownSet.has(it.key);
      for (const it of S.items) {
        const o = slim && knownSet.has(it.key) ? { key: it.key, url: it.url } : keep(it) ? it : Object.assign({}, it, { text: '' });
        const l = JSON.stringify(o); if (len + l.length > max && cur.length) { ps.push(cur); cur = []; len = 0; } cur.push(l); len += l.length + 1;
      }
      if (cur.length || !ps.length) ps.push(cur); this._parts = ps; return ps.length;
    },
    block(i) {
      if (!this._parts) this.parts(); const id = platform.slice(0, 2).toUpperCase() + i;
      const head = JSON.stringify({ platform, mode: S.mode, complete: S.complete, part: i, of: this._parts.length, collectedAt: new Date().toISOString(), health: this.health() });
      return 'OSBEGIN ' + id + '\n' + head + '\n' + this._parts[i].join('\n') + '\nOSEND ' + id;
    },
    show(i) {
      const pre = document.createElement('pre'); pre.textContent = this.block(i);
      document.body.innerHTML = ''; document.body.appendChild(pre); return pre.textContent.length;
    },
    // For an agent: one call returns the result as text, so nothing is read off the page.
    async wait(sec, max) {
      const end = Date.now() + (sec || 40) * 1000;
      while (!S.done && Date.now() < end) await sleep(500);
      if (!S.done) return 'OSPENDING ' + JSON.stringify({ phase: S.phase, pages: S.pages, read: S.n, texts: S.texts }) + ' (call await OMNI.wait(40) again)';
      return this.parts(max || 30000, true) > 1 ? this.block(0) + '\n' + this._parts.length + ' parts: OMNI.cpart(1) and on' : this.block(0);
    },
    cpart(i) { return this.block(i); }
  };
  return 'OmniSave collector ready for ' + (platform || 'no supported site');
})();
