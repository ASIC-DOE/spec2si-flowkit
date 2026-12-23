"""Cross-harness shell-safety PreToolUse guards for the BNL spec2si site.

Covers Claude Code, OpenAI Codex CLI, and Google Gemini CLI shell tool names.
Stdlib-only, Python 3.6.8+.
"""

SHELL_TOOLS = (
    "Bash",
    "PowerShell",
    "exec_command",
    "shell",
    "shell_command",
    "run_shell_command",
)


def extract_command(event):
    """Return (tool_name, command_str) for a recognized shell tool event, else ('', '')."""
    if not isinstance(event, dict):
        return "", ""
    tool_name = event.get("tool_name") or ""
    if tool_name not in SHELL_TOOLS:
        return "", ""
    inp = event.get("tool_input")
    if not isinstance(inp, dict):
        return tool_name, ""
    cmd = inp.get("command")
    if not isinstance(cmd, str):
        cmd = inp.get("cmd")
    if not isinstance(cmd, str):
        return tool_name, ""
    return tool_name, cmd
