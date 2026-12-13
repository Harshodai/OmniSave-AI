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

- [x] Old cookie-based scripts and the old app's `cookies.json` reading removed (PR 8)
- [x] Launch kit: badges, demo picture, CONTRIBUTING, SECURITY, CODE_OF_CONDUCT, issue and PR templates,
      CHANGELOG, social preview image, tests on Python 3.10 to 3.13 (PR 8)

- [x] Merged PR 8 (12 Dec 2026)

For the owner to decide or do:

- [ ] Merge PR 9 (how-it-works doc, local Ollama answers, benchmark, ChatGPT through Codex)
- [ ] Delete every branch except `main` (Code > Branches). The old `claude/*` ones hold pre-rewrite commits
- [ ] Try the extension once on each site (load unpacked) and `./omnisave import` on your Mac
- [ ] After launch: Chrome Web Store listing, pip package, Claude Desktop `.mcpb` file (see docs/MCP.md)

## Check it in your own apps (about 5 minutes, on your Mac)

From a fresh clone, so you see what a newcomer sees:

```bash
cd /tmp && git clone https://github.com/Harshodai/OmniSave-AI omnisave-check && cd omnisave-check
python3 --version                    # 3.10 or newer; if not: brew install python
./omnisave demo
OMNISAVE_DATA=~/.omnisave-demo ./omnisave setup claude-desktop
OMNISAVE_DATA=~/.omnisave-demo ./omnisave setup chatgpt
```

1. Quit and reopen **Claude Desktop**. In a new chat, ask: *"What did I save about RAG evaluation? Cite the posts."*
   It should ask to use OmniSave's `find_passages`, then answer with [1] "Five ways to evaluate a RAG system".
2. Quit and reopen the **ChatGPT desktop app**, open Codex, and ask the same question. Same answer expected.
3. Point both back at your real library: `./omnisave setup claude-desktop` and `./omnisave setup chatgpt`
   from your usual clone (no `OMNISAVE_DATA`), then delete `/tmp/omnisave-check` and `~/.omnisave-demo`.

If an app doesn't show OmniSave, `./omnisave setup APP --print` shows exactly what was written where.

## Launch day, 14 December 2026

In this order, all on github.com, or the first one from your own terminal with the GitHub CLI:

```bash
gh repo edit Harshodai/OmniSave-AI \
  --description "Your saved posts from LinkedIn, Medium, Substack, Instagram and X in one local library. MCP server for Claude and ChatGPT with cited answers, or fully local with Ollama." \
  --add-topic mcp,mcp-server,claude,chatgpt,model-context-protocol,ollama,rag,local-first \
  --add-topic bookmarks,read-later,personal-knowledge-management,linkedin,medium,substack,chrome-extension,python \
  --enable-discussions
```

1. **Settings > General**
   - Description: `Your saved posts from LinkedIn, Medium, Substack, Instagram and X in one local library. MCP server for Claude and ChatGPT with cited answers, or fully local with Ollama.`
   - Topics: `mcp`, `mcp-server`, `claude`, `chatgpt`, `model-context-protocol`, `ollama`, `rag`, `local-first`,
     `bookmarks`, `read-later`, `personal-knowledge-management`, `linkedin`, `medium`, `substack`,
     `chrome-extension`, `python`
   - Social preview: upload `docs/assets/social-preview.png`
   - Features: turn on Discussions
2. **Settings > Code security**: turn on Private vulnerability reporting (SECURITY.md points to it).
3. **Settings > General > Danger Zone > Change visibility**: make the repository public.
4. **Releases > Draft a new release**: tag `v0.1.0` on `main`, title `OmniSave AI v0.1.0`, notes from the v0.1.0 part of CHANGELOG.md, then Publish.
5. **Your profile**: pin OmniSave-AI, and add the profile README if you want one.
6. **Share it**: the launch posts drafted for you.

After it's public, check the Insights > Community Standards page: every item should be ticked.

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
