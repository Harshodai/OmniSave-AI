# OmniSave AI Architecture

## Overview

OmniSave AI is structured as a monorepo following Agentic AI SDLC standards.

```
OmniSave-AI/
├── apps/
│   ├── backend/          # FastAPI backend
│   │   ├── src/
│   │   │   ├── api/      # API routes
│   │   │   ├── core/     # Database, config
│   │   │   ├── models/   # Pydantic models
│   │   │   └── services/ # Business logic
│   │   └── tests/
│   │
│   └── frontend/         # React/Vite frontend
│       └── src/
│           ├── components/
│           ├── pages/
│           ├── hooks/
│           └── api/
│
├── tools/                # CLI scripts
│   ├── full_export_playwright.py
│   ├── ai_labeler.py
│   └── extract_cookies_cdp.py
│
├── docs/                 # Documentation
├── data/                 # Persistent data
└── .agent/workflows/     # Agent workflows
```

## Backend Stack

- **FastAPI** - REST API
- **SQLite** - Database (FTS5 for search)
- **Ollama** - Local LLM inference
- **Playwright** - Browser automation

## Frontend Stack

- **React 18** - UI framework
- **Vite** - Build tool
- **CSS** - Styling (dark theme)

## Data Flow

```mermaid
flowchart LR
    LinkedIn --> Playwright --> SQLite
    SQLite --> FastAPI --> React
    SQLite --> Ollama --> Labels
```
