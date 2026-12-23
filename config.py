"""Settings from .env and the environment, plus fixed limits."""

import logging
import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"

# The agent works in the folder it is started from. In its own folder it uses
# workpad/ instead, so the model cannot read the API keys or change the agent.
WORKSPACE = Path.cwd()
if WORKSPACE.samefile(ROOT):
    WORKSPACE = ROOT / "workpad"
WORKSPACE_EMPTY = not any(WORKSPACE.glob("[!.]*"))  # at the start; hidden files do not count

# Real environment variables win over .env. The values are deliberately not
# exported to os.environ, so commands the model runs cannot see API keys.
CONFIG = {**dotenv_values(ENV_FILE), **os.environ}

AI_PROVIDER = CONFIG.get("AI_PROVIDER") or "ollama"
AI_MODEL = CONFIG.get("AI_MODEL") or {
    "openai": "gpt-6.2-sol",
    "anthropic": "claude-opus-5-6",
}.get(AI_PROVIDER, "qwen3.5:9b")
OLLAMA_BASE_URL = CONFIG.get("OLLAMA_BASE_URL") or "http://localhost:11434"
OPENAI_API_KEY = CONFIG.get("OPENAI_API_KEY") or None
ANTHROPIC_API_KEY = CONFIG.get("ANTHROPIC_API_KEY") or None
EXA_API_KEY = CONFIG.get("EXA_API_KEY") or None  # optional: web search also works without it
CONTEXT_TOKENS = int(CONFIG.get("AI_CONTEXT_TOKENS") or (16384 if AI_PROVIDER == "ollama" else 200_000))

MAX_STEPS = 50  # model calls per user prompt
MAX_REPLY_TOKENS = 32000  # per Claude reply; the Anthropic API requires a limit
MAX_OUTPUT_CHARS = 8000  # per tool result
COMMAND_TIMEOUT = 300  # seconds
RESPONSE_TIMEOUT = 600  # seconds of silence; Ollama sends nothing while it builds a tool call
SEARCH_RESULTS = 3  # about 2600 characters each, so three fit in MAX_OUTPUT_CHARS
SEARCH_WAITS = (0, 5, 10, 15)  # seconds before each try; without EXA_API_KEY, Exa often refuses for a few seconds
SEARCH_TIMEOUT = 30  # seconds

# Every tool call is recorded here in full, whichever folder the agent works in.
# Git ignores *.log files.
LOG_FILE = ROOT / "agent.log"
log = logging.getLogger("agent")
log.setLevel(logging.INFO)
log.propagate = False
_handler = logging.FileHandler(LOG_FILE, encoding="utf-8", delay=True)
_handler.setFormatter(logging.Formatter(
    f"%(asctime)s %(levelname)s {AI_PROVIDER}/{AI_MODEL} %(workspace)s %(message)s",
    defaults={"workspace": WORKSPACE},  # kept out of the f-string because a path may contain %
))
log.addHandler(_handler)

# Terminal colours
DIM, CYAN, RED, RESET = "\033[2m", "\033[36m", "\033[31m", "\033[0m"
