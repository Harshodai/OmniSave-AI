# OmniSave AI API Documentation

## Overview

OmniSave AI is a self-hosted LinkedIn saved posts manager with local LLM support.

## API Endpoints

### Posts

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/posts` | List all saved posts |
| `GET` | `/api/v1/posts/{id}` | Get single post |
| `POST` | `/api/v1/posts/sync` | Trigger LinkedIn sync |
| `DELETE` | `/api/v1/posts/{id}` | Delete a post |
| `POST` | `/api/v1/posts/{id}/archive` | Archive a post |

### Labels

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/labels` | List all labels |
| `POST` | `/api/v1/labels` | Create a label |
| `PUT` | `/api/v1/labels/{id}` | Update a label |
| `DELETE` | `/api/v1/labels/{id}` | Delete a label |
| `POST` | `/api/v1/posts/{id}/labels` | Assign labels to post |

### AI Features

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/ai/summarize/{id}` | Generate AI summary |
| `POST` | `/api/v1/ai/chat` | RAG chat with posts |
| `POST` | `/api/v1/ai/label` | Auto-label posts |

### Export

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/export` | Export posts (JSON/CSV) |

## Query Parameters

### GET /api/v1/posts

| Parameter | Type | Description |
|-----------|------|-------------|
| `search` | string | Full-text search |
| `labels` | string[] | Filter by labels |
| `author` | string | Filter by author |
| `sort` | string | date_imported, date_posted |
| `order` | string | asc, desc |
| `archived` | boolean | Include archived |
