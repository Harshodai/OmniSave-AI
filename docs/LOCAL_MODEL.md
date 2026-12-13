# Fully local answers with a small model (Ollama)

OmniSave works with no AI at all: `./omnisave ask` prints the best cited passages. If you want
a written answer, and you want it without any cloud model, run a small model on your own
computer with [Ollama](https://ollama.com). Your saves, your questions and the answers never
leave the machine.

What the local model powers:

| Where | Command | What you get |
|---|---|---|
| Terminal | `./omnisave ask --local QUESTION` | A short answer citing your saves as [1][2], then the sources with links |
| Library page | `./omnisave serve --model llama3.2:3b` | Ask, research briefs, interview prep and summaries on the page, answered by your model |

## 1. Install Ollama

- **macOS or Windows:** download the app from [ollama.com/download](https://ollama.com/download) and open it.
- **Linux:** `curl -fsSL https://ollama.com/install.sh | sh`

Ollama runs in the background at `http://127.0.0.1:11434`.

## 2. Pull a small model

```bash
ollama pull llama3.2:3b
```

| Model | Download | Good for |
|---|---|---|
| `llama3.2:3b` (the default) | 2.0 GB | Good answers on most laptops |
| `qwen2.5:3b` | 1.9 GB | Similar size, follows the citation rules well |
| `llama3.2:1b` | 1.3 GB | Older laptops; shorter, plainer answers |
| `qwen2.5:1.5b` | about 1 GB | The smallest that still cites usefully |

Sizes are from the Ollama library pages. Any chat model you have pulled works; a 7B or 8B
model gives better answers if your machine has the memory for it.

## 3. Check and ask

```bash
./omnisave local                                   # Ready: llama3.2:3b on Ollama at http://127.0.0.1:11434
./omnisave ask --local how do I evaluate a RAG system
./omnisave ask --model qwen2.5:3b --platform Medium what did I save about Kafka
```

The answer streams as the model writes it. On the demo library it looks like this (the wording varies by model):

```text
Measure retrieval recall first: if the right passage isn't in the top five, no prompt will
save the answer. Then check faithfulness, that every claim is backed by a cited passage [1].

Sources:
[1] Five ways to evaluate a RAG system https://example.com/demo/rag-evals
```

## 4. The library page with your model

```bash
./omnisave serve --model llama3.2:3b
```

Open `http://127.0.0.1:8765`. Ask now answers with the local model, with the same numbered citations
and source cards as inside Claude. Without `--model`, the page shows the best
passages for each question instead.

## Settings

| Variable | Default | What it does |
|---|---|---|
| `OMNISAVE_MODEL` | `llama3.2:3b` | The model `ask --local` uses when `--model` isn't given |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Where Ollama runs, if not on this computer's default port |

## How it works, and what it costs

1. `find_passages` picks the best passage from each matching save, about 400 tokens, exactly as
   it does for Claude through MCP.
2. If nothing matches, OmniSave says so and doesn't call the model, so a small model has no
   chance to make something up.
3. Otherwise the passages go to Ollama with one rule: answer only from these, cite them as
   [n], say when they don't cover the question, under 200 words. Temperature is 0.2.
4. The sources list with links is added by OmniSave, not written by the model, so every link
   is a real save.

The page reaches Ollama through `/api/sample` on its own local server. That endpoint answers
only this computer's own page (`127.0.0.1` or `localhost` in both `Host` and `Origin`, JSON
body), so another website open in your browser can't use your model.

## When something is off

| You see | Do this |
|---|---|
| `Ollama is not running at http://127.0.0.1:11434` | Open the Ollama app, or run `ollama serve` |
| `llama3.2:3b is not pulled` | `ollama pull llama3.2:3b`, or use one you have with `--model` |
| The answer cites nothing or wanders | Try `qwen2.5:3b` or a 7B model; small models vary in how well they follow rules |
| The page still shows only passages | Start it with `--model`, and open it at `127.0.0.1`, not from the file itself |
