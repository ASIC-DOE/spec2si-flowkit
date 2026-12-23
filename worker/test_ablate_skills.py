"""Unit tests for worker.ablate_skills matched-budget 3-arm ablation harness.

Run: py -3 -m unittest worker.test_ablate_skills -v
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from worker.ablate_skills import format_markdown, run_ablation

CALC_BUG = "def add(a, b):\n    return a - b\n"
CALC_FIX = "def add(a, b):\n    return a + b\n"
ACCEPT = "from calc import add\nassert add(2, 3) == 5\nprint('ok')\n"


def _git(repo, *args):
    subprocess.run(
        ["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        + list(args),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


def _skill_md(name, roles, extra=""):
    return (
        "---\n"
        "name: %s\n"
        "description: Test skill %s.\n"
        "metadata:\n"
        "  spec2si_schema: 1\n"
        "  pack: core\n"
        "  roles: %s\n"
        "  disclosure: public\n"
        "  policy_rules: []\n"
        "  updated: \"2026-12-23\"\n"
        "---\n\n"
        "# %s\n\n"
        "MARKER_%s\n%s\n"
        "## Compact Invariants (SLM)\n\n"
        "- INVARIANT_%s\n"
    ) % (name, name, roles, name, name.upper(), extra, name.upper())


def _fake_harness(name, prompt, cwd, budget, timeout, record_dir, model=None, transcript=False):
    _write(os.path.join(cwd, "calc.py"), CALC_FIX)
    raw = os.path.join(record_dir, "harness.jsonl")
    _write(raw, "{}\n")
    return dict(
        ok=True,
        proposal={
            "action": "patch",
            "summary": "fix add",
            "observations": ["found subtraction"],
            "hypotheses": ["should add"],
            "files_changed": ["calc.py"],
            "stop_reason": "",
            "question": "",
            "experiment_gate": "",
            "experiment_parameters": "",
        },
        cost_usd=0.05,
        turns=1,
        tokens=120,
        seconds=0.1,
        error=None,
        raw=raw,
    )


class TestAblateSkills(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ablate-skills-")
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.repo = os.path.join(self.root, "repo")
        self.state = os.path.join(self.root, "state")
        os.mkdir(self.repo)

        _write(os.path.join(self.repo, "calc.py"), CALC_BUG)
        _write(os.path.join(self.repo, "check_accept.py"), ACCEPT)
        profiles_src = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "skills", "profiles.json",
        )
        with open(profiles_src, "r", encoding="utf-8") as fh:
            _write(os.path.join(self.repo, "skills", "profiles.core.json"), fh.read())

        _write(os.path.join(self.repo, ".agents", "skills", "spec2si-em-sim", "SKILL.md"),
               _skill_md("spec2si-em-sim", "[em-sim]", "Compact EM rule.\n"))
        _write(os.path.join(self.repo, ".agents", "skills", "spec2si-cluster-ops", "SKILL.md"),
               _skill_md("spec2si-cluster-ops", "[em-sim]", "Compact cluster rule.\n"))
        bulk = "Unrelated domain guidance line.\n" * 60
        for other in ("spec2si-pic-sim", "spec2si-sfq-design", "spec2si-digital-design"):
            _write(os.path.join(self.repo, ".agents", "skills", other, "SKILL.md"),
                   _skill_md(other, "[supervisor]", bulk))

        _git(self.repo, "init", "-q")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "base")

        self.contract_path = os.path.join(self.root, "contract.json")
        contract = {
            "schema": 1,
            "id": "ablate-demo",
            "kind": "maintenance",
            "goal": "make add() add",
            "repo": self.repo,
            "role": "em-sim",
            "editable": ["calc.py"],
            "gates": [
                {"name": "accept", "run": [sys.executable, "check_accept.py"],
                 "acceptance": True, "protects": ["check_accept.py"]},
            ],
            "budget": {"rounds": 2, "usd": 2.0, "minutes": 5, "per_round_usd": 1.0},
        }
        with open(self.contract_path, "w", encoding="utf-8") as fh:
            json.dump(contract, fh)

    def test_three_arm_ablation_and_token_reduction(self):
        report = run_ablation(
            contract_paths=[self.contract_path],
            state_dir=self.state,
            conditions=("none", "monolithic", "role-scoped"),
            harness=_fake_harness,
        )
        by_cond = {r["condition"]: r for r in report["runs"]}
        self.assertEqual(set(("none", "monolithic", "role-scoped")), set(by_cond.keys()))
        for cond, row in by_cond.items():
            self.assertEqual("ready-for-review", row["status"], cond)

        self.assertIsNone(by_cond["none"]["skill_bundle_sha256"])
        self.assertEqual(64, len(by_cond["monolithic"]["skill_bundle_sha256"]))
        self.assertEqual(64, len(by_cond["role-scoped"]["skill_bundle_sha256"]))
        self.assertNotEqual(
            by_cond["monolithic"]["skill_bundle_sha256"],
            by_cond["role-scoped"]["skill_bundle_sha256"],
        )
        self.assertLess(by_cond["role-scoped"]["skill_tokens"], by_cond["monolithic"]["skill_tokens"])
        self.assertLess(by_cond["role-scoped"]["prompt_tokens_est"], by_cond["monolithic"]["prompt_tokens_est"])
        self.assertEqual(0, by_cond["none"]["skill_tokens"])

        md = format_markdown(report)
        self.assertIn("# Skill Ablation Summary", md)
        self.assertIn("| role-scoped |", md)
        self.assertIn("| monolithic |", md)
        self.assertIn("| none |", md)

    def test_negative_controls(self):
        with self.assertRaises(ValueError):
            run_ablation([self.contract_path], self.state, conditions="bogus", harness=_fake_harness)
        no_role_path = os.path.join(self.root, "no_role.json")
        with open(self.contract_path, "r", encoding="utf-8") as fh:
            c = json.load(fh)
        c.pop("role")
        with open(no_role_path, "w", encoding="utf-8") as fh:
            json.dump(c, fh)
        with self.assertRaises(ValueError):
            run_ablation([no_role_path], self.state, conditions="role-scoped", harness=_fake_harness)


if __name__ == "__main__":
    unittest.main()
