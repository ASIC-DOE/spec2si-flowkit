#!/usr/bin/env python3
"""Compile a role-scoped, budget-bounded spec2si skill pack.

Stdlib-only, Python 3.6.8+. Vendored from spec2si-flowkit via sync.py.

Usage:
  python3 skills/compile.py --repo . --role supervisor
  python3 skills/compile.py --repo . --infer-cwd analog/layout --format json
  python3 skills/compile.py --repo . --role em-sim --tier onsite-120b --endpoint bnl-brain
  python3 skills/compile.py --repo . --role analog-schematic --tier local-slm --endpoint local
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_FALLBACK = os.path.dirname(HERE)
if REPO_FALLBACK not in sys.path:
    sys.path.insert(0, REPO_FALLBACK)

from skills import (  # noqa: E402
    DISCLOSURE_RANK,
    DISCLOSURE_TIERS,
    ENDPOINTS,
    MODEL_TIERS,
    ONSITE_ENDPOINTS,
)
from skills.frontmatter import estimate_tokens, extract_slm_block, parse_skill_md  # noqa: E402


class DisclosureError(ValueError):
    """Raised when a requested endpoint/disclosure combination violates NDA policy."""


def _sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _load_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_profiles(repo):
    """Load core profiles and merge optional skills/profiles.local.json."""
    core_path = os.path.join(repo, "skills", "profiles.core.json")
    if not os.path.isfile(core_path):
        core_path = os.path.join(repo, "skills", "profiles.json")
    if not os.path.isfile(core_path):
        raise FileNotFoundError("no profiles.core.json or profiles.json under %s/skills" % repo)
    data = _load_json(core_path)
    profiles = {}
    for role, cfg in data.get("profiles", {}).items():
        profiles[role] = {
            "description": cfg.get("description", ""),
            "mandatory": list(cfg.get("mandatory", [])),
            "discoverable": cfg.get("discoverable", []),
            "budgets": dict(cfg.get("budgets", {})),
            "path_hints": list(cfg.get("path_hints", [])),
            "local_path_hints": [],
        }
    local_path = os.path.join(repo, "skills", "profiles.local.json")
    if os.path.isfile(local_path):
        local_data = _load_json(local_path)
        for role, ov in local_data.get("profiles", {}).items():
            if role not in profiles:
                profiles[role] = {
                    "description": ov.get("description", ""),
                    "mandatory": list(ov.get("mandatory", [])),
                    "discoverable": ov.get("discoverable", []),
                    "budgets": dict(ov.get("budgets", {})),
                    "path_hints": [],
                    "local_path_hints": list(ov.get("path_hints", [])),
                }
            else:
                if ov.get("description"):
                    profiles[role]["description"] = ov["description"]
                for s in ov.get("extra_mandatory", []):
                    if s not in profiles[role]["mandatory"]:
                        profiles[role]["mandatory"].append(s)
                if "path_hints" in ov:
                    profiles[role]["local_path_hints"] = list(ov["path_hints"])
                if "budgets" in ov:
                    profiles[role]["budgets"].update(ov["budgets"])
    return profiles


def _norm_rel(path):
    return path.replace("\\", "/").strip("/")


def infer_role(repo, cwd=None, env=None, profiles=None):
    """Deterministically infer role from SPEC2SI_ROLE or cwd path hints.

    Returns (role, reason). Local path_hints take precedence over core hints.
    """
    env = os.environ if env is None else env
    profiles = load_profiles(repo) if profiles is None else profiles
    forced = env.get("SPEC2SI_ROLE", "").strip()
    if forced:
        if forced not in profiles:
            raise ValueError("SPEC2SI_ROLE=%r is not a known role" % (forced,))
        return forced, "env:SPEC2SI_ROLE"
    rel = ""
    if cwd:
        abs_repo = os.path.normcase(os.path.abspath(repo))
        abs_cwd = os.path.normcase(os.path.abspath(cwd))
        if abs_cwd == abs_repo:
            rel = ""
        elif abs_cwd.startswith(abs_repo + os.sep):
            rel = _norm_rel(os.path.relpath(cwd, repo)).lower()
        else:
            rel = _norm_rel(cwd).lower()
    if rel:
        padded = "/" + rel + "/"
        local_matches = []
        core_matches = []
        for role, cfg in sorted(profiles.items()):
            for hint in cfg.get("local_path_hints", []):
                h = _norm_rel(hint).lower()
                if h and (h in rel or ("/" + h + "/") in padded or rel.startswith(h)):
                    local_matches.append((len(h), role, "local_hint:" + hint))
            for hint in cfg.get("path_hints", []):
                h = _norm_rel(hint).lower()
                if h and (h in rel or ("/" + h + "/") in padded or rel.startswith(h)):
                    core_matches.append((len(h), role, "core_hint:" + hint))
        if local_matches:
            local_matches.sort(key=lambda item: (-item[0], item[1]))
            return local_matches[0][1], local_matches[0][2]
        if core_matches:
            core_matches.sort(key=lambda item: (-item[0], item[1]))
            return core_matches[0][1], core_matches[0][2]
    return "supervisor", "default"


def _scan_skills_dir(base_dir, source_tag):
    found = {}
    if not os.path.isdir(base_dir):
        return found
    for entry in sorted(os.listdir(base_dir)):
        skill_file = os.path.join(base_dir, entry, "SKILL.md")
        if not os.path.isfile(skill_file):
            continue
        with open(skill_file, "rb") as fh:
            raw = fh.read()
        text = raw.decode("utf-8", errors="replace")
        meta, body = parse_skill_md(text)
        md = meta.get("metadata")
        if not isinstance(md, dict):
            md = {}
        name = meta.get("name") or entry
        found[name] = {
            "name": name,
            "dir": entry,
            "path": skill_file,
            "source": source_tag,
            "description": str(meta.get("description") or "").strip(),
            "metadata": md,
            "disclosure": str(md.get("disclosure") or "public"),
            "roles": list(md.get("roles") or []),
            "body": body.strip(),
            "slm_block": extract_slm_block(body),
            "sha256": _sha256_bytes(raw),
        }
    return found


def discover_skills(repo, endpoint="cloud", disclosure="port-internal"):
    """Scan .agents/skills and (when authorized on-site) tech/private/skills."""
    skills = _scan_skills_dir(os.path.join(repo, ".agents", "skills"), "repo")
    if endpoint in ONSITE_ENDPOINTS and disclosure == "onsite-only":
        private = _scan_skills_dir(os.path.join(repo, "tech", "private", "skills"), "private")
        for name, item in private.items():
            skills[name] = item
    return skills


def _git_state(repo):
    state = {"head": "unknown", "branch": "unknown", "dirty": -1}
    if not os.path.exists(os.path.join(repo, ".git")):
        return state
    try:
        head = subprocess.check_output(
            ["git", "-C", repo, "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            timeout=2,
        ).decode("utf-8", "replace").strip()
        branch = subprocess.check_output(
            ["git", "-C", repo, "rev-parse", "--abbrev-ref", "HEAD"],
            stderr=subprocess.DEVNULL,
            timeout=2,
        ).decode("utf-8", "replace").strip()
        porcelain = subprocess.check_output(
            ["git", "-C", repo, "status", "--porcelain", "--untracked-files=no"],
            stderr=subprocess.DEVNULL,
            timeout=2,
        ).decode("utf-8", "replace").splitlines()
        state = {"head": head or "unknown", "branch": branch or "unknown", "dirty": len(porcelain)}
    except Exception:
        pass
    return state


def _clip_tokens(text, max_tokens):
    if max_tokens <= 0:
        return "", False
    if estimate_tokens(text) <= max_tokens:
        return text, False
    marker = "\n... [clipped to token budget]"
    max_chars = max(0, max_tokens * 4 - len(marker))
    if max_chars <= 0:
        return "", True
    clipped = text[:max_chars]
    nl = clipped.rfind("\n")
    if nl > max_chars // 2:
        clipped = clipped[:nl]
    return clipped.rstrip() + marker, True


def _render_skill_for_tier(skill, tier, budget):
    if tier == "local-slm":
        body = skill["slm_block"] or skill["description"]
        content = "### " + skill["name"] + "\n" + body.strip()
        return _clip_tokens(content, budget)
    if tier == "onsite-120b":
        full = "### " + skill["name"] + "\n" + skill["body"]
        if estimate_tokens(full) <= budget:
            return full, False
        compact = "### " + skill["name"] + "\n" + (skill["slm_block"] or skill["description"])
        return _clip_tokens(compact, budget)
    # frontier
    full = "### " + skill["name"] + "\n" + skill["body"]
    return _clip_tokens(full, budget)


def compile_bundle(
    repo,
    role=None,
    infer_cwd=None,
    tier="frontier",
    disclosure=None,
    endpoint="cloud",
    extra_skills=(),
    include_git=True,
):
    """Compile a bounded skill bundle dict for the requested role/tier/endpoint."""
    if tier not in MODEL_TIERS:
        raise ValueError("unknown tier %r (expected one of %s)" % (tier, MODEL_TIERS))
    if endpoint not in ENDPOINTS:
        raise ValueError("unknown endpoint %r (expected one of %s)" % (endpoint, ENDPOINTS))
    if disclosure is None:
        disclosure = "port-internal" if endpoint == "cloud" else "onsite-only"
    if disclosure not in DISCLOSURE_TIERS:
        raise ValueError("unknown disclosure %r (expected one of %s)" % (disclosure, DISCLOSURE_TIERS))
    if endpoint == "cloud" and disclosure == "onsite-only":
        raise DisclosureError(
            "refusing onsite-only disclosure for cloud endpoint (fail-closed)"
        )

    profiles = load_profiles(repo)
    if role:
        if role not in profiles:
            raise ValueError("unknown role %r (known: %s)" % (role, ", ".join(sorted(profiles))))
        role_reason = "explicit"
    else:
        role, role_reason = infer_role(repo, cwd=infer_cwd, profiles=profiles)

    prof = profiles[role]
    max_rank = DISCLOSURE_RANK[disclosure]
    # Also scan repo dir unfiltered to detect forbidden onsite-only explicit selections.
    all_repo_skills = _scan_skills_dir(os.path.join(repo, ".agents", "skills"), "repo")
    skills = discover_skills(repo, endpoint=endpoint, disclosure=disclosure)

    requested_mandatory = list(prof["mandatory"])
    for extra in extra_skills:
        if extra and extra not in requested_mandatory:
            requested_mandatory.append(extra)

    # Check explicit/mandatory skills against fail-closed disclosure policy.
    for sname in requested_mandatory:
        item = all_repo_skills.get(sname)
        if item and item["disclosure"] == "onsite-only" and endpoint == "cloud":
            raise DisclosureError(
                "skill %r is onsite-only and cannot be sent to cloud endpoint" % (sname,)
            )

    # Auto-include port-* overlays and authorized private skills matching this role.
    auto_overlays = []
    for sname, item in sorted(skills.items()):
        if item["disclosure"] not in DISCLOSURE_RANK:
            continue
        if DISCLOSURE_RANK[item["disclosure"]] > max_rank:
            continue
        is_overlay = sname.startswith("port-") or item["source"] == "private"
        if is_overlay and role in item["roles"] and sname not in requested_mandatory:
            auto_overlays.append(sname)
    requested_mandatory.extend(auto_overlays)

    selected = []
    missing = []
    for sname in requested_mandatory:
        item = skills.get(sname)
        if item is None:
            missing.append(sname)
            continue
        disc = item["disclosure"]
        if disc not in DISCLOSURE_RANK or DISCLOSURE_RANK[disc] > max_rank:
            continue
        selected.append(item)

    # Build discoverable list (metadata only).
    selected_names = set(item["name"] for item in selected)
    disc_spec = prof.get("discoverable", [])
    discoverable = []
    for sname, item in sorted(skills.items()):
        if sname in selected_names:
            continue
        disc = item["disclosure"]
        if disc not in DISCLOSURE_RANK or DISCLOSURE_RANK[disc] > max_rank:
            continue
        if disc_spec == "all" or sname in disc_spec:
            discoverable.append({
                "name": sname,
                "description": item["description"].replace("\n", " "),
                "disclosure": disc,
            })

    budget = int(prof.get("budgets", {}).get(tier, 0))
    if tier == "local-slm" and budget <= 0:
        # Never crash on supervisor SLM compilation; return minimal metadata header.
        budget = 0

    rendered_blocks = []
    used_tokens = 0
    clipped_any = False
    for item in selected:
        remaining = max(0, budget - used_tokens)
        if remaining <= 0:
            clipped_any = True
            break
        block, clipped = _render_skill_for_tier(item, tier, remaining)
        if block:
            rendered_blocks.append(block)
            used_tokens += estimate_tokens(block)
        if clipped:
            clipped_any = True

    digest_payload = {
        "role": role,
        "tier": tier,
        "disclosure": disclosure,
        "skills": sorted([[it["name"], it["sha256"]] for it in selected]),
    }
    bundle_sha = _sha256_bytes(
        json.dumps(digest_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    git_info = _git_state(repo) if include_git else {"head": "skipped", "branch": "skipped", "dirty": -1}

    return {
        "schema": 1,
        "repo": os.path.basename(os.path.abspath(repo)),
        "role": role,
        "role_reason": role_reason,
        "tier": tier,
        "endpoint": endpoint,
        "disclosure": disclosure,
        "budget_tokens": budget,
        "estimated_tokens": used_tokens,
        "clipped": clipped_any,
        "skill_bundle_sha256": bundle_sha,
        "git": git_info,
        "skills": [
            {
                "name": it["name"],
                "disclosure": it["disclosure"],
                "source": it["source"],
                "sha256": it["sha256"],
            }
            for it in selected
        ],
        "missing_skills": missing,
        "discoverable": discoverable,
        "rendered_blocks": rendered_blocks,
    }


def format_markdown(bundle):
    git = bundle["git"]
    lines = [
        "# spec2si Skill Briefing",
        "",
        "- Role: `%s` (%s) | Tier: `%s` | Endpoint: `%s` | Disclosure: `%s`" % (
            bundle["role"], bundle["role_reason"], bundle["tier"],
            bundle["endpoint"], bundle["disclosure"],
        ),
        "- Repo: `%s` | HEAD: `%s` (%s) | Dirty: `%s`" % (
            bundle["repo"], git["head"], git["branch"], git["dirty"],
        ),
        "- Bundle SHA-256: `%s` | Tokens: ~%d / %d%s" % (
            bundle["skill_bundle_sha256"], bundle["estimated_tokens"],
            bundle["budget_tokens"], " (clipped)" if bundle["clipped"] else "",
        ),
    ]
    if bundle["skills"]:
        lines.append("- Active skills: " + ", ".join("`%s`" % s["name"] for s in bundle["skills"]))
    if bundle["missing_skills"]:
        lines.append("- Absent pack skills: " + ", ".join("`%s`" % s for s in bundle["missing_skills"]))
    lines.append("")
    for block in bundle["rendered_blocks"]:
        lines.append(block)
        lines.append("")
    if bundle["discoverable"] and bundle["tier"] == "frontier":
        lines.append("## Discoverable skills (load on demand from `.agents/skills/<name>/SKILL.md`)")
        for d in bundle["discoverable"]:
            lines.append("- `%s`: %s" % (d["name"], d["description"][:140]))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def format_system_prompt(bundle):
    lines = [
        "Role: %s | Bundle: %s | Tier: %s | Disclosure: %s" % (
            bundle["role"], bundle["skill_bundle_sha256"][:12],
            bundle["tier"], bundle["disclosure"],
        ),
        "",
    ]
    for block in bundle["rendered_blocks"]:
        lines.append(block)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compile a role-scoped spec2si skill briefing.")
    parser.add_argument("--repo", default=".", help="Repository root path")
    parser.add_argument("--role", default=None, help="Explicit role name")
    parser.add_argument("--infer-cwd", default=None, help="Working directory used to infer role")
    parser.add_argument("--tier", default="frontier", choices=MODEL_TIERS)
    parser.add_argument("--endpoint", default="cloud", choices=ENDPOINTS)
    parser.add_argument("--disclosure", default=None, choices=DISCLOSURE_TIERS)
    parser.add_argument("--format", dest="fmt", default="markdown",
                        choices=("markdown", "json", "system-prompt"))
    parser.add_argument("--extra-skill", action="append", default=[],
                        help="Additional skill name to include (repeatable)")
    args = parser.parse_args(argv)
    try:
        bundle = compile_bundle(
            repo=args.repo,
            role=args.role,
            infer_cwd=args.infer_cwd,
            tier=args.tier,
            disclosure=args.disclosure,
            endpoint=args.endpoint,
            extra_skills=tuple(args.extra_skill),
        )
    except DisclosureError as exc:
        print("DISCLOSURE REFUSED: %s" % exc, file=sys.stderr)
        return 2
    except (ValueError, OSError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1

    if args.fmt == "json":
        out = dict(bundle)
        out.pop("rendered_blocks", None)
        print(json.dumps(out, indent=2, sort_keys=True))
    elif args.fmt == "system-prompt":
        print(format_system_prompt(bundle), end="")
    else:
        print(format_markdown(bundle), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
