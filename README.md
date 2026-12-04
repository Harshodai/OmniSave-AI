# OmniSave AI

**Your saved posts from LinkedIn, Medium, Substack and Instagram, in one place you can search, ask and listen to.**

OmniSave AI (formerly LocalMash) has two parts:

1. **OmniSave AI web library** (`apps/omnisave-web/`): a single static page with every save from all four platforms, filters, and a Perplexity-style "Ask your library" box with numbered sources, inline citations, related questions, voice questions, a Think aloud mode with a private Thoughts history, and read-aloud answers. See [docs/OMNISAVE.md](docs/OMNISAVE.md).
2. **Self-hosted LinkedIn app** (`apps/backend`, `apps/frontend`): a privacy-first LinkedIn saved posts manager that stores data locally and uses Ollama for AI features. Details below.

## OmniSave AI web library

| Platform  | Saves | What the date means |
|-----------|------:|---------------------|
| LinkedIn  | 2,318 | How long ago the post went up (approximate) |
| Instagram | 1,389 | Day the post went up |
| Substack  |   984 | Day it was saved |
| Medium    |   242 | Day the story went up |
| **Total** | **4,933** | Collected Dec 4, 2026 |

**The saves themselves are not in this repo.** Only the code is here; `data/omnisave/` and `apps/omnisave-web/library.json` are in `.gitignore`.

```bash
# build the library from data/omnisave/platforms/*.json
python3 tools/omnisave/combine.py apps/omnisave-web
# view it
cd apps/omnisave-web && python3 -m http.server 8000
```

Ask your library: type or say a question, get a streamed answer that cites your saves as [1][2], a strip of source cards above it, and related follow-ups. Think aloud lets you talk freely: Claude works out whether you want an answer, connections, a summary, a plan or a reflection, answers from your saves, and keeps it in Thoughts. Voice uses Claude's dictation and voice inside a Claude artifact, and the browser's speech recognition (Indian English) and voice elsewhere. Full details in [docs/OMNISAVE.md](docs/OMNISAVE.md).

## Self-hosted LinkedIn app

### Features

- 🔄 **Sync & Import** - Fetch new posts directly from LinkedIn (using cookies)
- 📥 **Export Data** - Download full JSON archive (Data Ownership)
- 🏷️ **AI Auto-Labeling** - Local Llama 3.2 via Ollama (No API keys)
- 📄 **Content Fetching** - Retrieves full text/images for truncated posts
- 🌙 **Premium UI** - LinkedIn-style Dark Mode with Masonry/Feed toggle
- 📦 **Optimized Docker** - Single lightweight container for entire stack

### Quick Start (The Reliable Way)

Since LinkedIn requires authentication, we use a **Hybrid Workflow**:
1.  **Export Data** on your host machine (handles login/CAPTCHAs).
2.  **Run App** in Docker to view/analyze.

#### 1. Export Data (Host)
Double-click **`run_export.bat`** in the project folder.
- Does NOT require running python manually.
- Automatically launches Chrome in debug mode.
- Connects to your session and saves `all_saved_posts.json`.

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

#### 4. Advanced: Manual Browser Export
If you prefer seeing the browser open and scroll:
```bash
# Script located in tools/ folder
python tools/full_export_playwright.py
```
*Note: Requires `pip install playwright` locally. The "Sync" button in the app does this automatically in the background.*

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

MIT
