"""Terminal-based AI coding agent. Run with: coding-agent, in the folder to work in"""

import json
import readline  # noqa: F401  (gives input() line editing and history)
from pathlib import Path

from config import AI_MODEL, AI_PROVIDER, CONTEXT_TOKENS, LOG_FILE, MAX_STEPS, RED, RESET, WORKSPACE
from prompt import SYSTEM_PROMPT
from provider import PROVIDERS, ProviderError
from tools import TOOLS, describe, log_tool_call, run_tool


class Agent:
    def __init__(self, chat):
        self.chat = chat
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.dropped = []  # one line for each step removed from the history

    def trim(self):
        """Drop the oldest steps when the history nears the context limit.

        Otherwise the provider would cut it silently and could lose the request
        being worked on. The latest user message and step are always kept.
        """
        def tokens():
            return len(json.dumps([m.get("raw") or m for m in self.messages])) // 3  # rough, errs high

        if tokens() < CONTEXT_TOKENS * 0.6:  # the rest is for the reply and tool schemas
            return
        # Claude also needs the first message after the system prompt to be from the user.
        while tokens() > CONTEXT_TOKENS * 0.35 or self.messages[1]["role"] != "user":
            roles = [m["role"] for m in self.messages]
            latest_user = len(roles) - 1 - roles[::-1].index("user")
            start = 2 if latest_user == 1 else 1
            # A step is a user message, or an assistant message with its tool results.
            end = start + 1
            while end < len(roles) and roles[end] == "tool":
                end += 1
            if end >= len(roles):
                break
            first = self.messages[start]
            if first["role"] == "user":
                self.dropped.append(f"user asked: {first['content'][:300]}")
            self.dropped += [describe(c)[:150] for c in first.get("tool_calls", [])]
            del self.messages[start:end]
        for message in self.messages:
            message.pop("raw", None)  # no longer valid once the history changes; see provider.py
        self.messages[0]["content"] = (
            SYSTEM_PROMPT + "\n\nEarlier steps, removed to save space (read files again if you need them):\n"
            + "\n".join(self.dropped[-40:])
        )

    def handle(self, prompt):
        self.messages.append({"role": "user", "content": prompt})
        schemas = [schema for _, schema in TOOLS.values()]
        for _ in range(MAX_STEPS):
            self.trim()
            message, cut_off = self.chat(self.messages, schemas)
            self.messages.append(message)
            if cut_off:
                print(f"{RED}[reply hit the length limit; asking the model to continue]{RESET}")
            results = {}
            try:
                for i, call in enumerate(message["tool_calls"]):
                    results[i] = run_tool(call)
            finally:
                # Every call needs a result, even if Ctrl+C stopped it.
                for i, call in enumerate(message["tool_calls"]):
                    if i > len(results):  # the interrupted call itself is already logged
                        log_tool_call(call, "not run", "Interrupted by the user.")
                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": call.get("id", ""),
                        "tool_name": call["function"]["name"],
                        "content": results.get(i, "Interrupted by the user."),
                    })
            if cut_off:
                self.messages.append({
                    "role": "user",
                    "content": "Your last reply was cut off for length. Continue in smaller steps, with smaller files.",
                })
            elif not message["tool_calls"]:
                return
        print(f"{RED}Stopped after {MAX_STEPS} steps. Say 'continue' to keep going.{RESET}")


def main():
    if AI_PROVIDER not in PROVIDERS:
        raise SystemExit(f"Unsupported AI_PROVIDER '{AI_PROVIDER}'. Available: {', '.join(PROVIDERS)}")
    # The file tools do not ask for approval, so keep them away from SSH keys, shell profiles and so on.
    if Path.home().resolve().is_relative_to(WORKSPACE):
        raise SystemExit(f"Start the agent in a project folder. {WORKSPACE} contains your whole home folder.")
    WORKSPACE.mkdir(exist_ok=True)
    agent = Agent(PROVIDERS[AI_PROVIDER])
    print(f"Coding agent using {AI_PROVIDER}/{AI_MODEL} in {WORKSPACE}")
    print(f"Tool calls are logged to {LOG_FILE}")
    print("Ctrl+C stops the current task. Type 'exit' to quit.")
    while True:
        try:
            prompt = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if prompt.lower() in ("exit", "quit"):
            return
        if not prompt:
            continue
        try:
            agent.handle(prompt)
        except KeyboardInterrupt:
            print(f"\n{RED}Interrupted.{RESET}")
        except ProviderError as e:
            print(f"{RED}{e}{RESET}")


if __name__ == "__main__":
    main()
