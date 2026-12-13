# How OmniSave works

OmniSave turns five separate "saved" lists into one library on your own computer, then answers
questions from it with citations. One idea shapes every choice below: **the index does the
reading, the model does the thinking, and nothing leaves your machine unless you send it.**

```mermaid
flowchart LR
    subgraph Browser["Your signed-in Chrome"]
        EXT["OmniSave extension<br/>activeTab + scripting only"]
    end
    subgraph Disk["Your computer: OMNISAVE_DATA, default ~/.omnisave"]
        FILES[("Platform files<br/>posts.json, fulltext.json")]
        IDX[("index.db<br/>SQLite FTS5, a cache")]
        SNAP[("snapshots/<br/>sync-reports/")]
    end
    subgraph Use["Ways to use it"]
        MCP["MCP server<br/>7 tools, stdio"]
        CLI["Command line<br/>search, ask, list, digest"]
        PAGE["Library page<br/>127.0.0.1 only"]
    end
    EXT -- "omnisave-site-date.json<br/>to Downloads" --> IMP["import<br/>check, snapshot, merge,<br/>recheck, roll back"]
    IMP --> FILES
    IMP --> SNAP
    FILES -- "rebuilt when files change" --> IDX
    IDX --> MCP & CLI & PAGE
    MCP --> CLAUDE["Claude, ChatGPT, Cursor,<br/>Codex, VS Code, Gemini CLI"]
    CLI & PAGE -. "optional" .-> OLLAMA["Small local model<br/>through Ollama"]
```

| Part | Where | Depends on |
|---|---|---|
| Collector | `extension/` (Chrome MV3) | Chrome 102+ |
| Import and safety net | `tools/omnisave/sync/merge.py`, `safe.py`, `schema.py`, `keys.py` | Python standard library |
| Store and search index | `tools/omnisave/store.py` | Python standard library (`sqlite3` with FTS5) |
| The seven actions | `tools/omnisave/api.py` | the store |
| MCP server | `tools/omnisave/mcp_server.py` | the actions |
| Command line | `tools/omnisave/cli.py`, `./omnisave` | the actions |
| Client setup | `tools/omnisave/setup_clients.py` | each app's own config file or CLI |
| Local model | `tools/omnisave/local_model.py` | Ollama, if you choose it |
| Benchmark | `tools/omnisave/evaluate.py` | the store |
| Library page | `apps/omnisave-web/index.html` | a browser |
| Search by meaning for the page | `tools/omnisave/semantic.py` | scikit-learn, at build time only |

## 1. Collecting: your browser, your session, no server

Each site shows your saved list only to you, signed in. So the collector runs where that
session already is: a Chrome extension with two permissions, `activeTab` and `scripting`. It
does nothing until you click it on your own saved page. Then it scrolls the list, reads what the
page drew, and downloads `omnisave-<site>-<date>.json`. No password, cookie or token is read,
copied or sent anywhere, and there is no OmniSave server to send it to.

```mermaid
sequenceDiagram
    actor You
    participant Tab as Your saved page, signed in
    participant Ext as Extension popup
    participant DL as Downloads folder
    You->>Tab: open your saved list
    You->>Ext: click Collect
    Ext->>Tab: inject collect.js (activeTab)
    Tab-->>Tab: scroll, read the posts the page drew
    Tab-->>Ext: items, plus health flags (signed out, empty page, retries)
    Ext->>DL: omnisave-linkedin-2026-12-14.json
```

Reading what the page drew, not a private API, keeps it inside what each site shows you. The
cost is that a site's redesign can break a collector, so the health flags make a break show up
as "read nothing" in the next import report instead of as silently missing saves.

## 2. Importing: a merge that can't lose your library

`omnisave import` (or the `import_saves` tool) runs the same pipeline as the daily sync:

```mermaid
flowchart TD
    A["export files"] --> B{"schema.py: data valid<br/>before writing?"}
    B -- no --> X1["stop, exit 2, nothing written"]
    B -- yes --> C["safe.py: snapshot every file<br/>it may change, newest 5 kept"]
    C --> D["merge.py: one save per key<br/>keys.norm(url)"]
    D --> E["fill empty fields only,<br/>keep the longer text,<br/>never delete"]
    E --> F["rebuild library.json"]
    F --> G{"valid again, and<br/>no site shrank?"}
    G -- no --> X2["put the snapshot back, exit 3"]
    G -- yes --> H["sync-reports/time.json<br/>new, updated, failed, flags per site"]
```

- **One key per save.** `keys.norm` reduces LinkedIn, Instagram, X and Medium links to the
  post's own id, and any other link to its host and path without the query string or `www.`,
  so the same post saved twice, or collected twice, is one row.
- **Additive.** A save you already have keeps its fields; only empty ones are filled. Text is
  replaced only by a longer copy. A save you removed on the site is counted, not deleted.
- **Checked twice, reversible.** The data is validated before anything is written and again
  after the build. If the second check fails or any platform has fewer saves than before, the
  snapshot goes back and the run exits with code 3.

## 3. The index: SQLite FTS5 as a disposable cache

`store.py` builds `index.db` beside your data. It is a cache: delete it and the next call
rebuilds it. A signature of the source files (name, size, modified time, plus a schema version)
is stored in the index, and any change triggers a rebuild into `index.db.tmp`, swapped in with
`os.replace`, so a reader never sees a half-built index.

```sql
CREATE TABLE saves(id, platform, title, gist, author, source, url,
                   published, saved, firstseen, day, topic, text_len, preview);
CREATE VIRTUAL TABLE docs USING fts5(id UNINDEXED, part UNINDEXED, title, author, body,
                   tokenize='porter unicode61 remove_diacritics 2');
```

- **Passages, not documents.** Each save's text is cut into passages of about 900 characters on
  paragraph boundaries (one huge paragraph is cut on a space). Row `part 0` holds the title,
  author, summary, source and topic; rows `part 1..n` hold the passages. Search returns the best
  passage of each save, which is what makes a citation point at the sentences that answer.
- **Weighted BM25.** `bm25(docs, 0, 0, 6.0, 2.0, 1.0)`: a match in the title counts six times a
  match in the body, the author twice.
- **Porter stemming and folded accents**, so "evaluating" finds "evaluation" and "José" finds "Jose".
- **One stable id per save**: FNV-1a over the link's UTF-16 code units, in base 36 (`90p998`).
  The page, the MCP server and the command line compute the same id, so a citation from one
  opens in the others.

## 4. Retrieval and citations

```mermaid
sequenceDiagram
    actor You
    participant C as Claude or any MCP app
    participant S as OmniSave MCP server
    participant I as index.db
    You->>C: What did I save about evaluating RAG?
    C->>S: find_passages(question)
    S->>I: every word: evaluating AND rag*
    I-->>S: ranked passages (BM25)
    S->>I: too few? top up with any word (OR)
    S-->>C: [1] title, site, author, date, id, link, passage (about 400 tokens)
    C-->>You: answer citing [1][2], with the links
    C->>S: read_save(id), only if a passage is not enough
```

1. **Query.** Words are taken from the question; common words are dropped unless the question
   is only one or two words; the last word of four letters or more is a prefix (`rag*`).
2. **Every word, then any word.** The first pass needs every word. When it finds fewer saves
   than asked for, a second pass with any word tops the list up, so a long, chatty question
   still finds something and a precise one isn't drowned.
3. **Filters in SQL.** Site, date range (`2026-11`, last 7 days), author and topic narrow the
   join before ranking. The date is when you saved it or it was first seen, else when it went up.
4. **Small, capped, numbered answers.** `find_passages` returns at most 10 passages, cut to fit
   about 6,400 characters in all, numbered `[1]..[n]` with title, site, author, date, id and
   link, plus the instruction to answer only from them and say when they don't cover the
   question. Every tool answer is capped (8,000 to 9,000 characters), and long reads page with
   `read_save(id, offset)`.

The result: a question costs a few hundred tokens whatever the size of the library, and the
model has everything it needs to cite and nothing it needs to guess.

## 5. The MCP server

`mcp_server.py` speaks MCP over stdio (JSON-RPC 2.0, one message per line) with the standard
library only. It negotiates the protocol version (2025-11-25 back to 2024-11-05), returns
server `instructions` that tell the model to call `find_passages` first and cite `[n]`, and
marks six tools `readOnlyHint: true`; `import_saves` is marked non-destructive and idempotent.
Logs go to stderr, never stdout, so they can't corrupt the protocol stream. `--data PATH`
points one server at one library, so a demo and a real library can sit side by side.

| Tool | What it returns |
|---|---|
| `find_passages` | The best passage from each matching save, numbered for citing |
| `search_saves` | Matching saves, one line each, with ids |
| `list_saves` | Saves by site, date, author or topic, newest or oldest first, paged |
| `read_save` | One save's full text, paged by offset |
| `library_stats` | Counts per site, newest save, last import and its warnings |
| `weekly_digest` | New saves in the last N days, by topic, as Markdown |
| `import_saves` | Merges extension exports, with the safety net above |

`tests/test_omnisave_mcp_sdk.py` drives the server with the official MCP Python SDK, an
independent client, through the handshake and all seven tools on every CI run.

## 6. Answers without a cloud model

Two ways to get an answer with nothing leaving the computer:

- **No model at all.** `omnisave ask` prints the cited passages themselves.
- **A small local model.** `omnisave ask --local` sends those passages to a model running in
  [Ollama](https://ollama.com) on the same machine, which writes the answer and keeps the
  `[n]` citations; a sources list with links follows it. `omnisave serve --model llama3.2:3b`
  gives the library page's Ask, research briefs and summaries the same model.

```mermaid
flowchart LR
    Q["question"] --> FP["find_passages<br/>index.db"]
    FP -- "nothing matched" --> NO["say so, no model call"]
    FP -- "numbered passages" --> P["prompt: answer only from these,<br/>cite n, under 200 words"]
    P --> OL["Ollama /api/chat<br/>127.0.0.1:11434, streamed"]
    OL --> A["answer with citations,<br/>then Sources with links"]
```

The page talks to `/api/sample` on its own local server, which forwards to Ollama. That
endpoint answers only requests whose `Host` and `Origin` are `127.0.0.1` or `localhost` and
whose body is JSON, so another website open in the same browser can't use your model, and a
DNS rebinding attempt gets a 403. Setup: [LOCAL_MODEL.md](LOCAL_MODEL.md).

## 7. The library page

`apps/omnisave-web/index.html` is one static file: library, filters, reader, notes, queue and
Ask. It ranks passages in the browser with BM25 and, when `semantic.json` is present, with
search by meaning: latent semantic analysis (TF-IDF, then truncated SVD) learned from your own
saves at build time, so "grounding" sits near "retrieval" without any model at question time.
Inside a Claude artifact, Ask is answered by Claude; served by `omnisave serve --model`, by
your local model; otherwise it shows the best passages.

## 8. Design choices and trade-offs

| Choice | Why | What it costs |
|---|---|---|
| Standard library only for the server and CLI | `git clone` and run: no virtualenv, no version conflicts inside an app's launcher | No embeddings in the MCP path; see the next row |
| BM25 over FTS5, not vector search, in the MCP path | Exact, explainable, about 1 ms per query, no model download, and the calling model already understands meaning | Paraphrases that share few words rank lower (measured below); the page adds search by meaning for that |
| Passages with ids, not whole documents | A cited passage, a few hundred tokens per question | One more call (`read_save`) when a passage isn't enough |
| Plain text answers with numbered sources, not JSON | Models cite `[n]` reliably from text, in fewer tokens than keys and quotes | Other programs parse less easily (they can use the CLI or the files) |
| A browser extension, not a scraping server | Uses the session you already have; nothing holds your credentials | You click once per site; a redesign can break a collector |
| Files on disk as the source of truth, the index as a cache | Easy to back up, inspect and restore; the index can always be rebuilt | A rebuild after each change |
| Additive merge with snapshots and roll back | A bad collector run can't shrink or corrupt the library | Removed saves stay until you delete them yourself |

## 9. Measured

`omnisave eval` runs a labelled set of 40 questions against 30 made-up saves
(`tests/fixtures/eval_corpus.json`): 30 direct questions, 8 paraphrases that share few words
with the save they want, and 2 filtered to one site. CI prints the results on every pull
request, and `tests/test_omnisave_eval.py` fails if they drop below a floor.

| Questions | Count | Recall@1 | Recall@3 | MRR |
|---|---|---|---|---|
| All | 40 | 88% | 98% | 0.92 |
| Direct | 30 | 100% | 100% | 1.00 |
| Paraphrase | 8 | 38% | 88% | 0.60 |
| Filtered to one site | 2 | 100% | 100% | 1.00 |

A search takes about 1 ms, and a `find_passages` answer is about 400 tokens (estimated as
characters / 4). That stays flat as the library grows, because answers are capped; pasting the
library into a prompt instead grows with every save. Run `omnisave eval --questions my.jsonl`
to measure your own library with your own questions.

The honest reading: keyword search is excellent when your words appear in the save and weaker
on paraphrase. The calling model can rephrase and search again, and the page combines BM25 with
search by meaning, but if paraphrase recall matters most to you, that is the place to contribute.

## 10. Privacy and security model

- Your saves, their text and the index stay in `OMNISAVE_DATA`. The repository holds code only.
- No credentials anywhere: the extension reads only the page you clicked it on.
- `omnisave serve` binds to `127.0.0.1`; its model endpoint refuses other hosts and origins.
- The MCP server reads and writes only its data folder, and `import_saves` reads only the
  export files it is given (or new `omnisave-*.json` files in Downloads).
- The model sees only the passages it asked for, when you asked.
- Reporting a vulnerability: [SECURITY.md](../SECURITY.md).

## 11. The older self-hosted LinkedIn app

`apps/backend` (FastAPI) and `apps/frontend` (React and Vite) are the project's first version,
a LinkedIn-only viewer with local labelling through Ollama. It now loads saves from the
extension's export and no longer reads cookies or drives a browser.
