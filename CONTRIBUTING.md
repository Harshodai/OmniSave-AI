# Contributing to OmniSave AI

Thanks for helping. OmniSave is small on purpose, so a few rules keep it that way.

## Ground rules

- **Standard library only** for everything under `tools/omnisave/` and `omnisave`. Someone should be able to
  clone the repo and run it with nothing to install. (`semantic.py` may use scikit-learn when it is there.)
- **Your own data only.** The collector reads the signed-in user's own saved lists, from their own tab.
  Pull requests that add password handling, cookie export, a server that logs in for people, or bulk
  collecting of other people's profiles will be closed. Following someone is different: the user's own AI app
  reads that person's recent posts in the user's browser, a few at a time, and OmniSave only keeps them.
- **No real saves in the repo.** Tests and examples use made-up posts (see `./omnisave demo`). Never commit
  a real export, article text, cookies or keys.

## Set up

```bash
git clone https://github.com/Harshodai/OmniSave-AI && cd OmniSave-AI
./omnisave demo
OMNISAVE_DATA=~/.omnisave-demo ./omnisave search rag
```

## Before you open a pull request

```bash
python3 -m unittest discover -s tests -p "test_omnisave_*.py"
node --check tools/omnisave/sync/collect.js && node --check extension/popup.js
python3 tests/newcomer_check.py      # the README, step by step, in an empty home folder
```

CI runs the same on Python 3.10 to 3.13, and the newcomer check on macOS, Windows and Linux. Add a test for any change in behaviour.

## When a site changes

Sites change their pages and APIs often, so a collector breaking is the most common issue. If you fix one:

1. Change `tools/omnisave/sync/collect.js` and copy it to `extension/collect.js` (a test checks they match).
2. Keep the pace close to a person scrolling, about a page a second.
3. Say in the pull request which page you tested on and on what date.

## Where things are

| Path | What it is |
|------|-----------|
| `omnisave`, `tools/omnisave/cli.py` | The command line |
| `tools/omnisave/mcp_server.py`, `api.py` | The MCP server and its tools |
| `tools/omnisave/youtube.py` | Chosen channels and saved video notes. It never contacts YouTube |
| `tools/omnisave/sync/` | The collector, merge and safety checks |
| `extension/` | The Chrome extension |
| `apps/omnisave-web/` | The library page |
| `apps/backend`, `apps/frontend` | The older self-hosted LinkedIn app |

By contributing you agree that your work is released under the [MIT License](LICENSE).
