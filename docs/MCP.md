# OmniSave with Claude (MCP) and without it

OmniSave keeps your saved posts from LinkedIn, Medium, Substack, Instagram and X in one library on your
own computer. The library and search index stay on your computer. The command line and local library
page can run without Claude. If you connect Claude through MCP, Claude receives the results of the
tools it calls, which can include search excerpts or pages of a saved post's text.

You can use OmniSave three ways:

| Way | What you get | Needs |
|-----|--------------|-------|
| **Claude, ChatGPT or another MCP app** | Ask about your saves and get answers that cite the posts | Python 3.10+ and an MCP app (Claude, ChatGPT, Codex, Cursor, VS Code, Windsurf, Gemini CLI) |
| **Command line** | `omnisave search`, `ask`, `list`, `read`, `digest` | Python 3.10+ |
| **Library page** | `omnisave serve`: search, filters, reader, reading queue in your browser | Python 3.10+ |
| **Fully local answers** | `omnisave ask --local`, `omnisave serve --model`: a small model on your computer writes cited answers | Python 3.10+ and [Ollama](LOCAL_MODEL.md) |

Everything is Python's standard library. There is nothing to `pip install`. On Windows, type `python omnisave …` where this page says `./omnisave …`.

## People you follow

Give your app any profile link and ask it to add that person:

> Add this person's posts to OmniSave: https://www.linkedin.com/in/someone/

| Link | What gets collected |
|------|---------------------|
| LinkedIn profile or company page | Their own posts, from their activity page |
| X, Instagram | Their recent posts, with links |
| Substack, Medium | Their recent articles, as far as the page shows them |
| YouTube channel | Notes on the videos that matter |
| Their own website | Used to find their other profiles; its pages aren't collected |

`follow_person` keeps the profiles, and your app reads the pages with its own browser, signed in as you
(Claude Code: `claude --chrome`). It sends them to `save_post`, up to 50 in one call. OmniSave opens nothing
itself, so without an app that has a browser nothing is collected. It reads about 20 posts a round, newest first,
and asks before going further back. Posts you already saved are not added twice, and older saves by the same
author count as theirs.

Your app may prefer to summarise posts rather than copy them, above all for many at once or for long articles.
Those are kept as notes and labelled "a summary, not their words".

LinkedIn doesn't show a post's own link on the page, so most LinkedIn posts link to that person's posts page
instead. Dates there are approximate ("3w" becomes the day three weeks ago).

**The sites' terms.** LinkedIn, Instagram and X don't allow automated reading or copying, and an AI app driving
your browser can count as that: your account could be restricted. Use it for people you would read anyway, in
small rounds, for yourself only. The posts stay their authors' work, so don't publish them.

Everything by followed people is one corpus: `find_passages`, `search_saves` and `list_saves` take a
`person`, the library page has a People row, and `omnisave people --corpus` writes `corpus.jsonl`
(person, site, kind, title, link, date, text).

## Quick start

```bash
git clone https://github.com/Harshodai/OmniSave-AI && cd OmniSave-AI
./omnisave demo                         # optional: 5 made-up saves in ~/.omnisave-demo to try it on
```

1. **Collect.** Load `extension/` in Chrome (see [extension/README.md](../extension/README.md)), open a saved
   list while signed in, click the OmniSave icon. A file `omnisave-<site>-<date>.json` lands in Downloads.
2. **Import.** `./omnisave import` merges every new export in Downloads into `~/.omnisave`.
3. **Connect your AI app.** One command:

```bash
./omnisave setup              # shows which apps it found, and the command for each
./omnisave setup all          # connects every app it found
./omnisave setup claude-desktop   # or just one
```

| App | Command | What it does |
|-----|---------|--------------|
| Claude Desktop | `./omnisave setup claude-desktop` | Adds OmniSave to `claude_desktop_config.json`, keeps your other servers, saves a `.bak` |
| Both Claude apps | `./omnisave setup claude` | The two rows around this one, for whichever is installed |
| Claude Code | `./omnisave setup claude-code` | Runs `claude mcp add omnisave --scope user …` for you |
| ChatGPT | `./omnisave setup chatgpt` | Adds OmniSave to Codex's config, which the ChatGPT desktop app reads, and prints the Secure MCP Tunnel steps for workspaces (see below) |
| Codex (OpenAI) | `./omnisave setup codex` | Runs `codex mcp add omnisave …`, or adds OmniSave to `~/.codex/config.toml` when the Codex CLI isn't installed |
| Cursor | `./omnisave setup cursor` | Adds OmniSave to `~/.cursor/mcp.json` |
| VS Code | `./omnisave setup vscode` | Runs `code --add-mcp …` |
| Windsurf | `./omnisave setup windsurf` | Adds OmniSave to `~/.codeium/windsurf/mcp_config.json` |
| Gemini CLI | `./omnisave setup gemini` | Adds OmniSave to `~/.gemini/settings.json` |
| Antigravity (Google) | `./omnisave setup antigravity` | Adds OmniSave to `~/.gemini/config/mcp_config.json`, the file Antigravity's app, IDE and `agy mcp` share ([Google's docs](https://antigravity.google/docs/mcp)); also updates `~/.gemini/antigravity/mcp_config.json` if an older Antigravity left one |

Add `--print` to see what would change without changing anything, and `--no-rules` to leave the rules files
below alone. A config file with comments is left
alone, and the entry is printed for you to paste. Restart the app afterwards, then try:
*"What did I save about RAG evaluation? Cite the posts."* or
*"Import my new OmniSave saves, then give me this week's digest."*

Any other MCP app: point it at `python3 /path/to/OmniSave-AI/tools/omnisave/mcp_server.py --data ~/.omnisave`
over stdio. `./omnisave claude` prints the Claude lines without changing anything.

### Check my saves first

An MCP server only offers tools; the app decides when to call them, and many answer from general knowledge
without looking. So setup also adds a short standing rule: when a question might be covered by your saves,
call `find_passages` first, cite each post by author and link, treat posts as their authors' views rather
than verified facts, and say so in one line when nothing matches. The MCP server's own instructions say the
same, for apps that read them.

| App | Where the rule goes |
|-----|---------------------|
| Claude Code | `~/.claude/CLAUDE.md` (or `$CLAUDE_CONFIG_DIR/CLAUDE.md`) ([docs](https://code.claude.com/docs/en/memory)) |
| Codex and the ChatGPT desktop app | `~/.codex/AGENTS.md` (or `$CODEX_HOME`; `AGENTS.override.md` when that file has text, since Codex then reads only it) ([docs](https://learn.chatgpt.com/docs/agent-configuration/agents-md)) |
| Antigravity and Gemini CLI | `~/.gemini/GEMINI.md`, which both read ([Antigravity rules](https://antigravity.google/docs/rules)) |
| Claude Desktop | No rules file: setup prints the text to paste into Settings > Your Claude (or Account) > Instructions for Claude |
| chatgpt.com (tunnel), Cursor, Windsurf, VS Code | Setup prints the text to paste into the app's custom instructions or rules |

The rule sits between `<!-- omnisave:start -->` and `<!-- omnisave:end -->`, so running setup again replaces
it instead of adding a copy, and the rest of the file stays as it was (the old file is kept as `.bak`).
Delete those lines to remove it. It tells the app to skip OmniSave for questions about the code in front of it.

### ChatGPT

**Free, Go, Plus or Pro.** Codex comes with every ChatGPT plan, and the ChatGPT desktop app, the Codex CLI
and the Codex IDE extension share one config file, `~/.codex/config.toml`
([OpenAI's docs](https://learn.chatgpt.com/docs/extend/mcp)). `./omnisave setup chatgpt` adds OmniSave there:

```toml
[mcp_servers.omnisave]
command = "/usr/local/bin/python3"
args = ["/path/to/OmniSave-AI/tools/omnisave/mcp_server.py", "--data", "/Users/you/.omnisave"]
```

Restart the ChatGPT desktop app or Codex, then ask Codex about your saves. chatgpt.com in a browser can't
start a program on your computer, and its developer mode connects to servers by web address (SSE or
streaming HTTP), while OmniSave runs as a program on your computer. So a personal plan uses Codex.

**Business, Enterprise or Edu workspace.** chatgpt.com reaches a server on your computer through OpenAI's
[Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels): a small
`tunnel-client` makes an outbound connection, and nothing on your computer listens on the internet.
You need an OpenAI Platform organization with tunnel permissions, linked to your ChatGPT workspace, and your
workspace admin's permission to add custom MCP servers. `./omnisave setup chatgpt` prints the exact commands;
in short:

```bash
export CONTROL_PLANE_API_KEY="sk-..."
tunnel-client init --sample sample_mcp_stdio_local --profile omnisave --tunnel-id YOUR_TUNNEL_ID \
  --mcp-command "python3 /path/to/OmniSave-AI/tools/omnisave/mcp_server.py --data ~/.omnisave"
tunnel-client run --profile omnisave
```

Then on chatgpt.com: Plugins > + > Add custom MCP server > Connection: Tunnel, with No authentication.

## The tools

| Tool | Use it for | Returns |
|------|-----------|---------|
| `find_passages` | Answering a question from your saves | The best passage from each of the top saves, numbered [1]..[n] with title, author, date, link |
| `search_saves` | Finding saves by words | One line per save: id, site, date, author, title, matching snippet, link |
| `list_saves` | "What did I save this week", "my Substack saves from November" | Saves by date, with site, period, author or topic filters, paged |
| `read_save` | Reading one save when a passage isn't enough | The stored text, in pages of up to 12,000 characters |
| `library_stats` | How big the library is and how the last import went | Counts per site, text coverage, newest date, warnings |
| `weekly_digest` | A summary of new saves, or what to learn or build next | The last N days, every topic in turn, numbered, with links and excerpts. A save with no known save day counts by when it was posted, and is marked |
| `import_saves` | Pulling in new exports from the extension | Per-site new and filled counts; it never deletes a save |
| `youtube_lookup` | "How is this built?", after the saves | Saved video notes, search links for your channels, and how to read a new video |
| `follow_channel` | Choosing or removing a YouTube channel | Your channel list |
| `save_video` | Keeping what your app read from a video | One record per video, searchable like any save |
| `follow_person` | Following someone, or listing who you follow | What you already have by them, their profiles, and how to collect more |
| `save_post` | Keeping posts by someone you follow, one or up to 50 at once | How many were new, and why any was refused |

Every filter takes the same words: `platform` (LinkedIn, Medium, Substack, Instagram, X, YouTube), `since` and `until`
(`2026-11-30`, `2026-11` or `2026`), `days` (7 = this week), `author`, `topic`, `person` (someone you follow).
A `topic` that no save has is ignored, and the answer lists the real ones.

## YouTube channels

Your saves come first. For a "how is this built or done" question, OmniSave can also point your AI app at
YouTube channels **you** choose:

```bash
./omnisave channels --add @aiDotEngineer     # or just tell your AI app which channels you want
```

**What OmniSave does and doesn't do.** An MCP server only answers the app that called it: it cannot open a
browser. It doesn't fetch, download or scrape anything from YouTube either. `youtube_lookup` returns search
links for your channels and asks the app to read the video's transcript panel with its own browser. Then
`save_video` keeps notes, so a video is read once and later questions are answered from the library. Saved
notes are labelled as the AI's notes, not the speaker's words. A video read only in part is marked with the
parts that were read; a later read adds to it, and a full read replaces it. `./omnisave videos` lists what was
saved. To check that your app follows the steps, run [the seven prompts](YOUTUBE_CHECK.md).

| App | Reads videos with | Can save them |
|-----|-------------------|---------------|
| Claude Code | Claude in Chrome (`claude --chrome`) | Yes |
| Claude Desktop | Claude in Chrome | Yes |
| ChatGPT desktop app, Codex app | Its built-in browser or Chrome extension | Yes |
| Antigravity | Its browser agent (`/browser` in the IDE) | Yes |
| claude.ai, chatgpt.com through `omnisave remote` or a tunnel | Whatever browser that app has | No with `omnisave remote`, which is read only |
| Phone apps | No browser control | No |

The browser column follows each vendor's documentation. Tried end to end with Claude Code on a Mac on 1 January 2027
(two talks read and saved, about five minutes); not in the other apps.

**What it costs.** Reading through a browser is much slower and uses many more tokens than the transcript's
text alone: on one 15-minute talk, the transcript panel came to about 62,000 characters of page snapshot,
against roughly 15,000 characters of speech (estimate). On a two-hour workshop it came to about 505,000
characters, far more than one read holds. So the instructions stop at two new videos per
question, and notes are kept so nothing is read twice.

**YouTube's terms.** [YouTube's Terms of Service](https://www.youtube.com/terms) do not allow access by
automated means (robots, scrapers) without permission, or downloading content unless the service offers it.
An AI app driving a browser can fall under the first, even though you asked it to. Keep it to videos you
would have watched yourself, and don't run it in bulk. Decide for yourself whether that is acceptable to you.

## The library page inside the chat (MCP Apps)

Apps that show [MCP Apps](https://modelcontextprotocol.io/seps/1865-mcp-apps-interactive-user-interfaces-for-mcp)
say so when they connect (the `io.modelcontextprotocol/ui` extension). For them the server adds two tools and one
resource; every other app keeps the twelve tools above.

| Part | What it is |
|------|------------|
| `open_library` | Opens the library page in the chat, optionally with a search. Its `_meta.ui.resourceUri` points at the page |
| `ui://omnisave/library` | `apps/omnisave-web/index.html`, the same page as the Claude artifact and `./omnisave serve`, with `apps/omnisave-web/mcp-app.js` in front |
| `library_file` | App-only (`visibility: ["app"]`), so the model never sees it. The page loads its data files through it, gzipped, in parts of 100,000 characters |

`mcp-app.js` speaks the MCP Apps bridge (protocol `2026-01-26`) and gives the page what it gets elsewhere: its data
files, answers through the host's `sampling/createMessage` where offered (otherwise Ask puts the question in the
chat with `ui/message`), Save as file through `ui/download-file`, links through `ui/open-link`, the host's light or
dark theme, and a height that follows the page. The page makes no network requests; the only outside domain it
names is Google Fonts, declared in the resource's CSP.

`tests/js/mcp_app_host.test.mjs` runs the real server and the page's bridge against the official host code
(`AppBridge` from `@modelcontextprotocol/ext-apps`); CI runs it on every push.

## Why it's cheap on tokens

A library of 6,000 saves can hold about 19 MB of text, roughly 4.8 million tokens. OmniSave
searches it on your computer with a SQLite full-text index (`index.db`, rebuilt when your data changes).
Instead of uploading the library as a whole, the MCP server returns a capped result for each tool call:

| Call (on a library of 6,000 saves) | Size |
|-------------------------------------|------|
| `find_passages`, 6 passages | about 250 to 1,500 tokens |
| `search_saves`, 10 results | about 100 to 1,000 tokens |
| `list_saves`, 20 saves | about 950 tokens |
| `library_stats` | about 110 tokens |

So a cited answer costs a couple of thousand tokens, and Claude opens a full save with `read_save`
only when the passage isn't enough. Collecting costs Claude nothing: the extension does it in your browser.

## When an app can't read your saves

Run `./omnisave doctor`. It changes nothing. It checks that this computer's library is there and holds post
text, reads a save back, then starts OmniSave exactly the way each connected app's config says (that app's
Python, its script path and its `--data` folder) and asks it for the library's stats, as the app would. Each
problem comes with its fix, in order. The usual ones:

| doctor says | What it means | Fix |
|-------------|---------------|-----|
| The library in `~/.omnisave` is empty | The app has nothing to read, so it answers "no saves" | `./omnisave import ~/Downloads/omnisave-library-<date>.zip`, or collect with the extension and `./omnisave import` |
| Only N of M saves have their text | The library holds titles but little post text | Import a full library zip, or collect again |
| *App*: starts, but reads an empty library | The app's `--data` points at another folder | `./omnisave setup APP` again, then restart the app |
| *App*: the command ... does not exist / points to a script that is gone | Python or the OmniSave folder moved | `./omnisave setup APP` again from the folder you keep |
| OmniSave is inside Desktop, Documents, Downloads or iCloud | macOS can stop an app from starting it there | Move the folder to your home folder and run setup again |

Everything OmniSave has of a post comes back in its answers: `read_save` returns the stored text from your
computer, with no browser or sign-in. Each result says what is stored (full text, a paywalled preview, or title
and summary only), and the server tells the model not to open the post's link in a browser to get more, since
LinkedIn, Instagram, X and members-only pages need your own sign-in.

### Move a whole library to another computer

```bash
./omnisave export                                   # writes ~/Downloads/omnisave-library-<date>.zip
./omnisave import ~/Downloads/omnisave-library-<date>.zip   # on the other computer
```

Importing a library zip merges rather than replaces: saves already there stay, new ones are added, and each
save keeps the longer of its two texts. A snapshot is taken first and put back if anything fails. With no file
named, `./omnisave import` (and the `import_saves` tool) also picks up new library zips in Downloads.

### claude.ai in a browser, the phone apps, and ChatGPT on the web

These can't start a program on your computer, so the setup above doesn't reach them. `./omnisave remote`
serves the read-only tools (find, search, list, read, stats, digest; never import) over MCP's Streamable HTTP,
on `127.0.0.1` only, at an address with a long secret in it:

```bash
brew install cloudflared                 # once (Mac); any HTTPS tunnel works
./omnisave remote --tunnel               # prints https://<name>.trycloudflare.com/mcp/<secret>
```

Paste the printed address into claude.ai > Settings > Connectors > Add custom connector (no OAuth). It works
while your computer is on and the command runs. Anyone with the full address can read your saves meanwhile,
so treat it like a password; `--new-secret` retires old addresses. A quick tunnel gets a new address each
start; a named Cloudflare tunnel keeps one.

## Without Claude

- `omnisave ask QUESTION` prints the same numbered, linked passages Claude would get. No AI needed.
- `omnisave serve` opens the library page on `http://127.0.0.1:8765`, reachable only from your computer.
  Search, filters, the reader, notes and the reading queue work offline. Its Ask box shows the closest
  passages, or written answers from a local model with `omnisave serve --model llama3.2:3b`.
- `omnisave ask --local QUESTION` has a small model on your computer write the cited answer, through
  Ollama. Setup: [LOCAL_MODEL.md](LOCAL_MODEL.md).
- `omnisave eval` measures how well search finds the right save: see [ARCHITECTURE.md](ARCHITECTURE.md#9-measured).

## Where your data lives

`OMNISAVE_DATA`, default `~/.omnisave`:

| File | What |
|------|------|
| `linkedin.json`, `medium.json`, `substack.json`, `instagram.json`, `x.json` | One record per save |
| `youtube.json`, `channels.json`, `people.json` | Saved videos, the channels you chose, and the people you follow |
| `posts.json`, `fulltext.json` | Post text and article text, keyed by save |
| `library.json`, `site/` | The combined library and the page, rebuilt on import |
| `firstseen.json` | The day each save was first imported, for "this week" |
| `index.db` | The search index; safe to delete |
| `remote-secret` | The secret in `omnisave remote`'s address, readable by you only; delete it or use `--new-secret` to change it |
| `snapshots/`, `sync-reports/`, `imported.json` | The safety net: a snapshot before each import, automatic roll back, a report per import, and which export files were already imported |

## Respecting the sites

The extension reads only **your own** saved list, in **your own** signed-in tab, when **you** click it, at
about the pace of scrolling. It has no server, holds no password or cookie, and asks Chrome for the least it
can (`activeTab` and `scripting`). Some sites' terms, LinkedIn's among them, forbid add-ons that copy data
from the site even for your own account, so you use the collector at your own risk.

## After the first release

- Chrome Web Store listing for the extension
- `pip install omnisave` / `uvx omnisave`, and a one-click Claude Desktop extension (`.mcpb`)
- Importers for the official X archive (likes and bookmarks) and Instagram's data download (saved posts)
- Ask with a local model (Ollama) in the page and the command line
- Search by meaning in the MCP server (the page already has it, built by `semantic.py`)
