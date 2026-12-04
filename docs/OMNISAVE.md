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

Served this way, everything works except Claude's written answer: the Ask box shows the closest saves instead. The full page, with Claude answers, dictation and a Claude voice, runs as a Claude artifact, where the page declares the `sample`, `dictation`, `tts`, `db` and `user` capabilities (`db` and `user` keep the private Thoughts history).

## Look and motion

The page is laid out as a reading room. At the top, a shelf row per platform draws one thin spine per save at true count, oldest on the left, so the four rows show at a glance how much is on each platform. The spines grow in on load, the ones that match a search or filter stay bright while the rest fade, and the saves an answer cites are drawn full height in ink. Tapping a shelf filters to that platform. Under it, the Ask desk is a full-width mint band with the Ask and Think aloud switch, the box, the mic and the answers. Then the Thoughts history, a sticky search bar with topics, and the card grid.

Type is Space Grotesk for titles and figures and Inter for text. Light and dark follow the viewer's theme (`light-dark()` tokens, plus `data-theme`). Motion uses transform and opacity only: staggered card and source-card entrances, a sliding mode switch, a live waveform while the mic listens (faster while words arrive), a streaming caret on answers and a small press on every button. All motion is off under `prefers-reduced-motion`. The grid pages 60 cards at a time, loading more as you scroll.

## Ask your library

It works like Perplexity, over your own saves:

1. **Retrieve.** A BM25 keyword index is built in the browser over title (counted twice), excerpt, author, source, topic and platform. Text is NFKC-normalised (LinkedIn's bold Unicode letters match), stop words are dropped, words are lightly stemmed, and a small synonym table widens the query (rag to retrieval, eval to evaluation, spark to pyspark, and so on). Saves that cover more of the question's words get a boost, and near-duplicate titles are removed. The top 36 go to Claude.
2. **Sources first.** A strip of numbered source cards appears above the answer straight away. Each card opens the post in the reader, inside the page.
3. **Answer.** Claude (through the artifact `sample` capability, on the viewer's own account, after their consent) answers only from the numbered saves and cites them inline as `[1][2]`. The answer streams in. The call is one user turn (instructions, the last three exchanges, the question and the numbered saves) with `cache: false`, a signal and `onText`, and no other options: an earlier version passed `tools: undefined` and a scripted assistant turn, which the viewer can reject as a malformed request.
4. **Citations.** Each `[n]` is a button that scrolls to and highlights source card n. Cited sources move to the front of the strip; "+N more" shows the rest.
5. **Related.** Three follow-up questions appear under the answer. Citation numbers stay fixed across a thread, the last four exchanges go back with each new question, and the previous question also feeds retrieval. "New thread" starts over.
6. **Actions.** Copy answer (with its sources and links), Listen, and "Show these N in the library", which filters the card grid to those saves.
7. **Errors and fallback.** Every failure shows the closest saves and a plain message for its error code. A dropped connection or a malformed request offers **Try again**. If the viewer hasn't allowed Claude for the page (`not_granted`), an **Open permissions** button opens the page's Permissions panel. In a view with no `sample` at all (for example the Claude phone apps), the page says so and points to Chrome or the desktop app. The page never retries by itself.

Claude only sees each save's first line and a short excerpt, not the full post.

## Think aloud and Thoughts

Switch the desk to **Think aloud** to talk freely instead of asking one question. The mic keeps listening through pauses (it stops after 30 seconds if nothing is heard), and nothing is sent until you tap **Think it through**. Claude first works out what you want, one of answer, connections, summary, plan or reflection, shows it as a line ("Plan: You want to pick a first AI agent project"), then answers in that shape from your saves with the same numbered citations.

Each finished Think aloud answer is kept in **Thoughts**: what you said, the intent, Claude's answer and the cited sources with links. In a Claude artifact it is stored with the `db` capability in the viewer's private space (`data/users/<viewer id>`), which only that viewer can read, not even the artifact's owner. Served as a plain page it is kept in the browser's localStorage. Each thought can be opened, thought about again, or deleted (two taps).

## Voice

- **Mic.** Tap the mic and speak; the words appear in the box as you talk, and the question is sent when you pause (about 1.6 seconds of silence). Tap the mic again to stop without sending. In a Claude artifact it uses Claude's `dictation` capability, started straight from the tap with no language forced (an earlier version asked for `en-IN`, which some views reject). `dictation` is only offered in a Chromium browser tab and the Claude desktop app's main window; Safari, Firefox and the Claude phone apps don't get it. The browser's own speech recognition is used only when the page is not inside a frame, because the artifact frame blocks the microphone. Everywhere else, tapping the mic puts the cursor in the box and tells you to use the keyboard's own dictation: the mic key on a phone keyboard, Fn twice on a Mac, Windows + H on Windows.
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
- **Sync now.** Explains that new saves come in from the daily 8:55 AM message in the OmniSave chat, since reading the four sites needs Chrome on the Mac.

Reading state (read and progress, New, notes and highlights, sorted topics, briefs) is stored with the `db` capability in the viewer's private space (`data/users/<viewer id>`), one document per kind (`st_reads`, `st_seen`, `st_tags`, `n_<key>`, `dg_<topic>`), with one write at a time per document. Served as a plain page, it is kept in the browser's localStorage under `os:`.

## How the saves were collected (Dec 3 to 4, 2026)

All four lists were read from Chrome on a Mac, already signed in to each site, using the Claude in Chrome extension. Each list was read through the same web requests the site's own page makes when you scroll your saved items, from inside the signed-in tab. Nothing was posted, changed or unsaved on any site. No password, cookie or token was copied out of the browser or stored anywhere.

| Platform | Where | How the list was read | Where it ended |
|----------|-------|------------------------|----------------|
| LinkedIn | My items > Saved posts | The saved-posts search request the page uses, paged with its own pagination token. The page's "Show more results" button stopped at 355, but the request kept going. | Three empty pages in a row after about 2,700 entries (2,318 distinct posts). A later pass through the full saved list found 726 older ones, for 3,044 in all, back to September 2022. LinkedIn shows no total. Each post's date comes from its activity id, which encodes when it went up. |
| Medium | Your lists > Reading list | The reading-list request the page uses, paged by offset. | Medium reports 307 entries, but only 242 distinct stories: some stories appear more than once, and one entry was empty or removed. |
| Substack | Reader > Saved | The reader's saved-posts request, paged with its cursor. | Site reported no more pages at 984. |
| Instagram | Profile > Saved > All posts | The saved-posts feed request the web app uses, paged with `max_id`. | Site reported no more items at 1,389. Instagram shows no total. |

Rows were joined by link, so each post appears once.

### Fields

- `title`: the post's title, or its first line when it has none (LinkedIn, Instagram).
- `gist`: the next ~160 characters of the post, or its subtitle.
- `author`: who posted it. `source`: the publication, Substack name or post type (Reel, Carousel).
- `published` / `saved`: see the table in the main README for what each platform gives.
- `topic`: assigned later by `tools/omnisave/combine.py`.

### Running it again

The collection depends on being signed in and on each site's private web requests, which can change without notice. It can't run unattended. Re-run it by hand in a signed-in browser, then rebuild with `tools/omnisave/combine.py`.
