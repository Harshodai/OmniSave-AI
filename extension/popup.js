// OmniSave collector popup: runs collect.js in the open tab (the page's own context, so it reads your
// saved list with the site's own requests) and downloads the result as omnisave-<site>-<date>.json.
const SITES = [
  { name: 'LinkedIn', host: /(^|\.)linkedin\.com$/, url: 'https://www.linkedin.com/my-items/saved-posts/', what: 'saved posts' },
  { name: 'Medium', host: /(^|\.)medium\.com$/, url: 'https://medium.com/me/list/reading-list', what: 'reading list (open the list itself)' },
  { name: 'Substack', host: /(^|\.)substack\.com$/, url: 'https://substack.com/inbox/saved', what: 'saved posts' },
  { name: 'Instagram', host: /(^|\.)instagram\.com$/, url: 'https://www.instagram.com/', what: 'saved posts' },
  { name: 'X', host: /(^|\.)(x|twitter)\.com$/, url: 'https://x.com/i/bookmarks', what: 'bookmarks, or likes on your Likes page' },
];
const $ = id => document.getElementById(id);
let tab, site, timer;

function inPage(func, args = []) {
  return chrome.scripting.executeScript({ target: { tabId: tab.id }, world: 'MAIN', func, args })
    .then(r => r && r[0] ? r[0].result : undefined);
}

// Runs in the page. Starts the collector and, when it finishes, downloads the file and remembers the
// newest keys (in this site's own storage) so the next "new saves" run can stop early.
function startInPage(mode) {
  const KEY = 'omnisave-known';
  let known = [];
  try { known = JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (e) { known = []; }
  if (mode === 'new' && !known.length) mode = 'full';
  const opts = { mode, known };
  if (OMNI.platform === 'X') opts.xList = /\/likes/.test(location.pathname) ? 'likes' : 'bookmarks';
  const r = OMNI.start(opts);
  if (r === 'already running') return r;
  (async () => {
    while (!OMNI.status().done) await new Promise(res => setTimeout(res, 1000));
    const res = OMNI.result();
    if (res.items.length) {
      OMNI.download();
      const keys = [...new Set(res.items.map(i => i.key).concat(known))].slice(0, 300);
      try { localStorage.setItem(KEY, JSON.stringify(keys)); } catch (e) {}
    }
    window.__omnisaveDone = { at: Date.now(), n: res.items.length, err: OMNI.status().err };
    OMNI.clear();
  })();
  return 'started ' + mode;
}

function statusInPage() {
  if (!window.OMNI) return null;
  const s = OMNI.status();
  return { phase: s.phase, pages: s.pages, read: s.n, fresh: s.newItems, texts: s.texts, done: s.done, err: s.err,
           signedOut: s.health && s.health.signedOut, saved: window.__omnisaveDone || null, mode: s.mode };
}

async function ensureCollector() {
  const has = await inPage(() => !!window.OMNI);
  if (!has) await chrome.scripting.executeScript({ target: { tabId: tab.id }, world: 'MAIN', files: ['collect.js'] });
}

function show(s) {
  const st = $('status'), bar = document.querySelector('.bar');
  if (!s || !s.phase || s.phase === 'idle') { st.textContent = ''; bar.hidden = true; return; }
  const busy = s.phase === 'list' || s.phase === 'text';
  $('new').disabled = $('full').disabled = busy;
  bar.hidden = !busy;
  if (busy) {
    bar.firstElementChild.style.width = Math.min(95, 10 + s.pages * 6) + '%';
    st.textContent = s.phase === 'list'
      ? `Reading page ${s.pages}: ${s.read} saves, ${s.fresh} new. You can close this; keep the tab open.`
      : `Fetching text: ${s.texts} done.`;
  } else if (s.signedOut) {
    st.textContent = 'You look signed out. Sign in on this tab and try again.';
  } else if (s.err) {
    st.textContent = 'Stopped early: ' + s.err;
  } else if (s.saved) {
    st.textContent = s.saved.n
      ? `Done: ${s.saved.n} saves (${s.fresh} new) downloaded. Run "omnisave import" next.`
      : 'Done: nothing read. Is this your saved list?';
  }
}

async function poll() {
  try { show(await inPage(statusInPage)); } catch (e) { /* tab navigated away */ }
}

async function go(mode) {
  $('new').disabled = $('full').disabled = true;
  $('status').textContent = 'Starting…';
  try {
    await ensureCollector();
    await inPage(startInPage, [mode]);
  } catch (e) {
    $('status').textContent = 'Could not start here: ' + (e.message || e);
    $('new').disabled = $('full').disabled = false;
    return;
  }
  clearInterval(timer);
  timer = setInterval(poll, 1000);
  poll();
}

(async () => {
  [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  let host = '';
  try { host = new URL(tab.url).hostname; } catch (e) { /* chrome:// pages */ }
  site = SITES.find(s => s.host.test(host));
  if (!site) {
    $('away').hidden = false;
    $('links').innerHTML = '';
    for (const s of SITES) {
      const li = document.createElement('li'), a = document.createElement('a');
      a.href = s.url; a.textContent = `${s.name}: ${s.what}`;
      a.addEventListener('click', ev => { ev.preventDefault(); chrome.tabs.update(tab.id, { url: s.url }); window.close(); });
      li.append(a); $('links').append(li);
    }
    return;
  }
  $('here').hidden = false;
  $('site').textContent = site.name;
  $('what').textContent = site.what;
  $('new').onclick = () => go('new');
  $('full').onclick = () => go('full');
  try {
    const s = await inPage(statusInPage);
    if (s) { show(s); if (s.phase === 'list' || s.phase === 'text') timer = setInterval(poll, 1000); }
  } catch (e) { /* not injectable yet */ }
})();
