# Changelog

## Unreleased

- Follow someone from any profile link: LinkedIn, X, Instagram, YouTube, Substack, Medium or a website. `save_post`
  takes up to 50 posts at once, LinkedIn posts and Substack and Medium articles included, understands dates like
  "2d" and "3w", and skips posts you already have even when the link differs.
- `omnisave serve`: the library page no longer comes up empty in browsers that guess its encoding wrong. Its floating Ask/Speak button
  works again.
- Suggestions come from your recent saves. Asked what to learn or build next, apps now call `weekly_digest` for
  the last 31 days instead of searching for those words. The digest shows every
  topic in turn, and includes recent posts from sites that don't record the day you saved them.
- Answers end with the author and link of each save used. `find_passages` says so itself, and names the next
  YouTube step for the channels you chose.
- A topic label no save has no longer hides everything: all topics are searched and the real labels are named.
  `question` and `query` are taken for each other.
- `setup claude` connects Claude Code and Claude Desktop.
- Better matches for long questions: when few saves hold every word, all matches are ranked together. Results
  also say they are the closest few, so an app doesn't claim your saves lack something it hasn't searched for.
- Follow people: `follow_person` (or `omnisave people --add`) gathers what you have by someone, `save_post` keeps
  X and Instagram posts your AI app reads on their profile, and `person` filters every search. `omnisave people
  --corpus` writes it all to `corpus.jsonl`.
- YouTube as a second source: choose channels (`omnisave channels` or ask your app), and after your saves your
  AI app can read a video's transcript in its own browser. Three new tools: `youtube_lookup`,
  `follow_channel`, `save_video`. Notes are stored once per video, searchable like any save, and labelled as
  notes rather than quotes. A partly read video is marked as such. `omnisave videos` lists what was saved.
  OmniSave itself never contacts YouTube.
- Post contents come back reliably. `read_save` and every result line now say what OmniSave holds of a save
  (full text, a paywalled preview, or title and summary only), and the server tells the model not to open a
  post's link in a browser, which fails behind LinkedIn's and Instagram's sign-in.
- A title or post cut through an emoji (half a character) no longer stops the index build or the server's reply.
- `omnisave export` and `omnisave import FILE.zip`: move a whole library between computers. Importing merges
  (new saves added, longer text kept, nothing removed) with a snapshot and roll back. New library zips in
  Downloads are picked up too, and an empty library's answer names the zip to import.
- `omnisave doctor`: checks the library and starts OmniSave the way each connected app's config does, then
  lists what to fix.
- `omnisave remote [--tunnel]`: the read-only tools at a secret web address (MCP Streamable HTTP on
  127.0.0.1), for claude.ai in a browser, the phone apps and ChatGPT on the web.
- `library_stats` warns when most saves lack text, when the library is over a week old, and when a library zip
  in Downloads isn't imported yet.

- `setup antigravity`: connects Google Antigravity (app and IDE) through `~/.gemini/config/mcp_config.json`,
  and `setup all` finds it.
- Apps now check your saves first. `setup` adds a short rule (search OmniSave first, cite the post and its
  author, say when nothing matches) to Claude Code's `~/.claude/CLAUDE.md`, Codex and the ChatGPT desktop
  app's `~/.codex/AGENTS.md`, and Antigravity and Gemini CLI's `~/.gemini/GEMINI.md`, and prints it to paste
  for Claude Desktop and the rest. `--no-rules` skips it. The MCP server's instructions say the same.
- README: "Start with one prompt", a prompt to paste into Claude Code that clones OmniSave, tries it on
  made-up saves with one cited answer, and connects it to the app you pick.
- Steadier with odd input. Every MCP tool and command now answers an empty, missing, wrong-type, huge or
  symbols-only input with a plain message instead of a Python error, and an unknown id is reported as an error.
- `import` skips broken entries in an export (and says how many) instead of stopping, and exits with code 2
  when a file is missing or is not an OmniSave export.
- `read_save` no longer matches a random save for a short word; it takes an id, a full link or a long part of one.
- `setup` reads config files saved with a BOM (Windows Notepad) or with `"mcpServers": null`, and always writes
  an absolute library path.
- `serve` refuses every request that doesn't come from this computer's own page (it already did for Ask), and
  explains a busy port instead of printing a traceback.
- `weekly_digest` takes any number of days without overflowing.

## v0.1.0 (14 December 2026): first public release

OmniSave keeps your saved posts from LinkedIn, Medium, Substack, Instagram and X in one library on your
own computer, and lets Claude answer from it with citations.

**New**

- Checked as a new user on macOS, Windows and Linux: CI follows the README step by step in an empty home
  folder (`tests/newcomer_check.py`). On Windows the MCP server and every file OmniSave reads or writes now
  use UTF-8, so a save with an emoji or symbol no longer stops the server or `import`.
- The library page inside the chat: in apps that show MCP Apps, such as Claude Desktop, `open_library` shows
  the same page as the browser (`./omnisave serve`), loading its data through an app-only tool. Other apps
  keep the 7 tools.
- MCP server with 7 tools for Claude Code and Claude Desktop: `find_passages`, `search_saves`,
  `list_saves`, `read_save`, `library_stats`, `weekly_digest`, `import_saves`. Answers cite your saves and
  cost a couple of thousand tokens.
- Command line that works without Claude: `import`, `search`, `ask`, `list`, `read`, `stats`, `digest`,
  `serve`, `demo`.
- `omnisave setup`: one command connects the MCP server to Claude Desktop, Claude Code, Codex, Cursor,
  VS Code, Windsurf or Gemini CLI, merging into their config files with a backup. `setup chatgpt` adds
  OmniSave to Codex's config, which the ChatGPT desktop app shares (any ChatGPT plan), and prints the
  Secure MCP Tunnel steps for Business, Enterprise and Edu workspaces.
- A clear message, not a stack trace, when Python is older than 3.10.
- Chrome extension that collects your own saved lists from your signed-in tabs, with only the
  `activeTab` and `scripting` permissions. No server, no passwords.
- Library page with search, filters, a reader, notes and a reading queue, served on `127.0.0.1`.
- Full-text search over a local SQLite index, rebuilt on its own when your saves change.
- `./omnisave demo` with made-up saves, so you can try it before collecting anything.
- Fully local answers: `omnisave ask --local` and `omnisave serve --model` use a small model through
  Ollama (default `llama3.2:3b`), with the same numbered citations. See docs/LOCAL_MODEL.md.
- `omnisave eval`: a retrieval benchmark (Recall@1/3/5, MRR, time and tokens per question) on a labelled
  made-up set, or on your own library with your own questions. CI prints it on every pull request.
- docs/ARCHITECTURE.md: how collection, import, the index, retrieval, citations and the MCP server work,
  with diagrams, design trade-offs and the privacy model.

**Safety**

- Every import is checked, merged without duplicates and rolled back if a check fails.
- Python's standard library only. Tests run on Python 3.10 to 3.13, including the MCP server driven by
  the official MCP Python SDK through all seven tools.
- The local model endpoint answers only this computer's own page, so other websites can't use it.

**Removed**

- The old cookie-based LinkedIn export scripts and the self-hosted app's `cookies.json` reading.

**Known limits**

- The extension is installed with Load unpacked until it is on the Chrome Web Store.
- LinkedIn and Instagram give the date a post went up, not the date you saved it. X Likes have no liked date.
- Paywalled Medium and Substack posts keep only the preview you can see.
- Keyword search finds paraphrases less well (38% Recall@1, 88% Recall@3 on the benchmark's paraphrases).
- Some sites' terms, LinkedIn's among them, forbid add-ons that copy data, even your own. See
  [extension/README.md](extension/README.md).
