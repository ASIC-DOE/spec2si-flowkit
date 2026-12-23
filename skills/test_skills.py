#!/usr/bin/env python3
"""Schema, budget, policy-ID, and disclosure gate for spec2si Agent Skills.

Usage:
  python3 skills/test_skills.py <repo-root>
  python3 skills/test_skills.py --self-test

Stdlib-only, Python 3.6.8+. Vendored from spec2si-flowkit via sync.py.
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_FALLBACK = os.path.dirname(HERE)
if REPO_FALLBACK not in sys.path:
    sys.path.insert(0, REPO_FALLBACK)

from skills import (  # noqa: E402
    DISCLOSURE_TIERS,
    MAX_SHIM_LINES,
    MAX_SKILL_LINES,
    MAX_SLM_TOKENS,
    SCHEMA_VERSION,
)
from skills.compile import DisclosureError, compile_bundle, infer_role, load_profiles  # noqa: E402
from skills.frontmatter import estimate_tokens, extract_slm_block, parse_skill_md  # noqa: E402
from skills.session_hook import build_response  # noqa: E402


def _known_policy_rules(repo):
    rules = set()
    for rel in ("policy/flow_policy.core.json", "analog/specs/flow_policy.json"):
        path = os.path.join(repo, rel.replace("/", os.sep))
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            for item in data.get("rules", []):
                if isinstance(item, dict) and item.get("id"):
                    rules.add(item["id"])
    return rules


def check_repo(repo):
    """Validate all skills, root shims, and profile compilations under repo."""
    errors = []
    try:
        profiles = load_profiles(repo)
    except (OSError, ValueError) as exc:
        return ["failed to load profiles: %s" % exc]

    valid_roles = set(profiles.keys())
    known_rules = _known_policy_rules(repo)
    skills_dir = os.path.join(repo, ".agents", "skills")
    if not os.path.isdir(skills_dir):
        return ["missing .agents/skills directory"]

    entries = sorted(os.listdir(skills_dir))
    checked = 0
    for entry in entries:
        full_dir = os.path.join(skills_dir, entry)
        if not os.path.isdir(full_dir):
            continue
        skill_path = os.path.join(full_dir, "SKILL.md")
        if not os.path.isfile(skill_path):
            errors.append("%s: missing SKILL.md" % entry)
            continue
        checked += 1
        with open(skill_path, "r", encoding="utf-8") as fh:
            text = fh.read()
        lines = text.splitlines()
        if len(lines) > MAX_SKILL_LINES:
            errors.append("%s: %d lines exceeds limit %d" % (entry, len(lines), MAX_SKILL_LINES))
        try:
            meta, body = parse_skill_md(text)
        except ValueError as exc:
            errors.append("%s: bad frontmatter: %s" % (entry, exc))
            continue
        if meta.get("name") != entry:
            errors.append("%s: frontmatter name %r != directory name" % (entry, meta.get("name")))
        if not str(meta.get("description") or "").strip():
            errors.append("%s: empty description" % entry)
        md = meta.get("metadata")
        if not isinstance(md, dict):
            errors.append("%s: missing metadata mapping" % entry)
            continue
        if md.get("spec2si_schema") != SCHEMA_VERSION:
            errors.append("%s: metadata.spec2si_schema %r != %d" % (
                entry, md.get("spec2si_schema"), SCHEMA_VERSION))
        disc = md.get("disclosure")
        if disc not in DISCLOSURE_TIERS:
            errors.append("%s: invalid disclosure %r" % (entry, disc))
        roles = md.get("roles")
        if not isinstance(roles, list) or not roles:
            errors.append("%s: metadata.roles must be a non-empty list" % entry)
        else:
            for r in roles:
                if r not in valid_roles:
                    errors.append("%s: unknown role %r in metadata.roles" % (entry, r))
        prules = md.get("policy_rules") or []
        if known_rules and isinstance(prules, list):
            for rid in prules:
                if rid not in known_rules:
                    errors.append("%s: unknown policy_rules id %r" % (entry, rid))
        slm = extract_slm_block(body)
        if not slm.strip():
            errors.append("%s: missing '## Compact Invariants (SLM)' section" % entry)
        else:
            slm_tok = estimate_tokens(slm)
            if slm_tok > MAX_SLM_TOKENS:
                errors.append("%s: SLM block ~%d tokens exceeds limit %d" % (
                    entry, slm_tok, MAX_SLM_TOKENS))

    if checked == 0:
        errors.append("no SKILL.md files found under .agents/skills/")

    for shim in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
        sp = os.path.join(repo, shim)
        if os.path.isfile(sp):
            with open(sp, "r", encoding="utf-8") as fh:
                nlines = len(fh.read().splitlines())
            if nlines > MAX_SHIM_LINES:
                errors.append("%s: %d lines exceeds shim limit %d" % (shim, nlines, MAX_SHIM_LINES))

    for role in sorted(profiles.keys()):
        for tier, endpoint in (("frontier", "cloud"), ("local-slm", "local")):
            try:
                compile_bundle(repo, role=role, tier=tier, endpoint=endpoint, include_git=False)
            except Exception as exc:  # noqa: BLE001
                errors.append("compile(%s, %s, %s) failed: %s" % (role, tier, endpoint, exc))

    return errors


def _write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


def _valid_skill(name, disclosure="public", roles="[supervisor]", policy_rules="[r1]", extra=""):
    return (
        "---\n"
        "name: %s\n"
        "description: Demo skill for self-test.\n"
        "metadata:\n"
        "  spec2si_schema: 1\n"
        "  pack: core\n"
        "  roles: %s\n"
        "  disclosure: %s\n"
        "  policy_rules: %s\n"
        "  updated: \"2026-12-23\"\n"
        "---\n\n"
        "# %s\n\n"
        "Body text.\n%s\n"
        "## Compact Invariants (SLM)\n\n"
        "- Follow the contract.\n"
    ) % (name, roles, disclosure, policy_rules, name, extra)


def self_test():
    """Negative controls: prove every gate actually fails when violated."""
    tmp = tempfile.mkdtemp(prefix="skills-selftest-")
    try:
        # Baseline valid repo
        _write(os.path.join(tmp, "policy", "flow_policy.core.json"),
               json.dumps({"rules": [{"id": "r1"}]}))
        src_profiles = os.path.join(REPO_FALLBACK, "skills", "profiles.json")
        _write(os.path.join(tmp, "skills", "profiles.core.json"),
               open(src_profiles, "r", encoding="utf-8").read())
        _write(os.path.join(tmp, ".agents", "skills", "spec2si-supervisor", "SKILL.md"),
               _valid_skill("spec2si-supervisor"))
        _write(os.path.join(tmp, "AGENTS.md"), "# AGENTS\n")

        errs = check_repo(tmp)
        if errs:
            print("SELF-TEST FAIL: valid fixture failed: %r" % (errs,))
            return 1

        # 1. Broken frontmatter
        bad_fm = os.path.join(tmp, ".agents", "skills", "bad-fm", "SKILL.md")
        _write(bad_fm, "# no frontmatter here\n")
        if not any("bad-fm" in e for e in check_repo(tmp)):
            print("SELF-TEST FAIL: broken frontmatter was not caught")
            return 1
        shutil.rmtree(os.path.dirname(bad_fm))

        # 2. Oversized skill (>250 lines)
        big = os.path.join(tmp, ".agents", "skills", "too-big", "SKILL.md")
        _write(big, _valid_skill("too-big", extra="\n".join(["line"] * 260)))
        if not any("too-big" in e and "exceeds limit" in e for e in check_repo(tmp)):
            print("SELF-TEST FAIL: oversized skill was not caught")
            return 1
        shutil.rmtree(os.path.dirname(big))

        # 3. Unknown policy_rules ID
        bad_rule = os.path.join(tmp, ".agents", "skills", "bad-rule", "SKILL.md")
        _write(bad_rule, _valid_skill("bad-rule", policy_rules="[no-such-rule]"))
        if not any("no-such-rule" in e for e in check_repo(tmp)):
            print("SELF-TEST FAIL: unknown policy_rules ID was not caught")
            return 1
        shutil.rmtree(os.path.dirname(bad_rule))

        # 4. Oversized root shim (>80 lines)
        _write(os.path.join(tmp, "CLAUDE.md"), "\n".join(["x"] * 85) + "\n")
        if not any("CLAUDE.md" in e and "exceeds shim limit" in e for e in check_repo(tmp)):
            print("SELF-TEST FAIL: oversized shim was not caught")
            return 1
        os.remove(os.path.join(tmp, "CLAUDE.md"))

        # 5. Disclosure fail-closed: onsite-only skill -> cloud MUST raise DisclosureError
        priv = os.path.join(tmp, "tech", "private", "skills", "priv-secret", "SKILL.md")
        _write(priv, _valid_skill("priv-secret", disclosure="onsite-only", roles="[em-sim]"))
        raised = False
        try:
            compile_bundle(tmp, role="em-sim", endpoint="cloud", disclosure="onsite-only")
        except DisclosureError:
            raised = True
        if not raised:
            print("SELF-TEST FAIL: cloud + onsite-only did not raise DisclosureError")
            return 1

        # 6. onsite-only skill inside .agents/skills targeted as extra_skill -> cloud fails closed
        repo_priv = os.path.join(tmp, ".agents", "skills", "repo-secret", "SKILL.md")
        _write(repo_priv, _valid_skill("repo-secret", disclosure="onsite-only", roles="[em-sim]"))
        raised2 = False
        try:
            compile_bundle(tmp, role="em-sim", endpoint="cloud", disclosure="port-internal",
                           extra_skills=("repo-secret",))
        except DisclosureError:
            raised2 = True
        if not raised2:
            print("SELF-TEST FAIL: explicit onsite-only skill on cloud did not raise")
            return 1
        shutil.rmtree(os.path.dirname(repo_priv))

        # 7. onsite-only skill -> bnl-brain succeeds and includes it
        b_onsite = compile_bundle(tmp, role="em-sim", endpoint="bnl-brain", disclosure="onsite-only")
        if "priv-secret" not in [s["name"] for s in b_onsite["skills"]]:
            print("SELF-TEST FAIL: bnl-brain did not receive matching onsite-only skill")
            return 1

        # 8. Role inference checks
        expected = [
            ("analog/layout/foo", "analog-layout"),
            ("em/rfpro", "em-sim"),
            ("sfqtime/arcs", "sfq-design"),
            ("tech/wp4/fdtd", "em-sim"),
            ("tech/wp3/ic", "pic-sim"),
        ]
        for rel, want in expected:
            got, _ = infer_role(tmp, cwd=os.path.join(tmp, rel), env={})
            if got != want:
                print("SELF-TEST FAIL: infer_role(%r) = %r, want %r" % (rel, got, want))
                return 1

        # 9. Bundle SHA-256 changes when skill content changes
        b1 = compile_bundle(tmp, role="supervisor", endpoint="cloud")
        _write(os.path.join(tmp, ".agents", "skills", "spec2si-supervisor", "SKILL.md"),
               _valid_skill("spec2si-supervisor", extra="Mutated.\n"))
        b2 = compile_bundle(tmp, role="supervisor", endpoint="cloud")
        if b1["skill_bundle_sha256"] == b2["skill_bundle_sha256"]:
            print("SELF-TEST FAIL: bundle SHA-256 did not change after skill mutation")
            return 1

        # 10. session_hook.py response structure
        resp = build_response({"cwd": tmp})
        hso = resp.get("hookSpecificOutput") or {}
        if hso.get("hookEventName") != "SessionStart" or not hso.get("additionalContext"):
            print("SELF-TEST FAIL: session_hook returned unexpected shape: %r" % (resp,))
            return 1

        print("skills self-test: PASS (10 negative/functional controls)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args == ["--self-test"]:
        return self_test()
    repo = args[0] if args else "."
    errors = check_repo(repo)
    if errors:
        print("skills check: FAIL (%d issue(s))" % len(errors))
        for e in errors:
            print("  - %s" % e)
        return 1
    print("skills check: PASS (%s)" % repo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
