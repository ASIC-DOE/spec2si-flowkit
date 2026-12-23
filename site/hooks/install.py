#!/usr/bin/env python3
"""Idempotent installer for site/hooks shell-safety guards across agent CLIs.

Wires `heredoc_guard.py` and `no_inline_ssh_tcsh.py` into:
  - Claude Code:  ~/.claude/settings.json
  - OpenAI Codex: ~/.codex/hooks.json
  - Gemini CLI:   ~/.gemini/settings.json

Stdlib-only, Python 3.6.8+. ASCII-only output.
"""
import argparse
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ALL_TARGETS = ("claude", "codex", "gemini")

TARGET_PATHS = {
    "claude": os.path.join(".claude", "settings.json"),
    "codex": os.path.join(".codex", "hooks.json"),
    "gemini": os.path.join(".gemini", "settings.json"),
}

MATCHERS = {
    "claude": "Bash|PowerShell",
    "codex": "^(Bash|PowerShell|exec_command|shell|shell_command)$",
    "gemini": "^(Bash|PowerShell|exec_command|shell|shell_command|run_shell_command)$",
}

GUARD_SCRIPTS = ("heredoc_guard.py", "no_inline_ssh_tcsh.py")


def _python_exe():
    exe = sys.executable.replace("\\", "/")
    if "windowsapps" in exe.lower():
        raise RuntimeError(
            "refusing WindowsApps Python stub (%s); run with the real Python interpreter" % exe
        )
    return exe


def _quote(path):
    return '"%s"' % path.replace("\\", "/")


def _guard_commands(py_exe):
    cmds = []
    for script in GUARD_SCRIPTS:
        script_path = os.path.join(HERE, script).replace("\\", "/")
        cmds.append("%s %s" % (_quote(py_exe), _quote(script_path)))
    return cmds


def _has_command(pre_tool_use, script_name):
    for entry in pre_tool_use:
        if not isinstance(entry, dict):
            continue
        for h in entry.get("hooks", []):
            if isinstance(h, dict) and script_name in str(h.get("command") or ""):
                return True
    return False


def _plan_target(home, target, py_exe):
    cfg_path = os.path.join(home, TARGET_PATHS[target])
    if os.path.isfile(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    else:
        data = {}
    hooks = data.setdefault("hooks", {})
    pre = hooks.setdefault("PreToolUse", [])
    needed = []
    cmds = _guard_commands(py_exe)
    for script, cmd in zip(GUARD_SCRIPTS, cmds):
        if not _has_command(pre, script):
            needed.append({"type": "command", "command": cmd, "timeout": 10})
    if needed:
        pre.append({"matcher": MATCHERS[target], "hooks": needed})
    return cfg_path, data, len(needed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Verify guards are wired")
    mode.add_argument("--dry-run", action="store_true", help="Print planned changes")
    mode.add_argument("--apply", action="store_true", help="Write updated configs (with .bak)")
    parser.add_argument("--targets", default=",".join(ALL_TARGETS),
                        help="Comma-separated targets: claude,codex,gemini")
    parser.add_argument("--home", default=os.path.expanduser("~"),
                        help="Target home directory (default: current user home)")
    args = parser.parse_args(argv)

    targets = [t.strip() for t in args.targets.split(",") if t.strip()]
    for t in targets:
        if t not in ALL_TARGETS:
            print("ERROR: unknown target %r (expected: claude, codex, gemini)" % (t,), file=sys.stderr)
            return 2

    try:
        py_exe = _python_exe()
    except RuntimeError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2

    missing = 0
    for target in targets:
        cfg_path, data, n_added = _plan_target(args.home, target, py_exe)
        if args.check:
            if n_added == 0:
                print("ok      %-7s %s" % (target, cfg_path))
            else:
                print("MISSING %-7s %s (%d guard(s) absent)" % (target, cfg_path, n_added))
                missing += n_added
        elif args.dry_run:
            if n_added == 0:
                print("same    %-7s %s" % (target, cfg_path))
            else:
                print("would   %-7s %s (add %d guard(s))" % (target, cfg_path, n_added))
        else:
            if n_added == 0:
                print("same    %-7s %s" % (target, cfg_path))
                continue
            os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
            if os.path.isfile(cfg_path):
                shutil.copyfile(cfg_path, cfg_path + ".bak")
            with open(cfg_path, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(data, fh, indent=2)
                fh.write("\n")
            print("updated %-7s %s (added %d guard(s))" % (target, cfg_path, n_added))
    return 1 if (args.check and missing) else 0


if __name__ == "__main__":
    sys.exit(main())
