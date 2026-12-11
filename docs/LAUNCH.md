# Release checklist (14 December 2026)

Done in code (this branch):

- [x] MCP server, command line, library page server, Chrome extension, demo library, docs
- [x] Tests for all of it on made-up saves; CI runs them on every pull request
- [x] No saves data, article text, cookies or keys anywhere in git history (scanned 2026-12-11)
- [x] MIT `LICENSE` file (added in PR 2)

For the owner to decide or do:

- [ ] Merge PR 2 (`claude/omnisave-audit`), then this PR
- [x] Personal saves counts removed from README.md, the docs and the web page
- [x] History rewritten on 11 Dec 2026: the personal email is now the GitHub noreply address,
      and the saves counts are gone from every commit
- [ ] Try the extension once on each site (load unpacked) and `./omnisave import` on your Mac
- [ ] Make the repository public
- [ ] After launch: Chrome Web Store listing, pip package, Claude Desktop `.mcpb` file (see docs/MCP.md)

## History rewrite (done 11 Dec 2026)

Every commit on `main` was rewritten once before going public: the old personal email became
`71887844+Harshodai@users.noreply.github.com`, and the owner's saves counts were removed from
older versions of the README, the docs and the web page. Commit ids from 27 Jan 2026 onwards changed,
so clone the repository again if you had a copy from before that date.

