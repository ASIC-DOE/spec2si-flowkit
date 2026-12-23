#!/usr/bin/env python3
"""Unit and negative-control tests for site/hooks shell-safety guards and installer.

Run: py -3 site/hooks/test_hooks.py
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import heredoc_guard  # noqa: E402
import install  # noqa: E402
import no_inline_ssh_tcsh  # noqa: E402


def _ev(tool, cmd, key="command"):
    return {"tool_name": tool, "tool_input": {key: cmd}}


def _is_denied(resp):
    return (resp.get("hookSpecificOutput") or {}).get("permissionDecision") == "deny"


class TestHeredocGuard(unittest.TestCase):
    def test_blocks_file_write_and_cross_layer(self):
        self.assertTrue(_is_denied(heredoc_guard.check_event(
            _ev("Bash", "cat <<EOF > out.txt\nhello\nEOF"))))
        self.assertTrue(_is_denied(heredoc_guard.check_event(
            _ev("Bash", "ssh asic6 <<EOF\nls\nEOF"))))
        self.assertTrue(_is_denied(heredoc_guard.check_event(
            _ev("PowerShell", "@'\nhello\n'@ | Set-Content out.txt"))))
        self.assertTrue(_is_denied(heredoc_guard.check_event(
            _ev("exec_command", "cat <<EOF > f.txt\nx\nEOF", key="cmd"))))
        self.assertTrue(_is_denied(heredoc_guard.check_event(
            _ev("run_shell_command", "ssh asic7 <<EOF\npwd\nEOF"))))

    def test_allows_safe_commands_and_git_commit_idiom(self):
        self.assertFalse(_is_denied(heredoc_guard.check_event(_ev("Bash", "ls -la"))))
        self.assertFalse(_is_denied(heredoc_guard.check_event(
            _ev("Bash", 'git commit -m "$(cat <<\'EOF\'\nmsg\nEOF\n)"'))))
        self.assertFalse(_is_denied(heredoc_guard.check_event(
            _ev("Read", "cat <<EOF > out.txt\nhello\nEOF"))))


class TestNoInlineSshTcsh(unittest.TestCase):
    def test_blocks_inline_quoted_tcsh_hosts(self):
        self.assertTrue(_is_denied(no_inline_ssh_tcsh.check_event(
            _ev("Bash", 'ssh asic6 "ls -la"'))))
        self.assertTrue(_is_denied(no_inline_ssh_tcsh.check_event(
            _ev("Bash", 'ssh -o StrictHostKeyChecking=no asic6 "ls -la"'))))
        self.assertTrue(_is_denied(no_inline_ssh_tcsh.check_event(
            _ev("exec_command", "echo ok; ssh asic7.inst.bnl.gov 'pwd'", key="cmd"))))
        self.assertTrue(_is_denied(no_inline_ssh_tcsh.check_event(
            _ev("run_shell_command", 'ssh asicdesign "whoami"'))))

    def test_allows_stdin_script_unquoted_and_bash_hosts(self):
        self.assertFalse(_is_denied(no_inline_ssh_tcsh.check_event(
            _ev("Bash", "ssh asic6 bash -s < script.sh"))))
        self.assertFalse(_is_denied(no_inline_ssh_tcsh.check_event(
            _ev("Bash", 'ssh exxact "ls -la"'))))
        self.assertFalse(_is_denied(no_inline_ssh_tcsh.check_event(
            _ev("Bash", "ssh asic6 ls -la"))))
        self.assertFalse(_is_denied(no_inline_ssh_tcsh.check_event(
            _ev("Bash", 'scp a.txt asic6:~/a.txt'))))


class TestInstaller(unittest.TestCase):
    def test_dry_run_apply_idempotent_and_check(self):
        tmp = tempfile.mkdtemp(prefix="site-hooks-test-")
        try:
            # Pre-seed an unrelated Claude hook that must be preserved.
            claude_cfg = os.path.join(tmp, ".claude", "settings.json")
            os.makedirs(os.path.dirname(claude_cfg))
            with open(claude_cfg, "w", encoding="utf-8") as fh:
                json.dump({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo hi"}]}]}}, fh)

            self.assertEqual(1, install.main(["--check", "--home", tmp]))
            self.assertEqual(0, install.main(["--dry-run", "--home", tmp]))
            self.assertEqual(1, install.main(["--check", "--home", tmp]))

            self.assertEqual(0, install.main(["--apply", "--home", tmp]))
            self.assertEqual(0, install.main(["--check", "--home", tmp]))
            self.assertTrue(os.path.isfile(claude_cfg + ".bak"))

            # Preserved unrelated hook
            data = json.load(open(claude_cfg, encoding="utf-8"))
            self.assertIn("Stop", data["hooks"])
            self.assertEqual(1, len(data["hooks"]["PreToolUse"]))

            # Second --apply is idempotent (still 1 PreToolUse entry)
            self.assertEqual(0, install.main(["--apply", "--home", tmp]))
            data2 = json.load(open(claude_cfg, encoding="utf-8"))
            self.assertEqual(1, len(data2["hooks"]["PreToolUse"]))
            self.assertEqual(2, len(data2["hooks"]["PreToolUse"][0]["hooks"]))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
