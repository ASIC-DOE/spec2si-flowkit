"""Matched-budget A/B ablation harness for spec2si Agent Skills.

Compares three skill-loading arms on identical task contracts, base commits,
and verification gates:

  - none        : no compiled role skills injected into the worker prompt
  - monolithic  : full monolithic standing instructions (or all repo SKILL.md
                  files concatenated) injected without role scoping
  - role-scoped : contract's declared role bundle compiled via skills/compile.py

Usage:
    py -3 -m worker.ablate_skills \
        --contracts task1.json task2.json \
        --state-dir C:/dev/.spec2si-job-state/ablate \
        --conditions none,monolithic,role-scoped \
        --monolithic-file CLAUDE.md \
        --output-json ablate.json \
        --output-md ablate.md

Stdlib-only, Python 3.6.8+, ASCII-only console output.
"""
import argparse
import copy
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from skills.frontmatter import estimate_tokens  # noqa: E402
from worker.controller import Run, load_contract  # noqa: E402

VALID_CONDITIONS = ("none", "monolithic", "role-scoped")


def _sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _load_monolithic_text(repo, monolithic_file=None):
    if monolithic_file:
        path = monolithic_file
        if not os.path.isabs(path):
            cand = os.path.join(repo, path)
            if os.path.isfile(cand):
                path = cand
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read(), os.path.abspath(path)
    skills_dir = os.path.join(repo, ".agents", "skills")
    chunks = []
    if os.path.isdir(skills_dir):
        for entry in sorted(os.listdir(skills_dir)):
            sp = os.path.join(skills_dir, entry, "SKILL.md")
            if os.path.isfile(sp):
                with open(sp, "r", encoding="utf-8") as fh:
                    chunks.append("<!-- %s -->\n%s" % (entry, fh.read().strip()))
    if chunks:
        return "\n\n".join(chunks) + "\n", "<all:.agents/skills>"
    for fallback in ("CLAUDE.md", "AGENTS.md"):
        fp = os.path.join(repo, fallback)
        if os.path.isfile(fp):
            with open(fp, "r", encoding="utf-8") as fh:
                return fh.read(), fp
    raise ValueError("no monolithic file or .agents/skills/*/SKILL.md found in %s" % repo)


class _MonolithicRun(Run):
    """Run subclass that injects a monolithic briefing without altering git."""

    def __init__(self, contract, state_dir, monolithic_text, monolithic_source, harness=None):
        super(_MonolithicRun, self).__init__(contract, state_dir, harness=harness)
        self._mono_text = monolithic_text
        self._mono_source = monolithic_source

    def compile_skills(self):
        sha = _sha256_text(self._mono_text)
        est = estimate_tokens(self._mono_text)
        self.skill_text = self._mono_text
        self.skill_bundle = {
            "schema": 1,
            "role": "monolithic",
            "tier": "monolithic",
            "endpoint": "ablation",
            "disclosure": "port-internal",
            "skill_bundle_sha256": sha,
            "estimated_tokens": est,
            "budget_tokens": None,
            "clipped": False,
            "skills": [{"name": self._mono_source, "tokens": est}],
        }
        brief = os.path.join(self.dir, "skill_briefing.md")
        with open(brief, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(self.skill_text)
        return self.skill_bundle


def _wrap_harness(base_harness, counter):
    def wrapped(name, prompt, cwd, budget, timeout, record_dir, model=None, transcript=False):
        counter["prompt_chars"] += len(prompt or "")
        counter["prompt_tokens_est"] += estimate_tokens(prompt or "")
        counter["calls"] += 1
        return base_harness(name, prompt, cwd, budget, timeout, record_dir,
                            model=model, transcript=transcript)
    return wrapped


def _parse_conditions(raw):
    if isinstance(raw, (list, tuple)):
        items = [str(c).strip() for c in raw if str(c).strip()]
    else:
        items = [c.strip() for c in str(raw).split(",") if c.strip()]
    if not items:
        raise ValueError("at least one condition required")
    for item in items:
        if item not in VALID_CONDITIONS:
            raise ValueError("unknown condition %r (expected subset of %s)" % (
                item, ", ".join(VALID_CONDITIONS)))
    return items


def run_ablation(contract_paths, state_dir, conditions=VALID_CONDITIONS,
                 monolithic_file=None, harness=None):
    """Run matched-budget skill ablation and return a structured report dict."""
    conds = _parse_conditions(conditions)
    if not contract_paths:
        raise ValueError("at least one contract path required")
    os.makedirs(state_dir, exist_ok=True)

    runs = []
    for cpath in contract_paths:
        base_contract = load_contract(cpath)
        if "role-scoped" in conds and not base_contract.get("role"):
            raise ValueError("contract %r has no 'role' for role-scoped arm" % base_contract["id"])
        mono_text = mono_src = None
        if "monolithic" in conds:
            mono_text, mono_src = _load_monolithic_text(base_contract["repo"], monolithic_file)

        for cond in conds:
            c = copy.deepcopy(base_contract)
            c["id"] = "%s-%s" % (base_contract["id"], cond)
            if cond == "none":
                c["role"] = None
                c["extra_skills"] = []
            elif cond == "monolithic":
                c["role"] = None
                c["extra_skills"] = []

            counter = {"prompt_chars": 0, "prompt_tokens_est": 0, "calls": 0}
            active_harness = _wrap_harness(harness, counter) if harness is not None else None

            if cond == "monolithic":
                runner = _MonolithicRun(c, state_dir, mono_text, mono_src, harness=active_harness)
            else:
                runner = Run(c, state_dir, harness=active_harness)

            out = runner.execute()
            run_dir = os.path.join(state_dir, out["run"])
            outcome_path = os.path.join(run_dir, "outcome.json")
            outcome = {}
            if os.path.isfile(outcome_path):
                with open(outcome_path, "r", encoding="utf-8") as fh:
                    outcome = json.load(fh)
            bundle = runner.skill_bundle or {}
            skill_tokens = int(bundle.get("estimated_tokens") or 0)
            prompt_tokens = counter["prompt_tokens_est"] if counter["calls"] else skill_tokens
            runs.append({
                "contract_id": base_contract["id"],
                "condition": cond,
                "run": out["run"],
                "status": out.get("status"),
                "passed": out.get("status") == "ready-for-review",
                "rounds": int(outcome.get("rounds") or 0),
                "cost_usd": float(outcome.get("cost_usd") or 0.0),
                "tokens": int(outcome.get("tokens") or 0),
                "seconds": float(outcome.get("seconds") or 0.0),
                "skill_role": bundle.get("role"),
                "skill_bundle_sha256": bundle.get("skill_bundle_sha256"),
                "skill_tokens": skill_tokens,
                "prompt_tokens_est": prompt_tokens,
                "harness_calls": counter["calls"],
            })

    summary = []
    for cond in conds:
        rows = [r for r in runs if r["condition"] == cond]
        n = len(rows)
        summary.append({
            "condition": cond,
            "n_runs": n,
            "pass_rate": round(sum(1 for r in rows if r["passed"]) / float(n), 4) if n else 0.0,
            "avg_skill_tokens": round(sum(r["skill_tokens"] for r in rows) / float(n), 1) if n else 0.0,
            "avg_prompt_tokens_est": round(sum(r["prompt_tokens_est"] for r in rows) / float(n), 1) if n else 0.0,
            "avg_cost_usd": round(sum(r["cost_usd"] for r in rows) / float(n), 4) if n else 0.0,
            "avg_rounds": round(sum(r["rounds"] for r in rows) / float(n), 2) if n else 0.0,
        })

    return {
        "schema": 1,
        "conditions": conds,
        "monolithic_file": monolithic_file,
        "summary": summary,
        "runs": runs,
    }


def format_markdown(report):
    """Render an ASCII Markdown summary and per-run table."""
    lines = [
        "# Skill Ablation Summary",
        "",
        "| Condition | Runs | Pass Rate | Avg Skill Tok | Avg Prompt Tok | Avg Rounds | Avg Cost (USD) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for s in report.get("summary", []):
        lines.append(
            "| %s | %d | %.1f%% | %.1f | %.1f | %.2f | %.4f |" % (
                s["condition"], s["n_runs"], s["pass_rate"] * 100.0,
                s["avg_skill_tokens"], s["avg_prompt_tokens_est"],
                s["avg_rounds"], s["avg_cost_usd"],
            )
        )
    lines.extend([
        "",
        "| Contract | Condition | Status | Skill Tok | Prompt Tok | Bundle SHA256 (12) |",
        "|---|---|---|---:|---:|---|",
    ])
    for r in report.get("runs", []):
        sha = (r.get("skill_bundle_sha256") or "-")[:12]
        lines.append(
            "| %s | %s | %s | %d | %d | `%s` |" % (
                r["contract_id"], r["condition"], r["status"],
                r["skill_tokens"], r["prompt_tokens_est"], sha,
            )
        )
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Matched-budget Agent Skills A/B ablation harness")
    ap.add_argument("--contracts", nargs="+", required=True, help="Task contract JSON paths")
    ap.add_argument("--state-dir", required=True, help="Worker run state directory")
    ap.add_argument("--conditions", default=",".join(VALID_CONDITIONS),
                    help="Comma-separated arms: none,monolithic,role-scoped")
    ap.add_argument("--monolithic-file", default=None,
                    help="Optional monolithic instruction file (else concat .agents/skills/*/SKILL.md)")
    ap.add_argument("--output-json", default=None, help="Write structured JSON report here")
    ap.add_argument("--output-md", default=None, help="Write Markdown table report here")
    args = ap.parse_args(argv)

    report = run_ablation(
        contract_paths=args.contracts,
        state_dir=args.state_dir,
        conditions=args.conditions,
        monolithic_file=args.monolithic_file,
    )
    if args.output_json:
        os.makedirs(os.path.dirname(os.path.abspath(args.output_json)), exist_ok=True)
        with open(args.output_json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(report, fh, indent=2, sort_keys=True)
            fh.write("\n")
    md = format_markdown(report)
    if args.output_md:
        os.makedirs(os.path.dirname(os.path.abspath(args.output_md)), exist_ok=True)
        with open(args.output_md, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(md)
    print(md.rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
