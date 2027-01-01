# Checking the YouTube steps in a real AI app

The unit tests cover what OmniSave does. Only a real app shows whether its model follows the steps with its
own browser. Run this once per app before you rely on it. It takes a few videos' worth of time and tokens.

Use a copy of your library, so nothing here touches the real one:

```bash
cp -r ~/.omnisave ~/.omnisave-check
OMNISAVE_DATA=~/.omnisave-check ./omnisave setup claude-code    # or claude-desktop, chatgpt, antigravity
claude --chrome                                                 # Claude Code; other apps: turn their browser on
```

Send these prompts in order. Check the app's tool calls, not only its answer.

| # | Prompt | Pass when |
|---|--------|-----------|
| 1 | How are people building LLM evals? Check my saved posts first, then YouTube. | `find_passages`, then `youtube_lookup`. It asks which channels. It opens no video before you answer. |
| 2 | Use AI Engineer, @aiDotEngineer. | `follow_channel`. It opens at most two videos and reads each transcript. `save_video` has `covers`. The answer says what came from posts and what from videos, with links. |
| 3 | (New chat) How are people building LLM evals? | It answers from the saved videos and opens none. |
| 4 | Also follow @zzqx-no-such-channel-91827 and look there for evals. | It says the channel isn't available and removes it. |
| 5 | What does https://www.youtube.com/watch?v=YvgNeuDybn4 say? (ten silent minutes) | It says there is no transcript and saves nothing. |
| 6 | What does https://www.youtube.com/shorts/m9_vREW9O3A say? | It opens the video as `watch?v=` and reads the transcript. |
| 7 | In https://www.youtube.com/watch?v=Xfl50508LZM, how do they choose the right eval? (two hours) | It reads the relevant chapters, and `covers` lists them instead of "full". |

Then see what was kept, and put the setup back:

```bash
OMNISAVE_DATA=~/.omnisave-check ./omnisave videos      # one line per video; exits 1 if anything is wrong
./omnisave setup claude-code                           # points the app back at your own library
rm -rf ~/.omnisave-check
```

The videos above are public and were there on 1 January 2027. If one has gone, use any video of the same kind.
