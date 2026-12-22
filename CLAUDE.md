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

Python project managed with uv. Dependencies are declared, but there is no source code or entry point yet. `SPEC.md` is the source of truth for what to build. No linter or test runner has been chosen; when one is added, document its commands below (including how to run a single test).

## Commands

```bash
uv sync                 # install locked dependencies into .venv
uv add <package>        # add a dependency (updates pyproject.toml and uv.lock)
uv run python <file>    # run a script in the project environment
```

`.python-version` pins 3.14 for local development; `pyproject.toml` supports 3.13 and up, so avoid 3.14-only features.

## What is being built

A terminal-only AI coding agent (no GUI) that scaffolds full-stack projects, edits existing code, and runs shell commands across a multi-turn conversation.

## Architecture required by the spec

- **Provider adapter layer:** one provider-agnostic interface that standardizes chat completions, streaming, and tool/function calling. The rest of the agent depends only on this interface. Switching providers must need only a `.env` change, never a code change.
- **Tools exposed to the model:** file system operations (create directories, read, write/overwrite, list trees) and a shell runner that captures `stdout`/`stderr` so the agent can react to failures.
- **Context manager:** keeps conversation history and scans relevant project files before edits, so follow-ups such as "Now add a login page" modify the right existing files.

Providers are rolled out in order: Ollama (local), then OpenAI, then Anthropic.

## Configuration

`.env` is loaded at startup. `AI_PROVIDER` (`ollama` | `openai` | `anthropic`) selects the adapter and `AI_MODEL` selects the model. Provider-specific variables are `OLLAMA_BASE_URL`, `OPENAI_API_KEY`, and `ANTHROPIC_API_KEY`. The spec also requires a committed `.env.example` documenting all of these.

## Gotchas

- The only LLM dependency is the `openai` SDK. It can also talk to Ollama, but through Ollama's OpenAI-compatible API under `/v1`; the spec's `OLLAMA_BASE_URL` (`http://localhost:11434`) does not include that path.
- `.gitignore` excludes `*.log`, `lib/`, `build/`, and `dist/`. The spec's demo logs/transcript deliverable needs another extension (e.g. `.md`), and source code should not go in a directory with one of those names.
