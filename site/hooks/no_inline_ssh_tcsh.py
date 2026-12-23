#!/usr/bin/env python3
"""Cross-harness PreToolUse guard blocking inline-quoted ssh to tcsh cluster hosts.

Pure-Python replacement for the former bash + hardcoded-Python wrapper.
Flag-agnostic detection: if `ssh` appears anywhere in the command and any known
tcsh-login cluster host is immediately followed by a quote, deny it.
Passes through `ssh <host> bash -s < script.sh`, unquoted words, scp/rsync,
and hosts listed in `--bash-hosts` / `SPEC2SI_BASH_HOSTS` (default: exxact dgx-spark).

Stdlib-only, Python 3.6.8+.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from common import extract_command  # noqa: E402

CLUSTER_HOSTS = ("asicdesign", "pmos", "exxact", "dgx-spark") + tuple(
    "asic%d" % i for i in range(1, 11)
)
INST_BNL_PATTERN = r"[\w.-]+\.inst\.bnl\.gov"
SSH_WORD_RE = re.compile(r"\bssh\b")
DEFAULT_BASH_HOSTS = ("exxact", "dgx-spark")

DENY_MSG = (
    "Blocked: inline-quoted ssh to %s, a tcsh-login cluster host. Write the "
    "remote command to a local file and pipe it over stdin instead: "
    "ssh %s bash -s < /path/to/script.sh."
)

_HOST_TOKENS = "|".join(re.escape(h) for h in CLUSTER_HOSTS)
_HOST_RE = re.compile(r"\b(%s|%s)\b" % (INST_BNL_PATTERN, _HOST_TOKENS))


def _deny(reason):
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def check_event(event, bash_hosts=DEFAULT_BASH_HOSTS):
    """Return a PreToolUse deny payload dict, or {} to allow."""
    _tool_name, command = extract_command(event)
    if not command or not SSH_WORD_RE.search(command):
        return {}
    exempt = set(bash_hosts)
    for match in _HOST_RE.finditer(command):
        host = match.group(1)
        short_host = host.split(".")[0]
        if short_host in exempt or host in exempt:
            continue
        rest = command[match.end():]
        if re.match(r"\s*['\"]", rest):
            return _deny(DENY_MSG % (short_host, short_host))
    return {}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bash-hosts",
        default=os.environ.get("SPEC2SI_BASH_HOSTS", " ".join(DEFAULT_BASH_HOSTS)),
        help="Space-separated hostnames with bash login shells (exempt)",
    )
    args = parser.parse_args(argv)
    bash_hosts = tuple(args.bash_hosts.split())
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
    except (ValueError, TypeError):
        return 0
    out = check_event(data, bash_hosts=bash_hosts)
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
