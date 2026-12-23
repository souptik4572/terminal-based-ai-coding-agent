"""Tools the model can call, and their schemas."""

import json
import logging
import os
import signal
import subprocess
import tempfile
import time

import guardrail
from config import COMMAND_TIMEOUT, CYAN, DIM, MAX_OUTPUT_CHARS, RED, RESET, ROOT, WORKSPACE, log

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next"}

# Files the model has read or written in this session. The file tools do not ask
# for approval, so they are stricter with the user's other files: see resolve and write_file.
known_files = set()


def resolve(path):
    full = (WORKSPACE / path).resolve()
    if not full.is_relative_to(WORKSPACE):
        raise ValueError(f"{path} is outside the workspace")
    name = full.name.lower()
    is_env = name.startswith(".env") or name.endswith(".env")
    is_template = name.endswith((".example", ".sample", ".template"))
    if is_env and not is_template and full.exists() and full not in known_files:
        raise ValueError(f"{path} may hold the user's real keys, so you cannot read or change it. "
                         "Find the variable names in .env.example or the code, and tell the user what to add")
    return full


def list_files(path="."):
    root = resolve(path)
    if not root.is_dir():
        raise ValueError(f"{path} is not a directory")
    lines = []
    for folder, dirs, files in root.walk():
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        relative = folder.relative_to(WORKSPACE)
        lines += [str(relative / f) for f in sorted(files)]
        if not dirs and not files:
            lines.append(f"{relative}/ (empty)")
    text = "\n".join(lines)
    if len(text) > MAX_OUTPUT_CHARS:
        # Show a single level instead, so the model still learns about every subfolder.
        entries = sorted(entry for entry in root.iterdir() if entry.name not in SKIP_DIRS)
        text = "\n".join(f"{e.relative_to(WORKSPACE)}{'/' if e.is_dir() else ''}" for e in entries)
        text = text[:MAX_OUTPUT_CHARS] + "\n[too many files to show at once: list a subfolder to see what is in it]"
    return text


def read_file(path, start_line=1):
    full = resolve(path)
    start = max(int(start_line), 1)
    lines = full.read_text().splitlines(keepends=True)[start - 1:]
    known_files.add(full)
    shown, size = 0, 0
    for line in lines:
        if shown and size + len(line) > MAX_OUTPUT_CHARS:
            break
        shown += 1
        size += len(line)
    text = "".join(lines[:shown])
    if len(text) > MAX_OUTPUT_CHARS:
        text = text[:MAX_OUTPUT_CHARS] + "\n[line truncated]"
    if shown < len(lines):
        text += f"\n[truncated: continue with start_line={start + shown}]"
    return text or "(empty)"


def write_file(path, content):
    full = resolve(path)
    if full.is_file() and full not in known_files:
        raise ValueError(f"{path} already exists. Read it first, and only replace it if the user wants that")
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_text(content)
    known_files.add(full)
    return f"Wrote {path} ({len(content.splitlines())} lines)"


def edit_file(path, old_text, new_text):
    full = resolve(path)
    text = full.read_text(newline="")  # keep Windows line endings, which read_file shows as \n
    if "\r\n" in text:
        old_text, new_text = old_text.replace("\n", "\r\n"), new_text.replace("\n", "\r\n")
    count = text.count(old_text) if old_text else 0
    if count != 1:
        raise ValueError(f"old_text must occur exactly once in {path}, but it occurs {count} times")
    full.write_text(text.replace(old_text, new_text), newline="")
    return f"Edited {path}"


auto_approve = False
DECLINED = "The user declined to run this command."


def run_command(command):
    global auto_approve
    if reason := guardrail.check(command):
        raise ValueError(f"Blocked by guardrail: this command {reason}. Do not try it another way.")
    if not auto_approve:
        answer = input("  Run this command? [y]es / [N]o / [a]lways this session: ").strip().lower()
        auto_approve = answer in ("a", "always")
        if not auto_approve and answer not in ("y", "yes"):
            return DECLINED

    # Stops git from finding this repository when a project has none of its own.
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(ROOT)}
    # Output goes to a file, not a pipe, so a command that leaves a server
    # running in the background still returns.
    with tempfile.TemporaryFile() as output:
        process = subprocess.Popen(
            command, shell=True, cwd=WORKSPACE, env=env, start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
        )
        try:
            status = f"exit code {process.wait(timeout=COMMAND_TIMEOUT)}"
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            status = f"killed after {COMMAND_TIMEOUT}s timeout"
        except KeyboardInterrupt:
            os.killpg(process.pid, signal.SIGKILL)
            raise
        output.seek(0)
        text = output.read().decode(errors="replace")
    if len(text) > MAX_OUTPUT_CHARS:
        half = MAX_OUTPUT_CHARS // 2
        text = f"{text[:half]}\n[... output truncated ...]\n{text[-half:]}"
    print(f"{DIM}{text.rstrip()}{RESET}")
    return f"[{status}]\n{text}"


def tool(function, description, required, **properties):
    return function, {"type": "function", "function": {
        "name": function.__name__,
        "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required},
    }}


STRING = {"type": "string"}
TOOLS = {function.__name__: (function, schema) for function, schema in [
    tool(list_files, "List all files under a folder, recursively.", [], path=STRING),
    tool(read_file, "Read a text file.", ["path"], path=STRING, start_line={"type": "integer"}),
    tool(write_file, "Create a file, or overwrite one you have read. Parent folders are created automatically.",
         ["path", "content"], path=STRING, content=STRING),
    tool(edit_file, "Replace one exact piece of text in a file. old_text must match exactly once.",
         ["path", "old_text", "new_text"], path=STRING, old_text=STRING, new_text=STRING),
    tool(run_command,
         "Run a shell command and return its output. Every call starts in the workspace folder; for a subfolder, "
         "use 'cd subfolder && ...'. There is no keyboard input, so pass flags such as --yes. Start servers in "
         f"the background with '&'. Commands are killed after {COMMAND_TIMEOUT} seconds.",
         ["command"], command=STRING),
]}


def describe(call):
    arguments = call["function"]["arguments"]
    return f"{call['function']['name']} {arguments.get('command') or arguments.get('path') or ''}".strip()


def log_tool_call(call, status, result, seconds=0.0):
    """Show the outcome of a tool call in the terminal and record it in full in the log file."""
    ok = status == "ok"
    first_line = result.strip().split("\n")[0][:100]
    print(f"{DIM if ok else RED}  [{status}, {seconds:.1f}s] {first_line}{RESET}")
    function = call["function"]
    log.log(
        logging.INFO if ok else logging.WARNING,
        "%s [%s, %.1fs] id=%s args=%s result=%s",
        function["name"], status, seconds, call.get("id", ""),
        json.dumps(function["arguments"], ensure_ascii=False), json.dumps(result, ensure_ascii=False),
    )


def run_tool(call):
    print(f"{CYAN}> {describe(call)}{RESET}")
    name = call["function"]["name"]
    start = time.monotonic()  # for run_command, this includes waiting for approval
    status = "interrupted"  # stays if Ctrl+C or a crash ends the call
    result = ""
    try:
        if name not in TOOLS:
            raise ValueError(f"unknown tool {name}")
        result = TOOLS[name][0](**call["function"]["arguments"])
        status = "ok"
        if name == "run_command" and not result.startswith("[exit code 0]"):
            status = "declined" if result == DECLINED else "failed"
    except (OSError, TypeError, ValueError) as e:
        status = "error"
        result = f"Error: {e}"
    finally:
        log_tool_call(call, status, result, time.monotonic() - start)
    return result
