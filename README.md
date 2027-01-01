# OmniSave AI

[![Tests](https://github.com/Harshodai/OmniSave-AI/actions/workflows/tests.yml/badge.svg)](https://github.com/Harshodai/OmniSave-AI/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)
![MCP server](https://img.shields.io/badge/MCP-12%20tools-8A2BE2.svg)
![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen.svg)
![Runs fully local](https://img.shields.io/badge/runs-fully%20local-orange.svg)

**Your saved posts from LinkedIn, Medium, Substack, Instagram and X, in one library on your own computer. Search it, ask Claude or ChatGPT about it with cited answers, or ask a small model running on your own laptop.**

You save posts on five apps and find none of them again. OmniSave pulls your own saved lists into one
searchable library that you keep, and answers from it with citations instead of guessing.

![OmniSave in a terminal: setting up Claude Desktop and ChatGPT, then a cited answer, on made-up demo saves](docs/assets/demo-terminal.gif)

## Start with one prompt

Paste this into **Claude Code**, which can run commands on your computer. It sets OmniSave up on five
made-up saves, shows you a cited answer, then connects OmniSave to the app you pick:

```text
Set up OmniSave from https://github.com/Harshodai/OmniSave-AI for me.
1. Clone it into my home folder and read its README.
2. Check that I have git and Python 3.10 or newer.
3. Run ./omnisave demo. In steps 4 and 5, put OMNISAVE_DATA=~/.omnisave-demo in front of each command.
4. Run ./omnisave ask how do teams evaluate RAG pipelines, and show me the cited passages.
5. Ask me which app to connect (Claude Code, Claude Desktop, or another from the README), then run ./omnisave setup for it.
6. Tell me what to restart, and how to switch to my own saves later.
Ask me before you change any config file.
```

Claude Code asks before it runs each command. `setup` changes only that app's MCP settings (for Claude
Desktop, it saves a `.bak` of the config first). Then start a new Claude Code session, or restart Claude
Desktop, and ask *"What did I save about RAG evaluation? Cite the posts."*

Claude Desktop's chat and claude.ai can't run commands on your computer, so there, run the three commands
below yourself. Codex can run commands too, so the same prompt should work in it (not tried yet).

## Use it in Claude or ChatGPT

Three commands, then restart your app. You need Python 3.10+ and git.

```bash
git clone https://github.com/Harshodai/OmniSave-AI && cd OmniSave-AI
./omnisave demo && export OMNISAVE_DATA=~/.omnisave-demo   # optional: 5 made-up saves to try first
./omnisave setup claude-desktop                             # or: claude (both Claude apps), claude-code, chatgpt, all
```

Then ask your app: *"What did I save about RAG evaluation? Cite the posts."*

If an app answers without your saves, run `./omnisave doctor`: it starts OmniSave the way each app does and
says what to fix. For claude.ai in a browser or on your phone, see `./omnisave remote` in [docs/MCP.md](docs/MCP.md).

### The same library page, inside the chat

Ask Claude Desktop *"Open my OmniSave library"* and the library page opens in the chat: the same page as
`./omnisave serve` in a browser, with search, filters, the reader, Up next and Ask. It uses
[MCP Apps](https://modelcontextprotocol.io/seps/1865-mcp-apps-interactive-user-interfaces-for-mcp), the open
standard for pages inside AI chats, and reads your library through OmniSave's own tool, so nothing goes online.

| Where you open it | The library page | Ask |
|---|---|---|
| **Claude Desktop** | Inside the chat | The page sends your question to the chat, and Claude answers with cited passages |
| **Your browser** (`./omnisave serve`) | Full page | Answers from a local model with `--model llama3.2:3b`, otherwise the best passages |
| **ChatGPT** through the Secure MCP Tunnel | Inside the chat where ChatGPT shows MCP Apps (not tried yet) | Same as Claude |
| **Apps that show text only** (Codex, Claude Code, Cursor) | `./omnisave serve` in a browser | Cited answers in the chat |

Your Done, Later and notes marks stay in each place you use (the page keeps them in that app's or browser's storage).

| Your app | Command | What it does |
|---|---|---|
| **Claude Desktop** | `./omnisave setup claude-desktop` | Adds OmniSave to `claude_desktop_config.json`, keeps your other servers, saves a `.bak` |
| **Claude Code** | `./omnisave setup claude-code` | Runs `claude mcp add omnisave --scope user ...` |
| **ChatGPT desktop app** (Free, Go, Plus, Pro) | `./omnisave setup chatgpt` | Adds OmniSave to Codex's `~/.codex/config.toml`, which the ChatGPT desktop app, the Codex CLI and the Codex IDE extension all read. Ask Codex about your saves |
| **ChatGPT Business, Enterprise, Edu** (chatgpt.com) | `./omnisave setup chatgpt` | Also prints the steps for OpenAI's Secure MCP Tunnel, which needs an OpenAI Platform organization and your workspace admin's permission |
| **Antigravity** (Google) | `./omnisave setup antigravity` | Adds OmniSave to `~/.gemini/config/mcp_config.json`, which Antigravity's app and IDE read |
| **Codex, Cursor, VS Code, Windsurf, Gemini CLI** | `./omnisave setup APP` | Uses each app's own command or config file |

Setup also adds a short "check my saved posts first, cite the post and its author" rule where the app reads
standing instructions (`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.gemini/GEMINI.md`), or prints it to paste
for apps without such a file; `--no-rules` skips it ([details](docs/MCP.md#check-my-saves-first)).
`./omnisave setup` alone shows which apps it found; `--print` shows a change before making it. chatgpt.com in a
browser can't start a program on your computer, so on a personal plan use the ChatGPT desktop app's Codex, or
Claude. After you collect your own saves, run setup again without `OMNISAVE_DATA`.

<details>
<summary><b>Rather edit the config yourself?</b></summary>

Use the full path of a Python 3.10+ (`which python3`), because desktop apps don't read your shell's `PATH`.

**Claude Desktop**: `~/Library/Application Support/Claude/claude_desktop_config.json` on a Mac,
`%APPDATA%\Claude\claude_desktop_config.json` on Windows:

```json
{
  "mcpServers": {
    "omnisave": {
      "command": "/opt/homebrew/bin/python3",
      "args": ["/path/to/OmniSave-AI/tools/omnisave/mcp_server.py", "--data", "/Users/you/.omnisave"]
    }
  }
}
```

**Claude Code**:

```bash
claude mcp add omnisave --scope user -- python3 /path/to/OmniSave-AI/tools/omnisave/mcp_server.py --data ~/.omnisave
```

**ChatGPT desktop app and Codex**: `~/.codex/config.toml`:

```toml
[mcp_servers.omnisave]
command = "/opt/homebrew/bin/python3"
args = ["/path/to/OmniSave-AI/tools/omnisave/mcp_server.py", "--data", "/Users/you/.omnisave"]
```

**Any other MCP app**: run `python3 tools/omnisave/mcp_server.py --data ~/.omnisave` over stdio.
More in [docs/MCP.md](docs/MCP.md).

</details>


## What it does

| | How |
|---|---|
| **One library for five apps** | A Chrome extension reads your own saved lists from your signed-in tabs. No server, no passwords |
| **Answers with citations in Claude, ChatGPT, Cursor and more** | An MCP server with 12 tools, connected with one command: `./omnisave setup` |
| **YouTube second, from channels you choose** | Your AI app reads a video's transcript in its own browser; OmniSave keeps the notes. [How, limits and YouTube's terms](docs/MCP.md#youtube-channels) |
| **People you follow** | Paste any profile link (LinkedIn, X, Instagram, YouTube, Substack, Medium) and ask Claude to add that person. It reads their recent posts in your browser; then ask what they've been writing about. [How](docs/MCP.md#people-you-follow) |
| **What to learn next** | Ask, and the suggestions come from your last month of saves, with links |
| **A few hundred tokens per question** | Search returns the best passage of each save, numbered and linked, never whole documents |
| **Fully local if you want** | `./omnisave ask --local` answers with a small model through Ollama; `./omnisave ask` needs no model at all |
| **Can't lose your library** | Every import is checked, snapshotted, and rolled back if anything shrinks or breaks |
| **Measured** | `./omnisave eval`: 98% Recall@3 on a labelled set, about 1 ms per search, run in CI on every change |
| **Nothing to install** | Python's standard library only. SQLite FTS5 does the search |

## Try it without any AI app

You need Python 3.10 or newer (`python3 --version`; on a Mac, `brew install python` or python.org) and git.

```bash
./omnisave demo                     # 5 made-up saves in ~/.omnisave-demo
OMNISAVE_DATA=~/.omnisave-demo ./omnisave ask how do I evaluate a RAG system
```

![OmniSave answering a question from made-up demo saves](docs/assets/demo-ask.svg)

Then collect your own saves with the [Chrome extension](extension/README.md) and run `./omnisave import`.
On Windows, type `python omnisave` where this page says `./omnisave`.

## Fully local, with a small model

```bash
ollama pull llama3.2:3b             # after installing Ollama from ollama.com
./omnisave ask --local what did I save about Kafka
./omnisave serve --model llama3.2:3b   # the library page's Ask uses your model too
```

Your saves, questions and answers stay on your computer. Setup and model choices: [docs/LOCAL_MODEL.md](docs/LOCAL_MODEL.md).

## How it works

```mermaid
flowchart LR
    EXT["Chrome extension<br/>your signed-in tabs"] -- "export file" --> IMP["import<br/>check, snapshot, merge, roll back"]
    IMP --> DATA[("your files<br/>~/.omnisave")]
    DATA --> IDX[("SQLite FTS5 index<br/>passages, BM25")]
    IDX --> MCP["MCP server<br/>Claude, ChatGPT, Cursor"]
    IDX --> CLI["command line"]
    IDX --> PAGE["library page"]
    CLI & PAGE -.-> OLL["local model<br/>Ollama"]
```

1. **Collect** in your own browser session: the extension has only the `activeTab` and `scripting` permissions and runs when you click it.
2. **Import** additively: one row per post (links reduced to the post's own id), empty fields filled, nothing deleted, every run checked twice and reversible.
3. **Index** each save as passages of about 900 characters in SQLite FTS5, with Porter stemming and BM25 that weights titles six times the body.
4. **Answer** with the best passage from each matching save, numbered `[n]` with its link, capped so a question costs a few hundred tokens whatever the library's size.

The full design, with diagrams, trade-offs and the privacy model: **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

## Measured

`./omnisave eval` runs 40 labelled questions against 30 made-up saves, on every pull request:

| Questions | Recall@1 | Recall@3 | MRR |
|---|---|---|---|
| All 40 | 88% | 98% | 0.92 |
| 30 direct | 100% | 100% | 1.00 |
| 8 paraphrases | 38% | 88% | 0.60 |

About 1 ms per search and about 400 tokens per answer. Paraphrase is the weak spot of keyword
search, and the place where help is most welcome. Measure your own library with
`./omnisave eval --questions my.jsonl`.

## Why not just use each app's saved list?

| | OmniSave | Each app's own saved list |
|---|---|---|
| One search across five apps | Yes | No |
| Works offline, data stays on your computer | Yes | No |
| Claude or ChatGPT answers from your saves, with citations | Yes, through MCP | No |
| Survives a post being deleted or an account closing | Yes, you keep a copy | No |

## Star history

<a href="https://star-history.com/#Harshodai/OmniSave-AI&Date">
  <img alt="Star history of Harshodai/OmniSave-AI" src="https://api.star-history.com/image?repos=Harshodai/OmniSave-AI&type=Date" width="600">
</a>

Want to help? See [CONTRIBUTING.md](CONTRIBUTING.md). Changes: [CHANGELOG.md](CHANGELOG.md).

The repo also holds the older self-hosted LinkedIn app (`apps/backend`, `apps/frontend`), described at the end.

## OmniSave AI web library

| Platform  | What the date means |
|-----------|---------------------|
| LinkedIn  | Day the post went up |
| Instagram | Day the post went up |
| Substack  | Day it was saved |
| Medium    | Day the story went up |
| X (Likes) | Day the post went up (X gives no liked date) |

**The saves themselves are not in this repo.** Only the code is here. Your data lives in `data/omnisave/`, and the three data files beside the page are in `.gitignore`:

| File | What it holds | Needed for |
|------|---------------|------------|
| `apps/omnisave-web/library.json` | One row per save (title, gist, author, link, dates, topic) | Everything |
| `apps/omnisave-web/fulltext.json` | Full article text for Medium and Substack, keyed by a hash of the link | The reader and Ask (optional) |
| `apps/omnisave-web/posts.json` | LinkedIn post text, Instagram captions and X post text, same keys | The reader and Ask (optional) |
| `apps/omnisave-web/semantic.json` | Word vectors learned from your saves | Search by meaning in Ask (optional) |

```bash
# build library.json from data/omnisave/{linkedin,medium,substack,instagram,x}.json
python3 tools/omnisave/combine.py apps/omnisave-web
# view it
cd apps/omnisave-web && python3 -m http.server 8000
# optional: the word map that lets Ask search by meaning (needs scikit-learn)
python3 tools/omnisave/semantic.py --data data/omnisave --out apps/omnisave-web
# run the tests (also run on every pull request by .github/workflows/tests.yml)
python3 -m unittest discover -s tests -p "test_omnisave_*.py"
```

| Tool | What it does |
|------|--------------|
| `tools/omnisave/sync/collect.js` + `merge.py` | The sync: read new saves from each site's saved list in a signed-in browser, then merge them without duplicates and rebuild |
| `tools/omnisave/sync/run.py` + `docs/SYNC_RUNBOOK.md` | The same sync for an agent, in about a dozen short steps: per-site collectors, one-call merge and rebuild, publish only what changed |
| `tools/omnisave/schema.py` + `sync/safe.py` | The safety net: one data shape checked before and after every sync, a snapshot before it writes, automatic roll back if a check fails or a site shrinks, and a per-site report in `sync-reports/` |
| `tools/omnisave/semantic.py` | Builds `semantic.json`, the word map for search by meaning (latent semantic analysis over your own saves) |
| `tools/omnisave/digest.py` | Writes a weekly digest of new saves as Markdown, from the data files alone |

How each works: [docs/OMNISAVE.md](docs/OMNISAVE.md).

Served as a plain page, the library, search, filters, reader, notes and highlights all work, and reading state is kept in your browser. **Ask (with its research briefs, interview prep and thinking out loud), Claude's dictation and its voice need the page to run as a Claude artifact**, where Claude answers and your state is kept in your private space. Outside one, the mic and read-aloud fall back to the browser's own speech features.

Ask your library: type or say a question, get a streamed answer that cites your saves as [1][2], a strip of source cards above it, and related follow-ups. It's one box: it works out from your words whether you want a quick answer, a research brief, interview prep, help thinking something through or this week's digest, and plain library requests like "show unread" or "duplicates" run straight away. Every answer is kept in Thoughts. Voice uses Claude's dictation and voice inside a Claude artifact, and the browser's speech recognition (Indian English) and voice elsewhere. Full details in [docs/OMNISAVE.md](docs/OMNISAVE.md).

## Self-hosted LinkedIn app

### Features

- 🔄 **Sync & Import** - Load saves collected with the OmniSave Chrome extension
- 📥 **Export Data** - Download full JSON archive (Data Ownership)
- 🏷️ **AI Auto-Labeling** - Local Llama 3.2 via Ollama (No API keys)
- 📄 **Content Fetching** - Retrieves full text/images for truncated posts
- 🌙 **Premium UI** - LinkedIn-style Dark Mode with Masonry/Feed toggle
- 📦 **Optimized Docker** - Single lightweight container for entire stack

### Quick Start (The Reliable Way)

Since LinkedIn requires authentication, we use a **Hybrid Workflow**:
1.  **Export Data** in your own signed-in Chrome with the extension.
2.  **Run App** in Docker to view/analyze.

#### 1. Export Data (Host)
Collect your saved posts with the OmniSave Chrome extension (see `extension/README.md`), then run
`./omnisave import`. The extension reads your own signed-in tab; no cookies or passwords leave the browser.

#### 2. Run App (Docker)
Start the viewer and AI engine.
```bash
docker-compose up -d --build
```

Access at: **http://localhost:3000**

#### 3. Features Guide
- **Sync**: Sidebar -> Tools -> Sync (Import)
- **AI Label**: Sidebar -> Tools -> Auto-Label
- **Fetch Content**: Sidebar -> Tools -> Fetch Content
- **Export**: Sidebar -> Tools -> Export Data

## Project Structure

```
OmniSave-AI/
├── apps/
│   ├── backend/       # FastAPI backend
│   ├── frontend/      # React/Vite frontend
│   └── omnisave-web/  # OmniSave AI web library (static page)
├── tools/             # Export & utility scripts
│   └── omnisave/      # combine.py: builds the web library data
├── docs/            # Documentation
├── data/            # Persistent data
└── .agent/workflows # Agent workflows
```

## Tech Stack

| Component | Technology |
|-----------|------------|
| Backend | FastAPI, PostgreSQL (JSON mode) |
| Frontend | React 18, Vite |
| AI | Ollama (Llama 3.2) |
| Container | Docker (Multi-stage build) |

## Documentation

- [OmniSave AI web library](docs/OMNISAVE.md)
- [API Documentation](docs/API.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Workflows](.agent/workflows/)

## License

MIT, see [LICENSE](LICENSE).
