#!/usr/bin/env python3
"""Cross-harness PreToolUse guard blocking fragile heredoc/here-string commands.

Blocks heredoc/here-string constructs when combined with ssh/wsl/plink or when
redirected to write a file. Preserves the standard `git commit -m "$(cat <<'EOF'...)"`
command-substitution idiom.

Stdlib-only, Python 3.6.8+.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from common import extract_command  # noqa: E402

CROSS_LAYER_RE = re.compile(r"\b(ssh|wsl(\.exe)?|plink)\b", re.IGNORECASE)
BASH_HEREDOC_RE = re.compile(r"<<-?\s*['\"]?\w+['\"]?")
PS_HERESTRING_OPEN_RE = re.compile(r"@['\"]")
PS_HERESTRING_CLOSE_RE = re.compile(r"['\"]@")
PS_WRITE_RE = re.compile(
    r"(Out-File|Set-Content|Add-Content|New-Item\b[^\n]*-Value|>>?)",
    re.IGNORECASE,
)
BASH_FD_DUP_RE = re.compile(r"\d?>&\d")
BASH_FD_CLOSE_RE = re.compile(r">&-")
BASH_DEVNULL_RE = re.compile(r"&?>>?\s*/dev/null")
BASH_TEE_RE = re.compile(r"\btee\b")

CROSS_LAYER_MSG = (
    "Blocked: heredoc/here-string combined with ssh/wsl crosses multiple shell "
    "layers and reliably mangles quoting/line-endings. Write the file locally "
    "with the file-write tool, then transfer it as a whole file (scp/git)."
)
WRITE_MSG = (
    "Blocked: heredoc/here-string used to write or append to a file via shell. "
    "Use the file-write or file-edit tool instead."
)


def _deny(reason):
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def check_event(event):
    """Return a PreToolUse deny payload dict, or {} to allow."""
    tool_name, command = extract_command(event)
    if not command:
        return {}
    is_ps = tool_name == "PowerShell"
    if is_ps:
        has_heredoc = bool(PS_HERESTRING_OPEN_RE.search(command)) and bool(
            PS_HERESTRING_CLOSE_RE.search(command)
        )
    else:
        has_heredoc = bool(BASH_HEREDOC_RE.search(command))
        if not has_heredoc:
            # Also catch PowerShell here-strings sent through generic shell tool names.
            has_heredoc = bool(PS_HERESTRING_OPEN_RE.search(command)) and bool(
                PS_HERESTRING_CLOSE_RE.search(command)
            )
            if has_heredoc:
                is_ps = True
    if not has_heredoc:
        return {}
    if CROSS_LAYER_RE.search(command):
        return _deny(CROSS_LAYER_MSG)
    if is_ps:
        looks_like_write = bool(PS_WRITE_RE.search(command))
    else:
        stripped = BASH_FD_DUP_RE.sub("", command)
        stripped = BASH_FD_CLOSE_RE.sub("", stripped)
        stripped = BASH_DEVNULL_RE.sub("", stripped)
        looks_like_write = (">" in stripped) or bool(BASH_TEE_RE.search(command))
    if looks_like_write:
        return _deny(WRITE_MSG)
    return {}


def main():
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
    except (ValueError, TypeError):
        return 0
    out = check_event(data)
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
