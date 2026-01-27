# LocalMash

**Open-source LinkedIn Saved Posts Manager with Local LLM Support**

A privacy-first alternative to LinkedMash.com that stores your data locally and uses Ollama for AI features.

## Features

- 🔄 **Sync & Import** - Fetch new posts directly from LinkedIn (using cookies)
- 📥 **Export Data** - Download full JSON archive (Data Ownership)
- 🏷️ **AI Auto-Labeling** - Local Llama 3.2 via Ollama (No API keys)
- 📄 **Content Fetching** - Retrieves full text/images for truncated posts
- 🌙 **Premium UI** - LinkedIn-style Dark Mode with Masonry/Feed toggle
- 📦 **Optimized Docker** - Single lightweight container for entire stack

## Quick Start (The Reliable Way)

Since LinkedIn requires authentication, we use a **Hybrid Workflow**:
1.  **Export Data** on your host machine (handles login/CAPTCHAs).
2.  **Run App** in Docker to view/analyze.

### 1. Export Data (Host)
Double-click **`run_export.bat`** in the project folder.
- Does NOT require running python manually.
- Automatically launches Chrome in debug mode.
- Connects to your session and saves `all_saved_posts.json`.

### 2. Run App (Docker)
Start the viewer and AI engine.
```bash
docker-compose up -d --build
```

Access at: **http://localhost:3000**

### 3. Features Guide
- **Sync**: Sidebar -> Tools -> Sync (Import)
- **AI Label**: Sidebar -> Tools -> Auto-Label
- **Fetch Content**: Sidebar -> Tools -> Fetch Content
- **Export**: Sidebar -> Tools -> Export Data

## Project Structure

```
LocalMash/
├── apps/
│   ├── backend/     # FastAPI backend
│   └── frontend/    # React/Vite frontend
├── tools/           # Export & utility scripts
├── docs/            # Documentation
├── data/            # Persistent data
└── .agent/workflows # Agent workflows
```

### 4. Advanced: Manual Browser Export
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

- [API Documentation](docs/API.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Workflows](.agent/workflows/)

## License

MIT
