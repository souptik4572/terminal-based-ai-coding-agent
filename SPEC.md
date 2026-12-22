# SPEC: Terminal-Based AI Coding Agent

## 1. Overview

Build a command-line (CLI) AI Coding Agent designed for full-stack software development. The agent operates strictly within the terminal, enabling users to initialize projects, write frontend and backend code, run shell commands, and iteratively add features through conversational follow-up prompts.

## 2. Core Requirements

* **CLI-Only Interface:** Must run entirely in the terminal (no GUI).

* **Full-Stack Project Generation:**
  * Scaffold directories and files.
  * Write both frontend and backend code into the appropriate files.

* **Command Execution:**
  * Execute terminal commands such as `pip install`, `npm install`, `npm run build`, etc.

* **Iterative Development & Context Awareness:**
  * Support multi-turn follow-up prompts (e.g., *"Now add a login page"*).
  * Read and parse existing project files to understand the current codebase.
  * Determine where changes belong and safely modify or create files accordingly.

* **Multi-Provider AI Support (Plug-and-Play via `.env`):**
  * Use a generic, provider-agnostic LLM interface so new AI models and providers can be added or swapped with minimal effort.
  * **Phased Provider Rollout:**
    1. **Phase 1 – Local Models:** Ollama (for local, offline development).
    2. **Phase 2 – OpenAI:** GPT models via the OpenAI API.
    3. **Phase 3 – Anthropic:** Claude models via the Anthropic API.
  * **Environment-Driven Configuration:** Providers, models, and credentials are configured in a `.env` file. On startup, the terminal agent automatically reads `.env` and dynamically invokes the configured provider without requiring code changes.

## 3. Environment Configuration (`.env`)

The agent should load settings from a `.env` file at runtime to determine which provider adapter to initialize:

```env
# Active Provider: ollama | openai | anthropic
AI_PROVIDER=ollama
AI_MODEL=qwen2.5-coder

# Phase 1: Ollama (Local)
OLLAMA_BASE_URL=http://localhost:11434

# Phase 2: OpenAI
OPENAI_API_KEY=your_openai_api_key

# Phase 3: Anthropic (Claude)
ANTHROPIC_API_KEY=your_anthropic_api_key
```

## 4. Recommended Agent Capabilities (Tools)

To meet the requirements, the agent should have access to the following core functions:

1. **File System Operations:** Create directories, read files, write/overwrite files, and list directory trees.
2. **Shell Runner:** Execute system commands and capture `stdout`/`stderr` to handle errors or confirm success.
3. **Context Manager:** Maintain conversation history and scan relevant project files before making edits.
4. **Provider Adapter Layer:** A unified abstraction layer that reads `AI_PROVIDER` and `AI_MODEL` from `.env` and standardizes chat completions, streaming responses, and tool/function calling across all supported providers.

## 5. Target Workflow

1. **Configure `.env`:** User sets `AI_PROVIDER`, `AI_MODEL`, and the corresponding endpoint/API key in the `.env` file.
2. **Launch Agent:** User starts the terminal agent, which automatically loads `.env` and initializes the configured provider.
3. **Initialize:** User prompts the agent to create a new full-stack app.
4. **Scaffold & Install:** Agent generates the folder structure, writes initial code, and runs dependency installation commands.
5. **Iterate:** User requests a new feature or fix via a follow-up prompt.
6. **Update:** Agent inspects existing files, plans the update, modifies/creates the necessary files, and runs build/test commands if needed.

## 6. Deliverables

* **Working Application:** A functional, terminal-based AI Agent script or CLI tool with `.env`-driven, plug-and-play provider support.
* **Sample `.env.example`:** A template environment file documenting all supported provider variables.
* **Demo / Sample Logs:** A recorded demo or transcript demonstrating:
  1. Initial project creation.
  2. Adding a new feature via a follow-up prompt.
  3. Executing installation and build commands.
  4. Switching between AI providers by updating `.env` (e.g., Ollama, OpenAI, Claude).