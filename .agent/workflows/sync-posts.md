---
description: Sync and export LinkedIn saved posts with auto-labeling
---

# LinkedIn Sync Workflow

This workflow exports all LinkedIn saved posts and optionally labels them with AI.

## Prerequisites
- Chrome with the OmniSave extension loaded (see `extension/README.md`)
- For AI labeling: Ollama running locally

## Export
1. Open https://www.linkedin.com/my-items/saved-posts/ while signed in.
2. Click the OmniSave icon. A file `omnisave-linkedin-<date>.json` lands in Downloads.
3. Merge it into the library:
```bash
./omnisave import
```

## AI Auto-Labeling
After export, run AI labeling with Ollama:
```powershell
# Make sure Ollama is running: ollama serve
py ai_labeler.py
```

## Output
- `all_saved_posts.json` - Exported posts with URNs and URLs
