# OmniSave daily sync: the agent runbook

Everything a sync run needs is here. Don't read the code, the task notes or old reports: the
commands below print what you need. Aim for about 12 tool calls in all.

`APP=/mnt/project-files/omnisave/app` (made by `run.py setup` from the repo; data is the folder above it).

1. `python3 $APP/tools/omnisave/sync/run.py snippets && cat /mnt/project-files/omnisave/sync/snippets/*.js`
   One line per site (its page and its collector), then the five collectors.
2. In Chrome on the computer that is signed in to all five sites: open one tab. For each site, in
   one browser batch: navigate to its page, wait 3 seconds, run its collector with the page-script
   tool, exactly as written. The call returns the result as `OSBEGIN … OSEND` text.
   - `OSPENDING …`: run `await OMNI.wait(40)` in the same tab.
   - "… parts: OMNI.cpart(1) and on": run `OMNI.cpart(1)` (and so on) in the same tab.
   - Signed out on the first site: switch to the other connected browser once, then carry on.
   No screenshots, no page text, no other addresses. If a site fails twice, skip it and say so.
3. `python3 $APP/tools/omnisave/sync/run.py ingest`
   Finds those results in this session's transcript, merges them (with snapshot and roll back),
   rebuilds the page files, and prints: one line per site, `!` warnings, the totals, and which page
   files changed with the exact publish command.
4. Only if page files changed: read the changed paths of the library page artifact first (a new
   session must read before it overwrites), publish with the printed `file_path` and `files`, then
   `python3 $APP/tools/omnisave/sync/run.py published`.
5. Close your tab. Report in one or two sentences: new saves per site, any `!` warning, and that the
   page is updated. Add one dated line to the project memory.

After code changes in the repo, run `python3 tools/omnisave/sync/run.py setup` from the checkout
to refresh `$APP`, the page copy and the weekly digest's copy of digest.py.
