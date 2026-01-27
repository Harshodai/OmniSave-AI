---
description: Sync and export LinkedIn saved posts with auto-labeling
---

# LinkedIn Sync Workflow

This workflow exports all LinkedIn saved posts and optionally labels them with AI.

## Prerequisites
- Chrome or Chromium browser
- Active LinkedIn session with cookies in `cookies.json`
- For AI labeling: Ollama running locally

## Method 1: Full Automated Export (Playwright)
// turbo
```powershell
# Run full export - automatically scrolls and captures all posts
py full_export_playwright.py
```

## Method 2: CDP with Open Chrome
If you already have Chrome open with LinkedIn:

1. Close all Chrome windows
2. Start Chrome with debug port:
```powershell
chrome.exe --remote-debugging-port=9222 --remote-allow-origins=* --user-data-dir="C:\temp\chrome-debug"
```
3. Navigate to https://www.linkedin.com/my-items/saved-posts/
4. Run:
// turbo
```powershell
py scrape_all_saved_posts.py
```

## Method 3: Quick Export (Cookies Only)
// turbo
```powershell
# Gets ~20 posts from initial page load (no scrolling)
py export_with_cookies.py
```

## AI Auto-Labeling
After export, run AI labeling with Ollama:
```powershell
# Make sure Ollama is running: ollama serve
py ai_labeler.py
```

## Output
- `all_saved_posts.json` - Exported posts with URNs and URLs
