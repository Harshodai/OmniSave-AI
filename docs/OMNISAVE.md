# OmniSave AI web library

`apps/omnisave-web/` is a single static page: one searchable library of saved posts from LinkedIn, Medium, Substack and Instagram, and liked posts from X, with an "Ask your library" box on top. It needs no server and no build step. It loads `library.json` from the same folder.

## Build the data

The saves are personal, so they are never committed (`data/omnisave/` and `apps/omnisave-web/library.json` are in `.gitignore`). Put five files here:

```
data/omnisave/platforms/linkedin.json
data/omnisave/platforms/medium.json
data/omnisave/platforms/substack.json
data/omnisave/platforms/instagram.json
data/omnisave/platforms/x.json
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

It joins the five lists by link, drops empty rows, tags each save with a topic by keyword rules (first match wins, so topics can be wrong), and writes `data/omnisave/library.json`, `data/omnisave/library.csv` and `apps/omnisave-web/library.json`. Set `OMNISAVE_DATA` to read the platform files from somewhere else.

## View it

```bash
cd apps/omnisave-web && python3 -m http.server 8000
# open http://localhost:8000
```

Served this way, everything works except Claude's written answer: the Ask box shows the closest passages instead. The full page, with Claude answers, dictation and a Claude voice, runs as a Claude artifact, where the page declares the `sample`, `dictation`, `tts`, `db` and `user` capabilities (`db` and `user` keep the private Thoughts history).

## Look and motion

The page is laid out as a reading room. At the top, a shelf row per platform draws one thin spine per save at true count, oldest on the left, so the four rows show at a glance how much is on each platform. The spines grow in on load, the ones that match a search or filter stay bright while the rest fade, and the saves an answer cites are drawn full height in ink. Tapping a shelf filters to that platform. Under it, the Ask desk is a full-width mint band with one box, the mic and the answers. Then the Thoughts history, a sticky search bar with topics, and the card grid.

Type is Space Grotesk for titles and figures and Inter for text. Light and dark follow the viewer's theme (`light-dark()` tokens, plus `data-theme`). Motion uses transform and opacity only: staggered card and source-card entrances, a live waveform while the mic listens (faster while words arrive), a streaming caret on answers and a small press on every button. All motion is off under `prefers-reduced-motion`. The grid pages 60 cards at a time, loading more as you scroll.

## Ask your library

It works like Perplexity, over your own saves:

1. **Retrieve.** Every saved article and post is split into passages of about 1,300 characters (a new passage starts at a heading), each tied to the paragraphs it covers in the reader. Two rankings run in the browser over those passages and are merged by reciprocal rank fusion:
   - **Keywords (BM25)** over the passage text, the save's title (counted twice), heading, author and topic. Text is NFKC-normalised (LinkedIn's bold Unicode letters match), stop words are dropped, words are lightly stemmed, and a small synonym table widens the query (rag to retrieval, eval to evaluation, spark to pyspark, and so on). Claude first rewrites the question into four keyword searches, whose results join the fusion.
   - **Meaning (LSA).** `semantic.json` beside the page is a word map learned from your own library (see [Search by meaning](#search-by-meaning)), so "splitting a database" also finds passages about sharding and partitioning.
   At most two passages per save go to Claude, 22 for a quick answer and 30 for a research brief or interview prep.
2. **Sources first.** A strip of numbered source cards appears above the answer straight away. Each card opens the post in the reader, inside the page.
3. **Answer.** Claude (through the artifact `sample` capability, on the viewer's own account, after their consent) answers only from the numbered saves and cites them inline as `[1][2]`. The answer streams in. The call is one user turn (instructions, the last three exchanges, the question and the numbered saves) with `cache: false`, a signal and `onText`, and no other options: an earlier version passed `tools: undefined` and a scripted assistant turn, which the viewer can reject as a malformed request.
4. **Citations.** Each `[n]` is a button that scrolls to and highlights source card n. Cited sources move to the front of the strip; "+N more" shows the rest.
5. **Related.** Three follow-up questions appear under the answer. Citation numbers stay fixed across a thread, the last four exchanges go back with each new question, and the previous question also feeds retrieval. "New thread" starts over.
6. **Actions.** Copy answer (with its sources and links), Listen, and "Show these N in the library", which filters the card grid to those saves.
7. **Errors and fallback.** Every failure shows the closest saves and a plain message for its error code. A dropped connection or a malformed request offers **Try again**. If the viewer hasn't allowed Claude for the page (`not_granted`), an **Open permissions** button opens the page's Permissions panel. In a view with no `sample` at all (for example the Claude phone apps), the page says so and points to Chrome or the desktop app. The page never retries by itself.

Claude sees only the chosen passages, with each save's title, author, platform and date, never the whole library.

## One box

There are no mode tabs. Each message is routed in the browser before anything goes to Claude:

- **Library requests run locally, with no Claude call**, when the message is short and reads like one: "show unread", "duplicates", "what's new", "in progress", "with notes", "show my Substack saves", "find saves about iceberg", "show everything". They set the same filters as the buttons, say what they did in the thread, and scroll to the list. "Sort the other saves" starts the Sort-with-Claude tool and "brief me on <topic>" writes the topic brief, when the topic matches one of the library's topics.
- **This week's digest** ("this week's digest", "what did I save this week") answers from one passage of each save new this week (new since the last visit, or dated in the last 7 days; the 25 newest when nothing is that recent), with no search step.
- **Kinds of answer.** Clear wording picks the kind straight away: interview, prep me, quiz me go to interview prep; research, compare, vs, pros and cons, overview go to a research brief; long typed text, about 25 words or more by voice, or openings like "I keep" or "help me decide" go to think it through. Anything else is sent with Claude's keyword rewrite, which also names the kind (ask, research, interview or think), so one quick call does both.
- The chosen kind shows as a tag on the answer, and **Answer as** under it redoes the same words as any other kind.

## Up next: reading and finishing saves

Above the Ask box, **Up next** is a queue of the saves most worth your time today, and a count of how many are left to clear.

- **Order.** Mixed (default) favours saves you have started, new saves, recent ones, topics you have been asking about, and saves whose TL;DR says "worth reading", and avoids putting two from the same platform next to each other. Quick wins puts short posts first, Deep reads puts articles first, Newest sorts by date. Duplicates show once.
- **Clearing.** Each row has Done, Later (back in a week) and Archive, with Undo. A save also counts as done once you read 90% of it. The progress bar, today's count against a daily goal (5, 10 or 20), a streak and an estimate of how long the backlog will take sit above the list. **Tidy N duplicates** clears the extra copies of a save, keeping the one with the most text or progress.
- **TL;DR.** "Summarize these" writes a two-line TL;DR, three points and a verdict (worth reading, skim it, can skip) for the visible queue in one Claude call; the reader writes one for a single post on its TL;DR button, and on its own when opened from the queue once Claude is allowed. TL;DRs are stored in the viewer's private space (`data/users/<id>/sums/s`), apart from Thoughts.
- **Read in order** opens the reader on the first save and moves through the queue; **Done, next** (or D) clears the save and opens the next.
- **Listen hands-free** reads each save aloud (title, author, TL;DR, then the text, with the paragraph being read highlighted), marks it done when it finishes and goes on to the next.

## Ask by platform or time

Any question can be narrowed in words: "on LinkedIn", "from my Substack saves", "my X likes", and "past year", "last 3 months", "this week", "last month", "in 2025", "since March". The answer says "Only searched: LinkedIn · past year", searches only those saves, and tells Claude so. Short platform names (x, ig) count only after "on", so "migrating from x to kafka" is not narrowed. **Save as file** under an answer downloads it as Markdown with its sources.

## Deep read: whole posts, and why each one matters

Search still picks the passages, but every answer (except the digest) also sends Claude the best-matching saves whole: 6 for a quick answer or think it through, 7 for interview prep, 8 for a research brief. A post or article up to 6,000 characters goes in complete; a longer article goes in as the passages search found, their neighbours and its opening, with gaps marked. All of it stays under about 40,000 characters, and passages from those saves are shortened in the list so nothing is sent twice. Only saves with stored text count (Substack and Medium articles, LinkedIn posts, Instagram captions, X posts); a save with only an excerpt stays a passage.

Claude ends the answer with a SOURCES block: for each save it relied on, most useful first, whether it is core or background, why it matters for the question, and a short quote copied from the save. The page shows these under the answer as **Why these saves** (Most useful, then Also relevant). A quote is shown only when it is really in the stored text of that save (the whole quote, or its first and last eight words), so a made-up quote is dropped and only the reason stays. Tapping a title opens the reader at the passage holding the quote. Thoughts keep each source's reason and quote.


## Thinking out loud and Thoughts

Talk or type freely into the same box. The mic sends after a pause: 1.8 seconds while what you've said is short, 3 seconds once it runs past a dozen words, so a long thought isn't cut off mid-sentence (it stops after 12 seconds if nothing is heard). Tapping the mic again stops without sending. A long spoken or typed message goes the think-it-through route: Claude first works out what you want, one of answer, connections, summary, plan or reflection, shows it as a line ("Plan: You want to pick a first AI agent project"), then answers in that shape from your saves with the same numbered citations.

Every finished answer is kept in **Thoughts**: what you asked or said, its kind or intent, Claude's answer and the cited sources with links. In a Claude artifact it is stored with the `db` capability in the viewer's private space (`data/users/<viewer id>`), which only that viewer can read, not even the artifact's owner. Served as a plain page it is kept in the browser's localStorage. Each one can be opened, asked again, or deleted (two taps).

## Voice

- **Mic.** Tap the mic and speak; the words appear in the box as you talk, and the question is sent when you pause (about 1.6 seconds of silence). Tap the mic again to stop without sending. In a Claude artifact it uses Claude's `dictation` capability, started straight from the tap with no language forced (an earlier version asked for `en-IN`, which some views reject). `dictation` is only offered in a Chromium browser tab and the Claude desktop app's main window; Safari, Firefox and the Claude phone apps don't get it. The browser's own speech recognition is used only when the page is not inside a frame, because the artifact frame blocks the microphone. Everywhere else, tapping the mic puts the cursor in the box and tells you to use the keyboard's own dictation: the mic key on a phone keyboard, Fn twice on a Mac, Windows + H on Windows.
- **Reader voice commands.** In the reader, tap the mic (or press Space or V) and say one command: "next", "back", "done", "later", "archive", "summarize", "read it" or "listen", "stop", "read them all", "close", "note …" (saves a spoken note on the post), or "ask …" (sends a question to the Ask box). Each command needs its own tap or key press, and the mic can't listen while the page is reading aloud. Keys without voice: D done, L later, A archive, R listen, T TL;DR, arrows to move.
- **Where voice works.** Mic and read-aloud: desktop Chrome and the Claude desktop app, after you allow them once. iPhone and the Claude phone apps: no mic in the page (the reader's mic hides itself); use the keyboard's dictation key in the Ask box instead.
- **Read aloud.** "Read answers aloud" reads each answer when it finishes, and every answer has a Listen button. In a Claude artifact it uses the `tts` capability (a Claude voice); elsewhere the browser's own voice. Citation numbers and markdown marks are dropped before reading. If the viewer turns reading aloud off for the page, the control hides and the page never switches to the browser voice instead.

## Reader

Tapping a card's title, or a source card under an answer, opens the post in a reader panel on the page instead of sending you to the site. It shows the platform, title, author, date and topic, then the text: the full article where `fulltext.json` has it, otherwise the text as the saved list showed it (LinkedIn and Instagram keep the first lines of the post; Substack and Medium keep a summary). **Open original** stays as a secondary button. Prev and Next (or the arrow keys) move through the list the post was opened from, Esc closes, and focus is kept inside the panel.

- **Highlights.** Select text in the reader and tap Highlight. Highlights are marked in the text and listed under it, each with Remove.
- **Notes.** A notes box under each post saves as you type.
- **Reading progress.** Scrolling records how far you got; past 90%, or after a few seconds on a post that fits on one screen, it counts as read. Mark as read and Mark as unread set it by hand. Cards show an unread dot, a progress bar while in progress, and a Note tag.

`fulltext.json` sits beside the page and maps each save's key (an FNV-1a hash of its link, base 36) to its plain text. It is collected during a sync in Chrome, is personal data, and is never committed (see `.gitignore`).

## Automations on the page

- **New since last visit.** The page remembers which saves it has seen. Saves that arrive with a sync are marked New, counted in the header, and kept under the New view until the next sync or **Clear New**.
- **Views.** All, New, Unread, In progress, With notes and Duplicates (same link, or the same title of 24 characters or more), with live counts.
- **Sort with Claude.** One tap sorts the saves filed under Other into the existing topics, 60 at a time with Claude's quick tier. Sorting can be stopped; it never runs on its own.
- **Topic brief.** With a topic chosen, **Brief me** writes a short brief from its 40 newest saves, with numbered citations that open the reader, and keeps it until you refresh it.
- **Sync now.** Explains that new saves come in from the daily 8:55 AM message in the OmniSave chat, since reading the five sites needs Chrome on the Mac.

Reading state (read and progress, New, notes and highlights, sorted topics, briefs) is stored with the `db` capability in the viewer's private space (`data/users/<viewer id>`), one document per kind (`st_reads`, `st_seen`, `st_tags`, `n_<key>`, `dg_<topic>`), with one write at a time per document. Served as a plain page, it is kept in the browser's localStorage under `os:`.

## How the saves were collected (Dec 3 to 5, 2026)

All five lists were read from Chrome on a Mac, already signed in to each site, using the Claude in Chrome extension. Each list was read through the same web requests the site's own page makes when you scroll your saved items, from inside the signed-in tab. Nothing was posted, changed or unsaved on any site. No password, cookie or token was copied out of the browser or stored anywhere.

| Platform | Where | How the list was read | Where it ended |
|----------|-------|------------------------|----------------|
| LinkedIn | My items > Saved posts | The saved-posts search request the page uses, paged with its own pagination token. The page's "Show more results" button stopped at 355, but the request kept going. | Three empty pages in a row after about 2,700 entries (2,318 distinct posts). A later pass through the full saved list found 726 older ones, for 3,044 in all, back to September 2022. LinkedIn shows no total. Each post's date comes from its activity id, which encodes when it went up. |
| Medium | Your lists > Reading list | The reading-list request the page uses, paged by offset. | Medium reports 307 entries, but only 242 distinct stories: some stories appear more than once, and one entry was empty or removed. |
| Substack | Reader > Saved | The reader's saved-posts request, paged with its cursor. | Site reported no more pages at 984. |
| Instagram | Profile > Saved > All posts | The saved-posts feed request the web app uses, paged with `max_id`. | Site reported no more items at 1,389. Instagram shows no total. |
| X | x.com/i/history/likes (Likes) | The Likes request the page makes as you scroll, read from the page's own responses (X signs each request, so `collect.js` listens instead of calling it). | An empty page at 210 likes, on Dec 5. Bookmarks (x.com/i/bookmarks, which now opens the Bookmarks tab of /i/history) were empty on this account, so Likes stand in for saves. X shows no liked date, so `saved` is empty and `published` is the day the post went up. Long posts, quoted posts and link targets are kept in the text; t.co links are removed. |

Rows were joined by link, so each post appears once.

### Fields

- `title`: the post's title, or its first line when it has none (LinkedIn, Instagram, X).
- `gist`: the next ~160 characters of the post, or its subtitle.
- `author`: who posted it. `source`: the publication, Substack name or post type (Reel, Carousel).
- `published` / `saved`: see the table in the main README for what each platform gives.
- `topic`: assigned later by `tools/omnisave/combine.py`.

### Running it again: the sync

New saves are added by a sync, run by hand or by an agent in a browser that is signed in to the five sites (it can't run unattended: it needs the signed-in tab).

1. Print the newest keys you already have, so a sync can stop early:
   ```bash
   OMNISAVE_DATA=data/omnisave python3 tools/omnisave/sync/merge.py known --top 60 > known.json
   ```
2. On each site's saved list (LinkedIn My items > Saved posts, any instagram.com page, substack.com/inbox/saved, Medium's reading list, x.com/i/history/likes or x.com/i/bookmarks), paste `tools/omnisave/sync/collect.js` into the console, then:
   ```js
   OMNI.start({mode: "new", known: <that site's list from known.json>})  // stops after 12 saves in a row you already have
   OMNI.status()      // pages, items, phase, done
   OMNI.download()    // saves omnisave-<site>-<date>.json
   ```
   `mode: "full"` reads the whole list (use it to fill fields such as authors on old saves, or to count saves you removed on the site). `text: false` skips fetching article text. An agent that can't download files can call `OMNI.parts()` and `OMNI.show(i)` to print the result in parts between `OSBEGIN` and `OSEND` lines and save the page text instead.
3. Merge and rebuild:
   ```bash
   OMNISAVE_DATA=data/omnisave python3 tools/omnisave/sync/merge.py add omnisave-*.json --out apps/omnisave-web
   python3 tools/omnisave/semantic.py --data data/omnisave --out apps/omnisave-web   # refresh the word map
   ```

For an agent, `tools/omnisave/sync/run.py` does the same in fewer, smaller steps (see [SYNC_RUNBOOK.md](SYNC_RUNBOOK.md)): `run.py snippets` writes one small collector per site (only that site's reader, about 10 KB, with the newest known keys built in) that ends with `await OMNI.wait(40)`, so running it returns the result as text in the same call; `run.py ingest` finds those results in the session transcript, runs `merge.py add`, refreshes the page files, rebuilds search by meaning only when there are new saves, and lists only the page files that changed since the last publish (`run.py published` records them). It prints a few lines, never the data.

`merge.py` keeps one save per dedupe key (LinkedIn activity id, Instagram shortcode, X post id, Medium story id, otherwise host and path), puts new saves on top of their platform file, only fills fields that are empty, adds text when it's missing or longer, records the day each new save first arrived in `firstseen.json` (the weekly digest reads it), and never deletes anything: saves you removed on the site are only counted in a full run. Files are written atomically. A sync reads each site through the requests its own page makes; those can change without notice, and `collect.js` then reports an error instead of guessing.

On X, open x.com/i/history/likes (or x.com/i/bookmarks) before `OMNI.start()`; pass `xList: "likes"` or `"bookmarks"` to pick one when the address doesn't say. `collect.js` hooks the page's own Likes or Bookmarks request, switches tabs once so the first page loads again, then scrolls until X returns an empty page. Its hooks are removed when it stops.

When a source joins with old saves, merge with `--backfill` so they don't all show up as new in the next weekly digest: `merge.py add omnisave-x-*.json --backfill --out apps/omnisave-web`.

LinkedIn sometimes answers a saved-posts page with no entries in the middle of the list, more often after a lot of reading in one sitting. `collect.js` treats eight empty pages in a row as the end (`maxEmpty`). If many pages come back empty, stop and run the full read another day: on 4 December a second full read in one afternoon got half its pages back empty and was stopped at 1,323 saves.

## Search by meaning

`tools/omnisave/semantic.py` builds `semantic.json`: TF-IDF over every passage, then a 256-dimension truncated SVD (latent semantic analysis), with each word's vector weighted by the square root of each dimension's strength and stored as int8 with a per-word scale (about 5 MB for 15,000 words). The page folds each passage, and each question, into the same space as the idf-weighted sum of its words' vectors, and ranks passages by cosine similarity, damped for very short passages so one-line captions don't win on a single word. No model, server or network call is needed at question time, and new saves are covered without a rebuild as long as their words are in the map; rebuild it after a big sync. It needs `numpy`, `scipy` and `scikit-learn` (`pip install scikit-learn`). The tokenizer in `semantic.py` must match `toks()` in the page. If `semantic.json` is missing, Ask uses keywords alone.

It is a word map learned from your library, not a language model: it is good at "same topic, other words" (memory for agents, sharding, hallucination and guardrails) and weak where the library has little on a subject.

## Weekly digest

`tools/omnisave/digest.py` writes `digest-<date>.md` from the data files alone (standard library only, no browser or network): the week's count by platform, topics, the authors saved most, and every save of the week, numbered, grouped by topic, with its link and a short excerpt. A save counts when the sync first saw it that week (`firstseen.json`) or, for Substack, when it was saved.

```bash
python3 tools/omnisave/digest.py --data data/omnisave            # last 7 days, into data/omnisave/digests/
python3 tools/omnisave/digest.py --data data/omnisave --days 14 --today 2026-12-04
```

A scheduled agent can run it and write a short summary that cites saves by their numbers. Until a sync has run, only Substack saves carry a date, so early digests are short.

## Tests

```bash
python3 -m unittest discover -s tests -p "test_omnisave_*.py" -v
node --check tools/omnisave/sync/collect.js
```

`.github/workflows/tests.yml` runs these on every pull request and push to main, and also checks that the page's script parses. The tests use made-up saves only.
