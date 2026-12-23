"""Phase 2 tests: role-scoped skill injection, fail-closed disclosure, gemini and openai-compat harnesses.

Run: py -3 -m unittest worker.test_phase2 -v
"""
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest

from worker import harness as harness_module
from worker.controller import Refusal, Run, load_contract

CALC_BUG = "def add(a, b):\n    return a - b\n"
CALC_FIX = "def add(a, b):\n    return a + b\n"
ACCEPT = "from calc import add\nassert add(2, 3) == 5, 'add(2, 3) != 5'\nprint('accept ok')\n"
OTHER = "import calc\nprint('other ok')\n"


def git(repo, *args):
    subprocess.run(
        ["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        + list(args),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


def skill_md(name, disclosure="public", roles="[em-sim]"):
    return (
        "---\n"
        "name: %s\n"
        "description: Test skill %s.\n"
        "metadata:\n"
        "  spec2si_schema: 1\n"
        "  pack: core\n"
        "  roles: %s\n"
        "  disclosure: %s\n"
        "  policy_rules: []\n"
        "  updated: \"2026-12-23\"\n"
        "---\n\n"
        "# %s\n\n"
        "MARKER_%s\n\n"
        "## Compact Invariants (SLM)\n\n"
        "- INVARIANT_%s\n"
    ) % (name, name, roles, disclosure, name, name.upper(), name.upper())


def full_proposal(action="patch", **extra):
    p = {
        "action": action,
        "summary": "applied fix",
        "observations": ["saw subtraction bug"],
        "hypotheses": ["should add instead"],
        "files_changed": ["calc.py"],
        "stop_reason": "",
        "question": "",
        "experiment_gate": "",
        "experiment_parameters": "",
    }
    p.update(extra)
    return p


class Phase2Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="worker-p2-")
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.repo = os.path.join(self.root, "repo")
        os.mkdir(self.repo)
        for name, text in (("calc.py", CALC_BUG), ("check_accept.py", ACCEPT), ("check_other.py", OTHER)):
            write(os.path.join(self.repo, name), text)
        profiles_src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                    "skills", "profiles.json")
        write(os.path.join(self.repo, "skills", "profiles.core.json"),
              open(profiles_src, "r", encoding="utf-8").read())
        write(os.path.join(self.repo, ".agents", "skills", "spec2si-em-sim", "SKILL.md"),
              skill_md("spec2si-em-sim", disclosure="public", roles="[em-sim]"))
        write(os.path.join(self.repo, ".agents", "skills", "spec2si-cluster-ops", "SKILL.md"),
              skill_md("spec2si-cluster-ops", disclosure="public", roles="[em-sim]"))
        git(self.repo, "init", "-q")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        self.state = os.path.join(self.root, "state")

    def make_contract(self, **overrides):
        c = {
            "schema": 1,
            "id": "p2-task",
            "kind": "maintenance",
            "goal": "make add() add",
            "repo": self.repo,
            "editable": ["calc.py"],
            "gates": [
                {"name": "accept", "run": [sys.executable, "check_accept.py"],
                 "acceptance": True, "protects": ["check_accept.py"]},
                {"name": "other", "run": [sys.executable, "check_other.py"]},
            ],
            "budget": {"rounds": 2, "usd": 4.0, "minutes": 10, "per_round_usd": 2.0},
        }
        c.update(overrides)
        path = os.path.join(self.root, "contract.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(c, fh)
        return load_contract(path)


class TestSkillInjectionAndDisclosure(Phase2Fixture):
    def test_role_skills_injected_and_stamped(self):
        seen = []

        def fake_harness(name, prompt, cwd, budget, timeout, record_dir, model=None, transcript=False):
            seen.append(prompt)
            write(os.path.join(cwd, "calc.py"), CALC_FIX)
            raw = os.path.join(record_dir, "harness.jsonl")
            write(raw, "{}\n")
            return dict(ok=True, proposal=full_proposal(), cost_usd=0.1, turns=1,
                        tokens=100, seconds=0.2, error=None, raw=raw)

        c = self.make_contract(role="em-sim")
        out = Run(c, self.state, harness=fake_harness).execute()
        self.assertEqual("ready-for-review", out["status"])
        self.assertIn("MARKER_SPEC2SI-EM-SIM", seen[0])

        run_dir = os.path.join(self.state, out["run"])
        self.assertTrue(os.path.isfile(os.path.join(run_dir, "skill_briefing.md")))
        review = json.load(open(os.path.join(run_dir, "review.json"), encoding="utf-8"))
        self.assertEqual("em-sim", review["skill_bundle"]["role"])
        self.assertEqual(64, len(review["skill_bundle"]["skill_bundle_sha256"]))
        review_md = open(os.path.join(run_dir, "review.md"), encoding="utf-8").read()
        self.assertIn("Skills: role=em-sim", review_md)
        outcome = json.load(open(os.path.join(run_dir, "outcome.json"), encoding="utf-8"))
        self.assertEqual("em-sim", outcome["skill_role"])
        self.assertEqual(review["skill_bundle"]["skill_bundle_sha256"], outcome["skill_bundle_sha256"])

        ledger = [json.loads(l) for l in open(os.path.join(run_dir, "ledger.jsonl"), encoding="utf-8")]
        pre = next(e for e in ledger if e["event"] == "preflight")
        self.assertEqual("em-sim", pre["skill_bundle"]["role"])

    def test_cloud_harness_refuses_onsite_only_skill(self):
        write(os.path.join(self.repo, ".agents", "skills", "port-secret", "SKILL.md"),
              skill_md("port-secret", disclosure="onsite-only", roles="[em-sim]"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "add onsite-only skill")
        c = self.make_contract(role="em-sim", extra_skills=["port-secret"], harness={"name": "claude"})
        with self.assertRaisesRegex(Refusal, "disclosure refused"):
            Run(c, self.state).execute()


class TestGeminiHarness(Phase2Fixture):
    def _write_fake_gemini(self, mode):
        script = os.path.join(self.root, "fake_gemini.py")
        if mode == "ok":
            body = (
                "import json, sys\n"
                "resp = json.dumps(%r)\n"
                "print(json.dumps({'response': resp, 'stats': {'total_tokens': 42}}))\n"
            ) % full_proposal("stop", stop_reason="done", question="none")
        else:
            body = "print('not json at all')\n"
        write(script, body)
        if os.name == "nt":
            wrapper = os.path.join(self.root, "fake_gemini.cmd")
            write(wrapper, '@echo off\n"%s" "%s" %%*\n' % (sys.executable, script))
            return wrapper
        wrapper = os.path.join(self.root, "fake_gemini.sh")
        write(wrapper, '#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, script))
        os.chmod(wrapper, 0o755)
        return wrapper

    def test_gemini_valid_and_invalid_json(self):
        old = os.environ.get("WORKER_GEMINI_EXE")
        try:
            os.environ["WORKER_GEMINI_EXE"] = self._write_fake_gemini("ok")
            rdir = os.path.join(self.root, "gem-ok")
            os.makedirs(rdir)
            out = harness_module.run("gemini", "hello", self.repo, 1.0, 30, rdir)
            self.assertTrue(out["ok"], out["error"])
            self.assertEqual("stop", out["proposal"]["action"])
            self.assertEqual(42, out["tokens"])

            os.environ["WORKER_GEMINI_EXE"] = self._write_fake_gemini("bad")
            rdir2 = os.path.join(self.root, "gem-bad")
            os.makedirs(rdir2)
            out2 = harness_module.run("gemini", "hello", self.repo, 1.0, 30, rdir2)
            self.assertFalse(out2["ok"])
            self.assertIn("JSON", out2["error"])
        finally:
            if old is None:
                os.environ.pop("WORKER_GEMINI_EXE", None)
            else:
                os.environ["WORKER_GEMINI_EXE"] = old


class TestOpenAICompatHarness(Phase2Fixture):
    def _start_server(self, handler_fn):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                code, resp = handler_fn(self.headers, body)
                raw = json.dumps(resp).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, fmt, *args):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return "http://127.0.0.1:%d/v1" % srv.server_address[1]

    def test_end_to_end_onsite_private_skill_and_file_edits(self):
        # Private onsite-only skill inside the repo (gitignored, not committed to worktree).
        write(os.path.join(self.repo, "tech", "private", "skills", "priv-em", "SKILL.md"),
              skill_md("priv-em", disclosure="onsite-only", roles="[em-sim]"))
        seen_bodies = []

        def handle(headers, body):
            seen_bodies.append((headers.get("Authorization"), body))
            prop = full_proposal("patch", file_edits={"calc.py": CALC_FIX})
            return 200, {
                "model": "mock-120b",
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
                "choices": [{"message": {"content": json.dumps(prop)}}],
            }

        base_url = self._start_server(handle)
        secret = "sk-test-secret-do-not-leak-98765"
        key_file = os.path.join(self.root, "brain_key.txt")
        write(key_file, secret + "\n")

        # Write private skill into worktree-source fallback: since self.repo has profiles.core.json,
        # git worktree won't hold untracked tech/private, so simulate private skill present via tracked
        # test .gitignore check? Wait: test compile_skills directly from repo by omitting profiles in wt
        # OR simply place a git-tracked private dir? Wait: we want to prove onsite-only reaches prompt
        # when endpoint=bnl-brain. Check via Run with repo holding priv-em inside .agents/skills.
        write(os.path.join(self.repo, ".agents", "skills", "priv-em", "SKILL.md"),
              skill_md("priv-em", disclosure="onsite-only", roles="[em-sim]"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "add onsite-only skill")

        c = self.make_contract(
            role="em-sim",
            extra_skills=["priv-em"],
            harness={
                "name": "openai-compat",
                "base_url": base_url,
                "model": "mock-120b",
                "endpoint": "bnl-brain",
                "disclosure": "onsite-only",
                "api_key_file": key_file,
            },
        )
        out = Run(c, self.state).execute()
        self.assertEqual("ready-for-review", out["status"])
        self.assertEqual(150, out["tokens"])
        auth, body = seen_bodies[0]
        self.assertEqual("Bearer " + secret, auth)
        self.assertEqual({"no-cache": True}, body.get("cache"))
        user_msg = body["messages"][1]["content"]
        self.assertIn("INVARIANT_PRIV-EM", user_msg)
        self.assertIn("def add(a, b):", user_msg)

        run_dir = os.path.join(self.state, out["run"])
        harness_log = open(os.path.join(run_dir, "round-1", "harness.jsonl"), encoding="utf-8").read()
        self.assertNotIn(secret, harness_log)

    def test_refuses_path_traversal_and_scrubs_key_on_error(self):
        def handle_traversal(headers, body):
            prop = full_proposal("patch", file_edits={"../escape.py": "BAD = 1\n"})
            return 200, {
                "model": "mock",
                "choices": [{"message": {"content": json.dumps(prop)}}],
            }

        url1 = self._start_server(handle_traversal)
        rdir = os.path.join(self.root, "oa-trav")
        os.makedirs(rdir)
        out = harness_module.run(
            "openai-compat", "fix", self.repo, 1.0, 30, rdir,
            harness_cfg={"base_url": url1, "endpoint": "local"},
        )
        self.assertFalse(out["ok"])
        self.assertIn("unsafe file_edits path", out["error"])
        self.assertFalse(os.path.exists(os.path.join(self.root, "escape.py")))

        secret = "sk-leak-check-123456"

        def handle_err(headers, body):
            return 401, {"error": "invalid key " + secret}

        url2 = self._start_server(handle_err)
        key_file = os.path.join(self.root, "err_key.txt")
        write(key_file, secret + "\n")
        rdir2 = os.path.join(self.root, "oa-err")
        os.makedirs(rdir2)
        out2 = harness_module.run(
            "openai-compat", "fix", self.repo, 1.0, 30, rdir2,
            harness_cfg={"base_url": url2, "endpoint": "bnl-brain", "api_key_file": key_file},
        )
        self.assertFalse(out2["ok"])
        self.assertNotIn(secret, out2["error"])
        self.assertIn("[REDACTED]", out2["error"])


if __name__ == "__main__":
    unittest.main()
