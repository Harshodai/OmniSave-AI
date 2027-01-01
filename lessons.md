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

## 2027-01-01: testing the YouTube steps on real videos

- Two AI apps run two MCP server processes on one library. Read-modify-write without a lock lost videos (8
  saves at once kept 5) and shared a temp file name. Lock the write and use `mkstemp`.
- A save needs to say how much of the source it holds. Without it a first partial read counted as the video
  being read, and the fuller notes were refused.
- A Shorts page has no transcript panel; the same video opened as `watch?v=` does.
- A two-hour talk's transcript panel was about 505,000 characters of page snapshot. Instructions have to
  allow reading part of a video.
- Unit tests with tidy made-up input passed while all of the above were broken. Try real pages, bad input and
  two writers before calling a feature done.
