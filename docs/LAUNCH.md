# Release checklist (14 December 2026)

Done in code (this branch):

- [x] MCP server, command line, library page server, Chrome extension, demo library, docs
- [x] Tests for all of it on made-up saves; CI runs them on every pull request
- [x] No saves data, article text, cookies or keys anywhere in git history (scanned 2026-12-11)
- [x] MIT `LICENSE` file (added in PR 2)

For the owner to decide or do:

- [ ] Merge PR 2 (`claude/omnisave-audit`), then this PR
- [x] Personal saves counts removed from README.md, the docs and the web page
- [ ] Rewrite history once (steps below), only after PR 2 and this PR are merged: the personal Gmail
      on commit c19ab53 becomes the GitHub noreply address, and the saves counts leave every older commit
- [ ] Try the extension once on each site (load unpacked) and `./omnisave import` on your Mac
- [ ] Make the repository public
- [ ] After launch: Chrome Web Store listing, pip package, Claude Desktop `.mcpb` file (see docs/MCP.md)

## Rewriting history before going public

One pass fixes two things in every commit on `main`:

- Commit c19ab53 (27 Jan 2026) has `kharshaengineer@gmail.com` as author and committer. It becomes
  `71887844+Harshodai@users.noreply.github.com`.
- Older versions of README.md, docs/OMNISAVE.md, docs/MCP.md and the web page carry the owner's
  saves counts. `tools/release/strip_counts.py` takes them out, and `--check` proves none are left.

Every commit id from c19ab53 onwards changes. The files at the tip of `main` stay the same.

What to know first:

- It needs a **force push to `main`**. Anyone with a clone must clone again.
- Run it only after every open pull request is merged, or their branches will still carry the old commits.
- GitHub keeps the old commits reachable by their ids, through closed pull requests (`refs/pull/*/head`,
  which can't be pushed to) and cached views. See the optional Support request below.

Steps, from a fresh full clone (tried on a copy of the 28 commits in this branch on 2026-12-11:
email replaced, counts gone from all 28, same files at the tip):

```sh
git clone https://github.com/Harshodai/OmniSave-AI.git omnisave-rewrite && cd omnisave-rewrite
git bundle create ../omnisave-backup-$(date +%Y%m%d).bundle --all   # full backup, keep it offline
git push origin main:refs/heads/backup/pre-rewrite                   # backup branch on GitHub
cp tools/release/strip_counts.py /tmp/strip_counts.py               # older commits don't have it

git filter-branch --env-filter '
OLD="kharshaengineer@gmail.com"
NEW="71887844+Harshodai@users.noreply.github.com"
if [ "$GIT_AUTHOR_EMAIL" = "$OLD" ]; then export GIT_AUTHOR_EMAIL="$NEW"; fi
if [ "$GIT_COMMITTER_EMAIL" = "$OLD" ]; then export GIT_COMMITTER_EMAIL="$NEW"; fi
' --tree-filter 'python3 /tmp/strip_counts.py' -- main

git log --format='%ae %ce' main | sort -u          # the Gmail address must not appear
for c in $(git rev-list main); do git checkout -q $c && python3 /tmp/strip_counts.py --check || echo "counts left in $c"; done
git checkout -q main
git diff origin/main main --stat                    # must print nothing (same files at the tip)
git push --force-with-lease origin main
```

Afterwards: delete the merged `claude/*` branches and, once you're happy, the `backup/pre-rewrite`
branch (it still holds the old email and counts). Keep the bundle file offline.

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
