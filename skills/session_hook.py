#!/usr/bin/env python3
"""Cross-harness SessionStart hook for spec2si Agent Skills.

Compatible with Claude Code, OpenAI Codex CLI, and Google Gemini CLI hook
JSON stdin/stdout contracts. Always exits 0 so startup is never blocked;
on failure emits an explicit `spec2si skills briefing unavailable` note.

Stdlib-only, Python 3.6.8+. Vendored from spec2si-flowkit via sync.py.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_FALLBACK = os.path.dirname(HERE)
if REPO_FALLBACK not in sys.path:
    sys.path.insert(0, REPO_FALLBACK)

from skills.compile import compile_bundle, format_markdown  # noqa: E402


def _find_repo_root(start_dir):
    if start_dir and os.path.isdir(start_dir):
        try:
            top = subprocess.check_output(
                ["git", "-C", start_dir, "rev-parse", "--show-toplevel"],
                stderr=subprocess.DEVNULL,
            ).decode("utf-8", "replace").strip()
            if top and os.path.isdir(top):
                return top
        except Exception:
            pass
        cur = os.path.abspath(start_dir)
        while True:
            if os.path.isdir(os.path.join(cur, ".agents", "skills")) or os.path.exists(
                os.path.join(cur, ".git")
            ):
                return cur
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    return REPO_FALLBACK


def build_response(event):
    cwd = ""
    if isinstance(event, dict):
        cwd = event.get("cwd") or ""
    if not cwd:
        cwd = os.getcwd()
    repo = _find_repo_root(cwd)
    bundle = compile_bundle(
        repo=repo,
        role=None,
        infer_cwd=cwd,
        tier="frontier",
        disclosure="port-internal",
        endpoint="cloud",
    )
    text = format_markdown(bundle)
    return {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": text,
        }
    }


def main():
    try:
        raw = sys.stdin.read(1048577)
        if len(raw) > 1048576:
            raise ValueError("hook input exceeds 1 MB")
        event = json.loads(raw) if raw.strip() else {}
        resp = build_response(event)
        print(json.dumps(resp))
    except Exception as exc:  # noqa: BLE001 -- never break session startup
        fallback = {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": "spec2si skills briefing unavailable: %s" % exc,
            }
        }
        print(json.dumps(fallback))
    return 0


if __name__ == "__main__":
    sys.exit(main())
