<!--docmeta
title: Cross-harness shell-safety hooks (BNL site)
genre: guide
status: active
area: top
owner: soumyajit
updated: 2026-12-23
summary: Versioned, pure-Python PreToolUse guards (heredoc_guard.py and no_inline_ssh_tcsh.py) and an idempotent installer covering Claude Code, OpenAI Codex CLI, and Google Gemini CLI.
-->

# Cross-harness shell-safety hooks

Two `PreToolUse` guards moved from an unversioned machine-local directory into `site/hooks/` and generalized across Claude Code (`Bash`, `PowerShell`), OpenAI Codex CLI (`exec_command`, `shell`, `shell_command`), and Google Gemini CLI (`run_shell_command`):

- `site/hooks/heredoc_guard.py`: blocks heredoc/here-string commands combined with `ssh`/`wsl`/`plink`, or redirected to write a file (preserving `git commit -m "$(cat <<'EOF'...)"`).
- `site/hooks/no_inline_ssh_tcsh.py`: pure-Python replacement for the legacy bash + hardcoded-Python wrapper; blocks inline-quoted `ssh` to tcsh-login BNL cluster hosts (`asic1`-`asic10`, `asicdesign`, `pmos`, `*.inst.bnl.gov`) while allowing `ssh <host> bash -s < script.sh`, unquoted words, `scp`/`rsync`, and bash-login hosts (`--bash-hosts` / `SPEC2SI_BASH_HOSTS`, default `exxact dgx-spark`).

## Verify

```bash
python3 site/hooks/test_hooks.py
```

## Install across agent CLIs

Preview without modifying user config:

```bash
python3 site/hooks/install.py --dry-run
```

Apply idempotently (creates `.bak` before modifying existing JSON; refuses the WindowsApps Python stub):

```bash
python3 site/hooks/install.py --apply --targets claude,codex,gemini
```

Verify installation state:

```bash
python3 site/hooks/install.py --check
```
