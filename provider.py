"""LLM providers.

A provider is a function (messages, tools) -> (assistant message, was_cut_off)
that prints text as it streams. The rest of the agent uses one message format:
  {"role": "system" | "user", "content": str}
  {"role": "assistant", "content": str, "tool_calls": [
      {"id": str, "function": {"name": str, "arguments": dict}}]}
  {"role": "tool", "tool_call_id": str, "tool_name": str, "content": str}
"""

import json
import urllib.error
import urllib.request

from config import AI_MODEL, CONTEXT_TOKENS, DIM, OLLAMA_BASE_URL, RESET, RESPONSE_TIMEOUT


class ProviderError(Exception):
    pass


def chat_ollama(messages, tools):
    # Uses the native API because Ollama's OpenAI-compatible /v1 endpoint ignores
    # num_ctx, which can leave the model with a context of only 4096 tokens.
    request = urllib.request.Request(
        OLLAMA_BASE_URL.rstrip("/") + "/api/chat",
        data=json.dumps({
            "model": AI_MODEL,
            "messages": messages,
            "tools": tools,
            "stream": True,
            "options": {"num_ctx": CONTEXT_TOKENS},
        }).encode(),
        headers={"Content-Type": "application/json"},
    )
    message = {"role": "assistant", "content": "", "thinking": "", "tool_calls": []}
    cut_off = False
    try:
        with urllib.request.urlopen(request, timeout=RESPONSE_TIMEOUT) as response:
            for line in response:
                chunk = json.loads(line)
                if "error" in chunk:
                    raise ProviderError(chunk["error"])
                delta = chunk.get("message", {})
                if thinking := delta.get("thinking"):
                    print(f"{DIM}{thinking}{RESET}", end="", flush=True)
                    message["thinking"] += thinking
                if content := delta.get("content"):
                    if message["thinking"] and not message["content"]:
                        print("\n")
                    print(content, end="", flush=True)
                    message["content"] += content
                message["tool_calls"] += delta.get("tool_calls") or []
                cut_off = chunk.get("done_reason") == "length"
    except urllib.error.HTTPError as e:
        raise ProviderError(f"Ollama returned {e.code}: {e.read().decode(errors='replace')}") from e
    except OSError as e:
        raise ProviderError(f"Lost or no connection to Ollama at {OLLAMA_BASE_URL}: {e}") from e
    finally:
        print()
    return message, cut_off


PROVIDERS = {"ollama": chat_ollama}
