"""Blocks harmful shell commands before they run.

To block something new, add a (pattern, reason) line to BLOCKED. Patterns are
regular expressions and ignore case. Start one with CMD to match a program only
where it is actually run, so that 'sudo ls' is blocked but 'echo "sudo"' is not.

This is a safety net, not a sandbox: it cannot recognise every disguised command
or see what a script does when it is run.
"""

import re

# The start of a command: the beginning of the line, after ; & | ( and so on, or
# after a wrapper such as xargs. Allows VAR=value and a path such as /usr/bin/.
CMD = (
    r"(?:^|[;&|(`{\n]|\b(?:xargs|env|nohup|time|exec|command|then|do|else)\s+(?:-\S+\s+)*"
    r"|-exec(?:dir)?\s+|\b(?:ba|z|da)?sh\s+-\w*c\s+['\"])\s*(?:\w+=\S*\s+)*\\?(?:/\S*/)?"
)
ARGS = r"\b[^;&|\n]*\s"  # any arguments of the same command
OUTSIDE = r"['\"]?(?:~|/(?!tmp/|dev/null)|\$\{?HOME)"  # a path outside the workspace

BLOCKED = [
    # Deleting or changing files outside the workspace
    (CMD + r"rm" + ARGS + r"(?:" + OUTSIDE + r"|['\"]?(?:\$|\*|\.{1,2}/?\*?['\"]?(?:\s|$|[;&|])))", "deletes files outside the project"),
    (CMD + r"rm\b[^;&|\n]*\.\./", "deletes files outside the project"),
    (r"\bcd(?:\s+" + OUTSIDE + r"|\s+['\"]?\.\.|\s*(?=[;&|]))[\s\S]*" + CMD + r"rm\b", "deletes files after leaving the project"),
    (CMD + r"find\s+(?:" + OUTSIDE + r"|\.\.)[^;|\n]*\s-(?:delete|exec)", "changes files outside the project"),
    (CMD + r"(?:mv|cp|ln|chmod|chown|tee|truncate|shred|rmdir|unlink)" + ARGS + OUTSIDE, "touches files outside the project"),
    (r">\s*" + OUTSIDE, "writes to a file outside the project"),

    # Admin rights and system changes
    (CMD + r"(?:sudo|su|doas)\b", "uses admin rights"),
    (CMD + r"(?:dd|mkfs|fdisk|diskutil)\b", "changes disks"),
    (CMD + r"(?:shutdown|reboot|halt|poweroff)\b", "shuts down the computer"),
    (CMD + r"(?:launchctl|systemctl|crontab|osascript|nvram|csrutil|defaults\s+(?:write|delete))\b", "changes system settings"),
    (CMD + r"(?:npm|pnpm|yarn)\b[^;&|\n]*\s(?:-g|--global|global)\b", "installs packages globally"),
    (CMD + r"(?:brew|apt|apt-get|yum|dnf)\s+(?:-\S+\s+)*(?:install|uninstall|remove|purge|upgrade)\b", "changes system packages"),

    # Secrets
    (r"\.(?:ssh|aws|gnupg|kube|netrc)\b|\bid_(?:rsa|ed25519|ecdsa)\b|Library/Keychains|/etc/shadow", "accesses keys or credentials"),
    (CMD + r"security\s+(?:find|dump|export)", "reads the keychain"),
    (r"(?:^|[\s'\"=<])(?:~|/|\$\{?HOME|\.\.)\S*\.env\b(?!\.example)", "reads a .env file outside the project"),
    (CMD + r"(?:printenv\b|(?:env|export\s+-p)\s*(?:$|[;&|>]))", "prints environment variables"),

    # Sending data out and remote access
    (CMD + r"(?:ssh|scp|sftp|telnet|ncat|nc(?!\s+-\w*z)|ngrok|cloudflared)\b|/dev/tcp/", "connects to a remote machine"),
    (CMD + r"rsync\b[^;&|\n]*\s\S+:", "copies files to a remote machine"),
    (CMD + r"curl\b(?![^;&|\n]*(?:localhost|127\.0\.0\.1))[^;&|\n]*(?:\s-T|\s--upload-file|=?@)", "uploads a file"),

    # Running downloaded or hidden code
    (r"\|\s*(?:/\S*/)?(?:ba|z|da|k)?sh\b", "pipes text into a shell"),
    (r"\|\s*(?:/\S*/)?(?:python[\d.]*|node|perl|ruby)\s*-?\s*(?:$|[;&|\n])", "pipes text into an interpreter"),
    (r"\b(?:ba|z|da)?sh\s+(?:-c\s+)?['\"]?(?:<\(|\$\(|`)\s*(?:curl|wget)", "runs a downloaded script"),
    (r"\b(?:curl|wget)\b[\s\S]*(?:&&|;|\n)\s*(?:(?:ba|z|da)?sh|source|\.)\s", "runs a downloaded script"),
    (CMD + r"eval\b", "runs hidden code"),

    # Other programs and system resources
    (CMD + r"(?:killall|pkill)\b", "stops other programs"),
    (CMD + r"kill\b[^;&|\n]*(?:\$\(|`|\s-1\b)|\bxargs\b[^;&|\n]*\skill\b|\bkill-port\b", "stops other programs"),
    (r":\s*\(\)\s*\{", "is a fork bomb"),

    # Publishing or discarding work
    (CMD + r"git\s+(?:-\S+\s+(?:[^-\s]\S*\s+)?)*?(?:push\b|reset\b[^;&|\n]*--hard|clean\s+-\w*f)", "publishes or discards git work"),
    (CMD + r"(?:(?:npm|pnpm|yarn)\s+publish|twine\s+upload)\b", "publishes a package"),
]

_RULES = [(re.compile(pattern, re.IGNORECASE), reason) for pattern, reason in BLOCKED]


def check(command):
    """Return why the command is blocked, or None if it may run."""
    command = command.replace("\\\n", " ")  # join lines continued with a backslash
    for pattern, reason in _RULES:
        if pattern.search(command):
            return reason
    return None
