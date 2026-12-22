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

Python project managed with uv. Ollama, OpenAI and Anthropic are all implemented. `SPEC.md` is the source of truth for what to build. No linter or test runner has been chosen; when one is added, document its commands below (including how to run a single test).

## Commands

```bash
uv sync                 # install locked dependencies into .venv
uv add <package>        # add a dependency (updates pyproject.toml and uv.lock)
uv run agent.py         # start the agent; it works in workpad/ (git-ignored)
```

`.python-version` pins 3.14 for local development; `pyproject.toml` supports 3.13 and up, so avoid 3.14-only features.

## What is being built

A terminal-only AI coding agent (no GUI) that scaffolds full-stack projects, edits existing code, and runs shell commands across a multi-turn conversation.

## Architecture required by the spec

- **Provider adapter layer:** one provider-agnostic interface that standardizes chat completions, streaming, and tool/function calling. The rest of the agent depends only on this interface. Switching providers must need only a `.env` change, never a code change.
- **Tools exposed to the model:** file system operations (create directories, read, write/overwrite, list trees) and a shell runner that captures `stdout`/`stderr` so the agent can react to failures.
- **Context manager:** keeps conversation history and scans relevant project files before edits, so follow-ups such as "Now add a login page" modify the right existing files.

Providers are rolled out in order: Ollama (local), then OpenAI, then Anthropic.

## Code layout

`agent.py` holds the agent loop, history trimming and the terminal prompt. It imports `config.py` (settings, limits, colours), `prompt.py` (system prompt), `provider.py` and `tools.py`, which uses `guardrail.py`.

- **Adding a provider:** write a function with the signature documented at the top of `provider.py`, translate to and from the message format described there, and register it in `PROVIDERS`. `chat_online_provider()` serves both OpenAI (Responses API) and Claude (Messages API).
- **Reasoning replay:** online replies are stored verbatim under `raw` and sent back unchanged. Any code that edits earlier messages, the system prompt or the tool list mid-session must also remove `raw` from every message, as `Agent.trim()` does; otherwise Claude returns a 400.
- **Adding a tool:** write a function in `tools.py` and add it to `TOOLS` with its schema. Raise `ValueError` to report a problem back to the model.
- **Tool logging:** `run_tool()` reports every call through `log_tool_call()`, which prints a one-line outcome and writes the full arguments and result to `agent.log`. Log calls that are skipped before `run_tool()` the same way.
- File tools cannot leave `workpad/`. Shell commands only start there and are not sandboxed, which is why `run_command` asks for approval.
- **Blocking commands:** `guardrail.py` lists forbidden shell patterns. `run_command` checks it before the approval question, so "always" cannot skip it. When adding a rule, check that ordinary commands (`npm install`, `rm -rf node_modules`) still pass.

## Configuration

`.env` is loaded at startup. `AI_PROVIDER` (`ollama` | `openai` | `anthropic`) selects the adapter and `AI_MODEL` selects the model (defaults per provider are in `config.py`). `AI_CONTEXT_TOKENS` sets the context window (default 16384 for Ollama, 200000 online). Provider-specific variables are `OLLAMA_BASE_URL`, `OPENAI_API_KEY`, and `ANTHROPIC_API_KEY`. The spec also requires a committed `.env.example` documenting all of these.

## Gotchas

- The Ollama adapter uses the native `/api/chat`, not the `openai` SDK. Ollama's `/v1` endpoint ignores `num_ctx` and loaded the model with only 4096 tokens of context.
- `.gitignore` excludes `*.log`, `lib/`, `build/`, and `dist/`. The spec's demo logs/transcript deliverable needs another extension (e.g. `.md`), and source code should not go in a directory with one of those names.
