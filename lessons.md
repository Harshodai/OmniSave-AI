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

## 2027-01-01: asking real questions through Claude Code

- Doctor and the unit tests passed while the answers were still wrong. Only fresh `claude -p` runs with plain
  questions, reading the tool calls as well as the answer, showed it. Ask in words that never mention OmniSave.
- "What should I learn next?" was turned into a keyword search for those words, and old random matches were
  presented as themes. A question about the library as a whole needs its own tool, named in that tool's description.
- The text of a tool's result beats the server's instructions. "Cite them as [n]" in the result won over "with
  author and link" in the instructions, so no answer had a link. Put the rule in the result it applies to.
- A conditional hint ("if it asks how, call youtube_lookup") was ignored. Naming the channels the user chose and
  calling it the next step got the call in one of two runs, and only an offer in the other. It is the model's choice.
- Models invent filter values. An unknown topic label returned nothing, and the app then said nothing was saved on
  a subject with over a hundred matches. Drop a filter that matches no save, and say so.
- An answer grouped by topic and then cut to a length showed only the biggest topic, so every suggestion was about
  it. Take one item per topic in turn before cutting, and say how many are left out.
- Six passages were read as the whole library: "no save covers Spark", with over a hundred such posts saved. The
  result now says it shows the closest few. Two or three words found far better posts than the full sentence.
- Posts holding every word of a long query were ranked before all others, so a long off-topic text won. Rank all
  matches together when few hold every word. The made-up benchmark did not show this; a real library did.
- Models guess argument names when two neighbouring tools differ (`query`, `question`). Accept both.
- A host can shorten a tool result before the model reads it (one plugin kept about the first 1,800 characters), so
  the rules that matter go in the first line.
- Dates printed with `toISOString()` in a test made correct local midnights look a day early east of UTC.
- Adding a tool breaks the count in `tests/js/mcp_app_host.test.mjs`. Python tests alone don't show it. It takes
  the Python to use from `PYTHON`.
- Runs differ. The same prompt gave links in some answers and not in others, so repeat before calling it fixed.
- Saying "these sites are not counted" left most of a library out of every suggestion. Use the day it was posted
  when the day it was saved is unknown, and mark it.
- A stored link that ends mid-word gets "completed" by the model into one that doesn't exist. Say to copy it exactly.

## 2027-01-01: testing as a new user before merging

- `serve` sent the page with no charset, so a browser that guessed wrong crashed its script and showed an empty
  library. Fetching the page and checking its text passed. Open the page in a browser and read its console.
- Commits made with a local git identity publish that email. Check `git log --format='%ae %ce'` before pushing.
- Import had no lock while the save tools did. A lock only helps when every writer takes it.

## 2027-01-01: adding someone from a profile link

- LinkedIn's activity page no longer holds a post's own link. It is only behind "Copy link to post". Keep the text
  first, and tell posts apart by it.
- The same post arrives with different links or none, so match by author and opening text as well as by link.
- A model may decline to copy many of someone's posts in full. Offer a summary, labelled as one, rather than wording
  that pushes it. The same request copied 15 posts in one run and none in another.
- "Older ones" was read as older than the oldest save of any kind. Say where the last round stopped.
- Steps in a tool's answer should say when to start: without it the app added the person and then asked.
- Adding a link before knowing the name made a second copy of someone already followed. Join them once the name is
  read, unless both have an account on the same site.
- Blogs and newsletters often sit on their own domain. Recognise them by the link's shape and the stated author.
