# Lessons

## 2027-01-01: YouTube channels as a second source

- An MCP server cannot open a browser or force the host to use one. It can only return instructions, so
  anything "browser" must be worded as steps for the host model, and each host has to be tried for real.
- The page folds saves whose links match after dropping everything past `?`. Every `youtube.com/watch?v=`
  link would have folded into one, so videos are stored as `youtu.be/<id>`.
- `keys.norm` lowercases paths by default. Case-sensitive ids need their own pattern (there and in `digest.py`).
- A read-modify-write on a JSON store must stop when the file is broken. `store.load` returns an empty value
  on bad JSON, which is fine for reading and destroys data if written back.
- A new platform touches `store`, `schema`, `combine`, `digest`, `sync/safe`, `bundle` and the page's `PL`
  list; a platform missing from `PL` is hidden by the page's filter.
- YouTube's transcript panel opened in a signed-out browser even when the player said "Video unavailable".
  The page snapshot of that panel was several times larger than the spoken text.
