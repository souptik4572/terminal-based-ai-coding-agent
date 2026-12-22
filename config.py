"""Settings from .env and the environment, plus fixed limits."""

import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
WORKPAD = ROOT / "workpad"

# Real environment variables win over .env. The values are deliberately not
# exported to os.environ, so commands the model runs cannot see API keys.
CONFIG = {**dotenv_values(ROOT / ".env"), **os.environ}

AI_PROVIDER = CONFIG.get("AI_PROVIDER") or "ollama"
AI_MODEL = CONFIG.get("AI_MODEL") or "qwen3.5:9b"
OLLAMA_BASE_URL = CONFIG.get("OLLAMA_BASE_URL") or "http://localhost:11434"
CONTEXT_TOKENS = int(CONFIG.get("AI_CONTEXT_TOKENS") or 16384)

MAX_STEPS = 50  # model calls per user prompt
MAX_OUTPUT_CHARS = 8000  # per tool result
COMMAND_TIMEOUT = 300  # seconds
RESPONSE_TIMEOUT = 600  # seconds of silence; Ollama sends nothing while it builds a tool call

# Terminal colours
DIM, CYAN, RED, RESET = "\033[2m", "\033[36m", "\033[31m", "\033[0m"
