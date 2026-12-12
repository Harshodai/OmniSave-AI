# OmniSave AI

[![Tests](https://github.com/Harshodai/OmniSave-AI/actions/workflows/tests.yml/badge.svg)](https://github.com/Harshodai/OmniSave-AI/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)
![MCP server](https://img.shields.io/badge/MCP-7%20tools-8A2BE2.svg)
![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen.svg)

**Your saved posts from LinkedIn, Medium, Substack, Instagram and X, in one library on your own computer. Search it, ask Claude about it with cited answers, or read it offline.**

You save posts on five apps and find none of them again. OmniSave pulls your own saved lists into one
searchable library that you keep, and lets Claude answer from it with citations instead of guessing.

![OmniSave answering a question from made-up demo saves](docs/assets/demo-ask.svg)

- **With Claude, ChatGPT or any MCP app:** an MCP server with 7 tools, connected with one command. Ask "what did I save about RAG evaluation?" and get an answer that cites your saves, for a couple of thousand tokens.
- **Without Claude:** a command line (`omnisave search`, `ask`, `list`, `digest`) and a library page you serve on your own computer.
- **Collecting:** a small Chrome extension reads your own saved lists from your signed-in tabs and downloads a file. No server, no passwords.
- **Nothing to install:** Python's standard library only.

## Try it in a minute

```bash
git clone https://github.com/Harshodai/OmniSave-AI && cd OmniSave-AI
./omnisave demo && OMNISAVE_DATA=~/.omnisave-demo ./omnisave ask how do I evaluate a RAG system
./omnisave setup all # connects Claude Desktop, Claude Code, Codex, Cursor, VS Code, Windsurf or Gemini CLI
./omnisave setup chatgpt   # the steps for ChatGPT
```

Then collect your own saves with the [Chrome extension](extension/README.md) and run `./omnisave import`.

| | OmniSave | Each app's own saved list |
|---|---|---|
| One search across five apps | Yes | No |
| Works offline, data stays on your computer | Yes | No |
| Claude answers from your saves, with citations | Yes, through MCP | No |
| Survives a post being deleted or an account closing | Yes, you keep a copy | No |

Start here: **[docs/MCP.md](docs/MCP.md)**. The collector: [extension/README.md](extension/README.md). Want to help? See [CONTRIBUTING.md](CONTRIBUTING.md).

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
