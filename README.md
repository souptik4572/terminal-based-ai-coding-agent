# Terminal-Based AI Coding Agent

An AI coding agent that runs entirely in your terminal. Describe what you want to build, and it creates files, edits code, installs dependencies and runs commands. Follow up with requests such as "now add a login page" and it continues from the existing code.

It works with local models through **Ollama**, or with **OpenAI** and **Anthropic (Claude)**. You switch between them in `.env`, without changing code.

## Features

- **Works on real projects:** lists, reads, writes and edits files, and runs shell commands.
- **Multi-turn:** remembers the conversation during a session, and drops the oldest steps when it gets too long.
- **Three providers:** Ollama, OpenAI and Anthropic.
- **Safety checks:** harmful commands are blocked, and every other command needs your approval.
- **Full log:** every tool call is recorded with its arguments, result and duration.

## Requirements

- macOS or Linux
- [uv](https://docs.astral.sh/uv/) (it installs Python for you if needed; the project requires 3.13 or later)
- One of:
  - [Ollama](https://ollama.com/) with a model that supports tool calling
  - An OpenAI API key
  - An Anthropic API key

## Quick start

```bash
git clone https://github.com/souptik4572/terminal-based-ai-coding-agent.git
cd terminal-based-ai-coding-agent
uv sync
cp .env.example .env
```

The default setup uses Ollama. With Ollama running, download the default model (about 6.6 GB) and start the agent:

```bash
ollama pull qwen3.5:9b
uv run agent.py
```

To use OpenAI or Claude instead, edit `.env` first, as described in [Configuration](#configuration).

## Usage

Type a request at the `You:` prompt:

```text
You: Create a notes app in a folder called notes, with an Express API and a plain HTML frontend
You: Add a delete button to each note
```

Each tool call is shown with its outcome:

```text
> write_file notes/server.js
  [ok, 0.0s] Wrote notes/server.js (32 lines)
> run_command cd notes && npm install
  Run this command? [y]es / [N]o / [a]lways this session:
```

| Input                | Effect                                                           |
| -------------------- | ---------------------------------------------------------------- |
| `y`                | Run this command                                                 |
| `n` or Enter       | Don't run it                                                     |
| `a`                | Run it, and stop asking for the rest of the session              |
| `Ctrl+C`           | Stop the current task, or quit if you are at the `You:` prompt |
| `exit` or `quit` | Quit                                                             |

Everything the agent builds goes into `workpad/`, which Git ignores. The conversation isn't saved when you quit, but the files are, so you can ask the agent to continue working on them later.

## Configuration

Settings are read from `.env` at startup. Environment variables with the same name take priority.

| Variable              | Default                                 | Purpose                                 |
| --------------------- | --------------------------------------- | --------------------------------------- |
| `AI_PROVIDER`       | `ollama`                              | `ollama`, `openai` or `anthropic` |
| `AI_MODEL`          | See below                               | Model name                              |
| `AI_CONTEXT_TOKENS` | `16384` for Ollama, `200000` online | Size of the context window              |
| `OLLAMA_BASE_URL`   | `http://localhost:11434`              | Ollama server address, without `/v1`  |
| `OPENAI_API_KEY`    | None                                    | Required for OpenAI                     |
| `ANTHROPIC_API_KEY` | None                                    | Required for Anthropic                  |

If `AI_MODEL` isn't set, the agent uses:

| Provider      | Default model       |
| ------------- | ------------------- |
| `ollama`    | `qwen3.5:9b`      |
| `openai`    | `gpt-6.2-sol`     |
| `anthropic` | `claude-opus-5-6` |

For example, to use Claude:

```env
AI_PROVIDER=anthropic
ANTHROPIC_API_KEY=your_key
```

When you switch providers, change or remove `AI_MODEL` too.

With an online provider, usage is billed to your account, and your prompts, the files the agent reads and command output are sent to that provider. A lower `AI_CONTEXT_TOKENS` limits the cost of long sessions.

## Safety

**Commands run on your computer, not in a sandbox.** Several layers reduce the risk:

1. **File tools** can't access anything outside `workpad/`.
2. **The guardrail** (`guardrail.py`) blocks harmful commands, such as `sudo`, `curl ... | bash`, or deleting files outside the project. Choosing `a` doesn't bypass it.
3. **Approval** is needed for every other command, unless you choose `a`.
4. **The system prompt** tells the model to avoid unsafe actions.

These don't catch everything. The guardrail checks the text of a command, not what a script does when it runs, and a disguised command can get past it. Read each command before you approve it.

Keep API keys in `.env` rather than exporting them in your shell, because commands run by the agent can see exported variables.

### Blocking more commands

Add a pattern and a reason to `BLOCKED` in `guardrail.py`:

```python
(CMD + r"docker\s+system\s+prune\b", "deletes Docker data"),
```

`CMD` makes the rule match only where the program is run, not where its name appears in other text.

## Logs

Every tool call is recorded in `agent.log`. To follow it live, run this in a second terminal:

```bash
tail -f agent.log
```

The log includes the full text of files the agent writes, so check it for private data before sharing it. Git ignores it, and you can delete it when the agent isn't running.

## How it works

The agent sends the conversation to the model, runs the tools it asks for, adds the results to the conversation, and repeats until the model replies without asking for a tool. It stops after 50 model calls per request.

| File             | Role                                             |
| ---------------- | ------------------------------------------------ |
| `agent.py`     | Entry point, agent loop and conversation history |
| `provider.py`  | Connects to Ollama, OpenAI and Anthropic         |
| `tools.py`     | File and shell tools, and tool logging           |
| `guardrail.py` | Blocked command patterns                         |
| `prompt.py`    | System prompt                                    |
| `config.py`    | Settings and limits                              |

To add a provider, write a function that follows the message format described at the top of `provider.py`, then add it to `PROVIDERS`. To add a tool, write a function in `tools.py` and add it to `TOOLS` with its schema.

## Troubleshooting

| Problem                                                   | What to do                                                         |
| --------------------------------------------------------- | ------------------------------------------------------------------ |
| `Lost or no connection to Ollama`                       | Start Ollama and check `OLLAMA_BASE_URL`                         |
| `model '...' not found`                                 | Run `ollama pull <model>`, or correct `AI_MODEL`               |
| `Set OPENAI_API_KEY in .env` (or `ANTHROPIC_API_KEY`) | Add the key for the provider you chose                             |
| `Blocked by guardrail`                                  | Run the command yourself if you trust it, or edit `guardrail.py` |
| The agent forgets earlier steps                           | Raise `AI_CONTEXT_TOKENS`; with Ollama this uses more memory     |

## License

[MIT](LICENSE)
