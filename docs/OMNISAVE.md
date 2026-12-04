# OmniSave AI web library

`apps/omnisave-web/` is a single static page: one searchable library of saved posts from LinkedIn, Medium, Substack and Instagram, with an "Ask your library" box on top. It needs no server and no build step. It loads `library.json` from the same folder.

## Build the data

The saves are personal, so they are never committed (`data/omnisave/` and `apps/omnisave-web/library.json` are in `.gitignore`). Put four files here:

```
data/omnisave/platforms/linkedin.json
data/omnisave/platforms/medium.json
data/omnisave/platforms/substack.json
data/omnisave/platforms/instagram.json
```

Each is a JSON array of objects with these fields (strings, empty when unknown):

```json
{"platform": "Medium", "title": "...", "gist": "...", "author": "...", "source": "...",
 "url": "https://...", "published": "2026-11-30", "saved": ""}
```

`published` and `saved` are `YYYY-MM-DD`, or a relative age such as `3mo` (LinkedIn). Then run, from the repo root:

```bash
python3 tools/omnisave/combine.py apps/omnisave-web
```

It joins the four lists by link, drops empty rows, tags each save with a topic by keyword rules (first match wins, so topics can be wrong), and writes `data/omnisave/library.json`, `data/omnisave/library.csv` and `apps/omnisave-web/library.json`. Set `OMNISAVE_DATA` to read the platform files from somewhere else.

## View it

```bash
cd apps/omnisave-web && python3 -m http.server 8000
# open http://localhost:8000
```

Served this way, everything works except Claude's written answer: the Ask box shows the closest saves instead. The full page, with Claude answers, dictation and a Claude voice, runs as a Claude artifact, where the page declares the `sample`, `dictation` and `tts` capabilities.

## Ask your library

It works like Perplexity, over your own saves:

1. **Retrieve.** A BM25 keyword index is built in the browser over title (counted twice), excerpt, author, source, topic and platform. Text is NFKC-normalised (LinkedIn's bold Unicode letters match), stop words are dropped, words are lightly stemmed, and a small synonym table widens the query (rag to retrieval, eval to evaluation, spark to pyspark, and so on). Saves that cover more of the question's words get a boost, and near-duplicate titles are removed. The top 30 go to Claude.
2. **Sources first.** A strip of numbered source cards appears above the answer straight away. Each card opens the original post.
3. **Answer.** Claude (through the artifact `sample` capability, on the viewer's own account, after their consent) answers only from the numbered saves and cites them inline as `[1][2]`. The answer streams in. Where the viewer's app supports page tools, Claude may call `search_library` up to twice with its own wording.
4. **Citations.** Each `[n]` is a button that scrolls to and highlights source card n. Cited sources move to the front of the strip; "+N more" shows the rest.
5. **Related.** Three follow-up questions appear under the answer. Citation numbers stay fixed across a thread, the last four exchanges go back with each new question, and the previous question also feeds retrieval. "New thread" starts over.
6. **Actions.** Copy answer (with its sources and links), Listen, and "Show these N in the library", which filters the card grid to those saves.
7. **Fallback.** If Claude isn't available or allowed, the page still shows the closest saves.

Claude only sees each save's first line and a short excerpt, not the full post.

## Voice

- **Mic.** Tap the mic and speak; the words appear in the box as you talk, and the question is sent when you pause (about 1.6 seconds of silence). Tap the mic again to stop without sending. In a Claude artifact it uses Claude's `dictation` capability, asking for Indian English (`en-IN`) first and falling back to English if that isn't offered. Elsewhere it uses the browser's speech recognition (`en-IN`), which Chrome and Edge support. Where neither exists, the page says so and you type instead. Only the text is used.
- **Read aloud.** "Read answers aloud" reads each answer when it finishes, and every answer has a Listen button. In a Claude artifact it uses the `tts` capability (a Claude voice); elsewhere the browser's own voice. Citation numbers and markdown marks are dropped before reading. If the viewer turns reading aloud off for the page, the control hides and the page never switches to the browser voice instead.

## How the saves were collected (Dec 3 to 4, 2026)

All four lists were read from Chrome on my Mac, already signed in to each site, using the Claude in Chrome extension. Each list was read through the same web requests the site's own page makes when you scroll your saved items, from inside the signed-in tab. Nothing was posted, changed or unsaved on any site. No password, cookie or token was copied out of the browser or stored anywhere.

| Platform | Where | How the list was read | Where it ended |
|----------|-------|------------------------|----------------|
| LinkedIn | My items > Saved posts | The saved-posts search request the page uses, paged with its own pagination token. The page's "Show more results" button stops early, but the request keeps going. | Three empty pages in a row can come before the true end, so a later pass through the full saved list may find older saves. LinkedIn shows no total. |
| Medium | Your lists > Reading list | The reading-list request the page uses, paged by offset. | Medium's entry count can be higher than the number of distinct stories: some stories appear more than once, and removed stories leave empty entries. |
| Substack | Reader > Saved | The reader's saved-posts request, paged with its cursor. | Stops when the site reports no more pages. |
| Instagram | Profile > Saved > All posts | The saved-posts feed request the web app uses, paged with `max_id`. | Stops when the site reports no more items. Instagram shows no total. |

Rows were joined by link, so each post appears once.

### Fields

- `title`: the post's title, or its first line when it has none (LinkedIn, Instagram).
- `gist`: the next ~160 characters of the post, or its subtitle.
- `author`: who posted it. `source`: the publication, Substack name or post type (Reel, Carousel).
- `published` / `saved`: see the table in the main README for what each platform gives.
- `topic`: assigned later by `tools/omnisave/combine.py`.

### Running it again

The collection depends on being signed in and on each site's private web requests, which can change without notice. It can't run unattended. Re-run it by hand in a signed-in browser, then rebuild with `tools/omnisave/combine.py`.
