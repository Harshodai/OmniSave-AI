# Release checklist (14 December 2026)

Done in code (this branch):

- [x] MCP server, command line, library page server, Chrome extension, demo library, docs
- [x] Tests for all of it on made-up saves; CI runs them on every pull request
- [x] No saves data, article text, cookies or keys anywhere in git history (scanned 2026-12-11)
- [x] MIT `LICENSE` file (added in PR 2)

For the owner to decide or do:

- [ ] Merge PR 2 (`claude/omnisave-audit`), then this PR
- [x] Personal saves counts removed from README.md and the docs (older commits still hold them)
- [ ] Replace the personal Gmail on commit c19ab53 with the GitHub noreply address (steps below),
      run only after PR 2 and this PR are merged
- [ ] Try the extension once on each site (load unpacked) and `./omnisave import` on your Mac
- [ ] Make the repository public
- [ ] After launch: Chrome Web Store listing, pip package, Claude Desktop `.mcpb` file (see docs/MCP.md)

## Replacing the personal email in history

Commit c19ab53 (27 Jan 2026) has `kharshaengineer@gmail.com` as author and committer. These steps
change it to `71887844+Harshodai@users.noreply.github.com`. They rewrite every commit after it,
so every commit id on `main` changes.

What to know first:

- It needs a **force push to `main`**. Anyone with a clone must clone again.
- GitHub keeps the old commits reachable through closed pull requests (`refs/pull/*/head`) and
  cached views until GitHub Support removes them. A brand-new repository with fresh history avoids that.
- Run it only after every open pull request is merged, or their branches will still carry the old commit.

Steps, from a fresh full clone (tried on a copy on 2026-12-11: all 9 commits on `main` rewritten, same files):

```sh
git clone https://github.com/Harshodai/OmniSave-AI.git omnisave-rewrite && cd omnisave-rewrite
git bundle create ../omnisave-backup-$(date +%Y%m%d).bundle --all   # full backup, keep it
git push origin main:refs/heads/backup/pre-email-rewrite             # backup branch on GitHub

git filter-branch --env-filter '
OLD="kharshaengineer@gmail.com"
NEW="71887844+Harshodai@users.noreply.github.com"
if [ "$GIT_AUTHOR_EMAIL" = "$OLD" ]; then export GIT_AUTHOR_EMAIL="$NEW"; fi
if [ "$GIT_COMMITTER_EMAIL" = "$OLD" ]; then export GIT_COMMITTER_EMAIL="$NEW"; fi
' -- main

git log --format='%ae %ce' main | sort -u          # must show only the noreply address
git diff origin/main main --stat                    # must print nothing (same files)
git push --force-with-lease origin main
```

Afterwards: delete the merged `claude/*` branches and, once you're happy, the `backup/pre-email-rewrite`
branch (it still holds the old email). Keep the bundle file offline.
