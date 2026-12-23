#!/usr/bin/env python3
"""Link .claude/skills to .agents/skills locally without committing duplicates.

On Windows creates an NTFS directory junction (`cmd /c mklink /J`); on POSIX
creates a relative symlink (`../.agents/skills`). Refuses `--apply` unless
`.claude/skills` is ignored by git so duplicates can never be committed.

Stdlib-only, Python 3.6.8+. Vendored from spec2si-flowkit via sync.py.
"""
import argparse
import os
import subprocess
import sys


def _is_ignored(repo, rel_path):
    if not os.path.exists(os.path.join(repo, ".git")):
        return False
    proc = subprocess.run(
        ["git", "-C", repo, "check-ignore", "-q", rel_path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return proc.returncode == 0


def _points_to(link_path, target_path):
    if not os.path.exists(link_path) and not os.path.islink(link_path):
        return False
    try:
        real_link = os.path.normcase(os.path.realpath(link_path))
        real_target = os.path.normcase(os.path.realpath(target_path))
        return real_link == real_target
    except OSError:
        return False


def check_repo(repo):
    src = os.path.join(repo, ".agents", "skills")
    dst = os.path.join(repo, ".claude", "skills")
    ignored = _is_ignored(repo, ".claude/skills")
    if not os.path.isdir(src):
        return False, "missing source directory .agents/skills"
    if not os.path.exists(dst) and not os.path.islink(dst):
        return False, "missing link .claude/skills (ignored=%s)" % ignored
    if not _points_to(dst, src):
        return False, ".claude/skills exists but does not resolve to .agents/skills"
    if not ignored:
        return False, ".claude/skills links correctly but is NOT gitignored"
    return True, "ok: .claude/skills -> .agents/skills (gitignored)"


def apply_repo(repo):
    src = os.path.join(repo, ".agents", "skills")
    claude_dir = os.path.join(repo, ".claude")
    dst = os.path.join(claude_dir, "skills")
    if not os.path.isdir(src):
        print("ERROR: missing %s" % src, file=sys.stderr)
        return 1
    if not _is_ignored(repo, ".claude/skills"):
        print("REFUSED: .claude/skills is not gitignored in %s" % repo, file=sys.stderr)
        return 2
    if _points_to(dst, src):
        print("ok: .claude/skills already resolves to .agents/skills")
        return 0
    if os.path.lexists(dst):
        print("REFUSED: %s already exists and points elsewhere" % dst, file=sys.stderr)
        return 2
    os.makedirs(claude_dir, exist_ok=True)
    if os.name == "nt":
        src_win = os.path.abspath(src).replace("/", "\\")
        dst_win = os.path.abspath(dst).replace("/", "\\")
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", dst_win, src_win],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", "replace").strip()
            print("ERROR: mklink failed: %s" % err, file=sys.stderr)
            return 1
    else:
        os.symlink("../.agents/skills", dst)
    ok, msg = check_repo(repo)
    print(msg)
    return 0 if ok else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", metavar="REPO", help="Check adapter link state")
    group.add_argument("--apply", metavar="REPO", help="Create adapter link if gitignored")
    args = parser.parse_args(argv)
    if args.check:
        ok, msg = check_repo(args.check)
        print(msg)
        return 0 if ok else 1
    return apply_repo(args.apply)


if __name__ == "__main__":
    sys.exit(main())
