# Release checklist (14 December 2026)

Done in code (this branch):

- [x] MCP server, command line, library page server, Chrome extension, demo library, docs
- [x] Tests for all of it on made-up saves; CI runs them on every pull request
- [x] No saves data, article text, cookies or keys anywhere in git history (scanned 2026-12-11)
- [x] MIT `LICENSE` file (added in PR 2)

For the owner to decide or do:

- [ ] Merge PR 2 (`claude/omnisave-audit`), then this PR
- [ ] Remove the personal saves counts table from README.md if you don't want your numbers public
- [ ] One commit (c19ab53) carries a personal Gmail address as its author. Either leave it, or rewrite
      history before going public (`git filter-repo --mailmap`), which changes every later commit id
- [ ] Try the extension once on each site (load unpacked) and `./omnisave import` on your Mac
- [ ] Make the repository public
- [ ] After launch: Chrome Web Store listing, pip package, Claude Desktop `.mcpb` file (see docs/MCP.md)
