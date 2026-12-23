"""LLM providers.

A provider is a function (messages, tools) -> (assistant message, was_cut_off)
that prints text as it streams. The rest of the agent uses one message format:
  {"role": "system" | "user", "content": str}
  {"role": "assistant", "content": str, "tool_calls": [
      {"id": str, "function": {"name": str, "arguments": dict}}]}
  {"role": "tool", "tool_call_id": str, "tool_name": str, "content": str}

An assistant message may also have "raw": the reply exactly as the provider sent
it, including its reasoning. Both online APIs want that back unchanged. The agent
removes "raw" when it edits the history, because Claude rejects reasoning whose
preceding conversation has changed.
"""

import json
import urllib.error
import urllib.request
from typing import Any

import anthropic
import httpx2
import openai

from config import (
    AI_MODEL,
    AI_PROVIDER,
    ANTHROPIC_API_KEY,
    CONTEXT_TOKENS,
    DIM,
    ENV_FILE,
    MAX_REPLY_TOKENS,
    OLLAMA_BASE_URL,
    OPENAI_API_KEY,
    RESET,
    RESPONSE_TIMEOUT,
    log,
)
from tools import log_tool_call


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


def chat_online_provider(messages, tools):
    """Chat with OpenAI or Claude, depending on AI_PROVIDER."""
    if AI_PROVIDER == "anthropic":
        call, api_key = call_anthropic, ANTHROPIC_API_KEY
    else:
        call, api_key = call_openai, OPENAI_API_KEY
    if not api_key:
        raise ProviderError(f"Set {AI_PROVIDER.upper()}_API_KEY in {ENV_FILE} to use {AI_PROVIDER}.")
    print(f"{DIM}Waiting for {AI_MODEL}...{RESET}")
    try:
        message, cut_off = call(messages, tools)
    except (openai.OpenAIError, anthropic.AnthropicError, httpx2.HTTPError) as e:
        raise ProviderError(f"{AI_PROVIDER} request failed: {e}") from e
    finally:
        print()
    if cut_off:
        # The last tool call may be incomplete, so keep only the text.
        for tool_call in message["tool_calls"]:
            log_tool_call(tool_call, "not run", "The reply was cut off.")
        message = {"role": "assistant", "content": message["content"], "tool_calls": []}
    return message, cut_off


def call_openai(messages, tools):
    items = []
    for m in messages[1:]:
        if m["role"] == "tool":
            items.append({"type": "function_call_output", "call_id": m["tool_call_id"], "output": m["content"]})
        elif "raw" in m:
            items += m["raw"]
        else:
            if m["content"].strip():
                items.append({"role": m["role"], "content": m["content"]})
            for call in m.get("tool_calls", []):
                items.append({
                    "type": "function_call",
                    "call_id": call["id"],
                    "name": call["function"]["name"],
                    "arguments": json.dumps(call["function"]["arguments"]),
                })

    # Any: the type checker cannot see which keys **t["function"] adds.
    openai_tools: list[Any] = [{"type": "function", "strict": False, **t["function"]} for t in tools]
    message = {"role": "assistant", "content": "", "tool_calls": [], "raw": []}
    cut_off = finished = False
    with openai.OpenAI(api_key=OPENAI_API_KEY) as client, client.responses.create(
        model=AI_MODEL,
        instructions=messages[0]["content"],
        input=items,
        tools=openai_tools,
        store=False,
        stream=True,
    ) as stream:
        for event in stream:
            if event.type == "response.output_text.delta":
                print(event.delta, end="", flush=True)
                message["content"] += event.delta
            elif event.type == "response.refusal.delta":
                print(event.delta, end="", flush=True)
            elif event.type == "response.output_item.done":
                message["raw"].append(event.item.to_dict(mode="json"))
                if event.item.type == "function_call":
                    message["tool_calls"].append({
                        "id": event.item.call_id,
                        "function": {"name": event.item.name, "arguments": parse_arguments(event.item.arguments)},
                    })
            elif event.type == "response.completed":
                finished = True
            elif event.type == "response.incomplete":
                reason = event.response.incomplete_details and event.response.incomplete_details.reason
                if reason != "max_output_tokens":
                    raise ProviderError(f"OpenAI stopped the reply: {reason}")
                cut_off = finished = True
            elif event.type == "response.failed":
                raise ProviderError(f"OpenAI failed: {event.response.error and event.response.error.message}")
    if not finished:
        raise ProviderError("The OpenAI reply ended early.")
    return message, cut_off


def parse_arguments(text):
    # Bad JSON becomes {}, so the tool reports missing arguments and the model retries.
    try:
        arguments = json.loads(text)
    except ValueError:
        arguments = None
    if not isinstance(arguments, dict):
        log.warning("Invalid tool arguments from the model: %r", text)
        return {}
    return arguments


def call_anthropic(messages, tools):
    turns = []
    for m in messages[1:]:
        if m["role"] == "tool":
            result = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}
            # All results of one reply must go back in a single user message.
            if turns[-1]["role"] == "user":
                turns[-1]["content"].append(result)
            else:
                turns.append({"role": "user", "content": [result]})
            continue
        blocks = m.get("raw")
        if blocks is None:
            blocks = [{"type": "text", "text": m["content"]}] if m["content"].strip() else []
            blocks += [
                {"type": "tool_use", "id": c["id"], "name": c["function"]["name"], "input": c["function"]["arguments"]}
                for c in m.get("tool_calls", [])
            ]
        if blocks:
            turns.append({"role": m["role"], "content": blocks})

    with anthropic.Anthropic(api_key=ANTHROPIC_API_KEY) as client, client.messages.stream(
        model=AI_MODEL,
        max_tokens=MAX_REPLY_TOKENS,
        system=messages[0]["content"],
        messages=turns,
        tools=[{
            "name": t["function"]["name"],
            "description": t["function"]["description"],
            "input_schema": t["function"]["parameters"],
        } for t in tools],
        cache_control={"type": "ephemeral"},  # makes resending the history much cheaper
    ) as stream:
        for text in stream.text_stream:
            print(text, end="", flush=True)
        reply = stream.get_final_message()

    if reply.stop_reason is None:
        raise ProviderError("The Claude reply ended early.")
    if reply.stop_reason == "refusal":
        raise ProviderError("Claude declined this request.")
    message = {
        "role": "assistant",
        "content": "".join(b.text for b in reply.content if b.type == "text"),
        "tool_calls": [
            {"id": b.id, "function": {"name": b.name, "arguments": b.input}}
            for b in reply.content if b.type == "tool_use"
        ],
        "raw": [b.to_dict(mode="json") for b in reply.content],
    }
    return message, reply.stop_reason in ("max_tokens", "model_context_window_exceeded")


PROVIDERS = {"ollama": chat_ollama, "openai": chat_online_provider, "anthropic": chat_online_provider}
