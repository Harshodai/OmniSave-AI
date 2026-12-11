# OmniSave daily sync: the agent runbook

Everything a sync run needs is here. Don't read the code, the task notes or old reports: the
commands below print what you need. Aim for about 20 tool calls in all.

`APP=/mnt/project-files/omnisave/app` (made by `run.py setup` from the repo; data is the folder above it).

1. `python3 $APP/tools/omnisave/sync/run.py snippets`
   One line per site: its page and its collector file. `cat` one collector at a time as you get to it.
2. In Chrome on the computer that is signed in to all five sites (on 2026-12-07 that was the browser
   named "Browser 2", deviceId b2c28474…; names can swap, so check the deviceId): open one tab.
   For each site:
   - Navigate to its page on its own call (a browser batch can't act on a page after navigating).
   - Run its collector with the page-script tool, exactly as written. It answers in one short line.
   - `OSPENDING …`: run `await OMNI.wait(40)` again in the same tab, then `OMNI.show()`.
   - `OSREADY …`: the results are now written on the page. Read them with the page-text tool
     (the page-script tool cuts its answer at about 1,000 characters, so never read results with it).
   - Save what the page text shows between `OSBEGIN` and `OSEND`, unchanged, with
     `python3 $APP/tools/omnisave/sync/run.py save <<'EOF'` … `EOF`.
   - Signed out on the first site: switch to the other connected browser once, then carry on.
   No screenshots, no other addresses. If a site fails twice, skip it and say so.
   If a block is mostly saves you already have (for example X reading its whole list), you can
   rebuild those `{"key","url"}` lines from library.json instead of copying them: check the block's
   length against the page's before saving.
3. `python3 $APP/tools/omnisave/sync/run.py ingest`
   Reads sync/results.jsonl (or `--transcript FILE`), merges (with snapshot and roll back),
   rebuilds the page files, and prints: one line per site, `!` warnings, the totals, and which page
   files changed with the exact publish command. The results file is removed after a good merge.
4. Only if page files changed: list the library page artifact's files first (a new session must
   read before it overwrites), publish with the printed `file_path` and `files`, then
   `python3 $APP/tools/omnisave/sync/run.py published`.
5. Close your tab. Report in one or two sentences: new saves per site, any `!` warning, and that the
   page is updated. Add one dated line to the project memory.

After code changes in the repo, run `python3 tools/omnisave/sync/run.py setup` from the checkout
to refresh `$APP`, the page copy and the weekly digest's copy of digest.py.
