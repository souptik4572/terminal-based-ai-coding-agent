# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.

## Status

Python project managed with uv. `SPEC.md` is the source of truth for what to build. The agent and all three providers (Ollama, OpenAI, Anthropic) are implemented; the demo transcript (`SPEC.md` section 6) is still to do. `README.md` is the user guide. No linter or test runner has been chosen; when one is added, document its commands below (including how to run a single test).

## Commands

```bash
uv sync                       # install locked dependencies into .venv
uv add <package>              # add a dependency (updates pyproject.toml and uv.lock)
uv run agent.py               # start the agent in this folder, where it works in workpad/ (git-ignored)
uv tool install --editable .  # add the coding-agent command, which works in the folder it is started from
grep WARNING agent.log        # tool calls that failed, were blocked, declined or interrupted
```

`coding-agent` runs the code in this folder, so edits apply the next time it starts. It has its own environment, so run the install command again after changing dependencies.

`.python-version` pins 3.14 for local development; `pyproject.toml` supports 3.13 and up, and `coding-agent` may run on 3.13, so avoid 3.14-only features.

Quick checks that don't call a model, so they cost nothing:

```bash
# Start and quit: catches import and config errors
echo exit | uv run agent.py

# Check a guardrail rule: prints why the command is blocked, or None if it is allowed
uv run python -c 'import guardrail; print(guardrail.check("rm -rf node_modules"))'
```

To test the agent loop, give `Agent` a fake provider: any function `(messages, tools) -> (message, cut_off)` works. Tool calls it returns act on the real workspace, so start it in a temporary folder.

## What is being built

A terminal-only AI coding agent (no GUI) that scaffolds full-stack projects, edits existing code, and runs shell commands across a multi-turn conversation.

## Architecture

For each user prompt, `Agent.handle()` in `agent.py` calls the provider, runs the tool calls in its reply, adds their results to the history, and repeats until a reply has no tool calls or `MAX_STEPS` is reached. Before each call, `Agent.trim()` drops the oldest steps if the history is close to the context limit.

Imports go one way: `agent.py` → `provider.py` → `tools.py` → `guardrail.py`. `config.py` holds settings, limits and colours. `prompt.py` holds the system prompt, which is also what makes the model read a project before editing it; no code enforces that. It ends with facts the model can't know or doesn't check, such as today's date and whether the workspace is empty. These are set once at startup, because the system prompt must not change during a session (see Reasoning replay).

- **Provider interface:** the agent depends only on the function signature and message format documented at the top of `provider.py`. Switching providers must need only a `.env` change, never a code change. `chat_online_provider()` serves both OpenAI (Responses API) and Claude (Messages API).
- **Adding a provider:** write a function with that signature, translate to and from the message format, and register it in `PROVIDERS`. Raise `ProviderError` on failure; other exceptions crash the agent. Add its default model to `config.py`, or it falls back to the Ollama one.
- **Reasoning replay:** online replies are stored verbatim under `raw` and sent back unchanged. Any code that edits earlier messages, the system prompt or the tool list mid-session must also remove `raw` from every message, as `Agent.trim()` does; otherwise Claude returns a 400.
- **Tool results:** every tool call in the history needs a matching `tool` message, even if Ctrl+C stopped it. The `finally` block in `handle()` guarantees this.
- **Adding a tool:** write a function in `tools.py` and add it to `TOOLS` with its schema. Pass every path through `resolve()`. Raise `ValueError` to report a problem back to the model; exceptions other than `ValueError`, `TypeError` and `OSError` crash the agent. `describe()`, used in the terminal and for trimmed history, shows only a `command`, `path` or `query` argument.
- **Tool logging:** `run_tool()` reports every call through `log_tool_call()`, which prints a one-line outcome and writes the full arguments and result to `agent.log`. Log calls that are skipped before `run_tool()` the same way. `run_tool()` works out a command's status from the text `run_command` returns, so change them together.
- **Workspace:** `WORKSPACE` in `config.py` is the folder the agent is started from, or `workpad/` when that is this folder. `ROOT` is always this folder; `.env` and `agent.log` stay here. Shell commands only start in the workspace and are not sandboxed, which is why `run_command` asks for approval.
- **File tools don't ask for approval**, although the workspace may hold the user's own code, so their limits are in code. `resolve()` keeps them inside the workspace and out of any `.env` file the model didn't create, `write_file` doesn't replace a file the model hasn't read or write to a workspace that has files in it before the model has looked there, and `main()` refuses to start in the home folder or above it. Don't leave rules like these to the system prompt: in testing, `qwen3.5:9b` read a `.env` file it was told not to.
- **Web search:** `search_web()` calls Exa's hosted MCP server as one plain HTTP request, so it works the same with every provider. OpenAI and Claude have built-in search, but Ollama does not. Without `EXA_API_KEY`, Exa refuses many searches (5 of 12 in one test), even when they are far apart, but mostly for a few seconds. So it retries after the waits in `SEARCH_WAITS` instead of leaving a gap between searches, which didn't prevent refusals.
- **Blocking commands:** `guardrail.py` lists forbidden shell patterns. `run_command` checks it before the approval question, so "always" cannot skip it. Start a pattern with `CMD` to match a program only where it is run, not where its name appears in other text. When adding a rule, check that ordinary commands (`npm install`, `rm -rf node_modules`) still pass, and update the same category under Safety Rules in `prompt.py`.

## Configuration

`config.py` reads `.env` from this folder at startup, never from the workspace, which may have a `.env` of its own; real environment variables take priority. `AI_PROVIDER` (`ollama` | `openai` | `anthropic`) selects the adapter, `AI_MODEL` the model and `AI_CONTEXT_TOKENS` the context window. Provider-specific variables are `OLLAMA_BASE_URL`, `OPENAI_API_KEY`, and `ANTHROPIC_API_KEY`. `EXA_API_KEY` is optional and raises the limit for web searches.

- The defaults in `config.py` are repeated in `.env.example` and `README.md`; update all three together.
- `.env` values are deliberately not exported to `os.environ`, because commands the model runs inherit it. Using `load_dotenv()` would expose the API keys to them.

## Gotchas

- The Ollama adapter uses the native `/api/chat`, not the `openai` SDK. Ollama's `/v1` endpoint ignores `num_ctx` and loaded the model with only 4096 tokens of context.
- Use `httpx2` for HTTPS requests, not `urllib`. With `urllib`, Python from python.org may be unable to verify certificates, and Exa rejects the request with a 403.
- To work in another folder, use the installed `coding-agent`, not `uv run --project`. `uv run` puts this project's `.venv` first on `PATH`, so commands the model runs would use the agent's Python instead of the project's.
- `.gitignore` excludes `*.log`, `lib/`, `build/`, and `dist/`. The spec's demo logs/transcript deliverable needs another extension (e.g. `.md`), and source code should not go in a directory with one of those names.
