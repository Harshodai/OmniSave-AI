# Release checklist (14 December 2026)

Done on `main`:

- [x] MCP server, command line, library page server, Chrome extension, demo library, docs
- [x] Tests for all of it on made-up saves; CI runs them on every pull request
- [x] No saves data, article text, cookies or keys anywhere in git history (scanned 2026-12-11)
- [x] MIT `LICENSE` file (added in PR 2)

- [x] Merged the [OmniSave audit (#2)](https://github.com/Harshodai/OmniSave-AI/pull/2),
      [MCP, CLI and collector (#5)](https://github.com/Harshodai/OmniSave-AI/pull/5), and
      [launch polish (#6)](https://github.com/Harshodai/OmniSave-AI/pull/6)
- [x] Personal saves counts removed from README.md, the docs and the web page
- [x] History rewritten on 11 Dec 2026: the personal email is now the GitHub noreply address,
      and the saves counts are gone from every commit

For the owner to decide or do:

- [ ] Try the extension once on each site (load unpacked) and `./omnisave import` on your Mac
- [ ] Make the repository public
- [ ] After launch: Chrome Web Store listing, pip package, Claude Desktop `.mcpb` file (see docs/MCP.md)

## History rewrite (done 11 Dec 2026)

Every commit on `main` was rewritten once before going public: the old personal email became
`71887844+Harshodai@users.noreply.github.com`, and the owner's saves counts were removed from
older versions of the README, the docs and the web page. Commit ids from 27 Jan 2026 onwards changed,
so clone the repository again if you had a copy from before that date.

### Optional: ask GitHub Support to purge the old commits

GitHub's guide, "Removing sensitive data from a repository", says to contact Support through the
GitHub Support portal and give:

- the owner and repository name (`Harshodai/OmniSave-AI`)
- how many pull requests are affected (pull requests 1 to 4)
- the first changed commit (c19ab53, the old id)
- the general kind of data and why it should go (a personal email address and personal usage
  numbers), without pasting the values themselves

Support decides case by case and may decline for data like this, since it says it helps where the
risk can't be reduced another way. Until then the old commits stay reachable only by someone who has
their exact ids.
