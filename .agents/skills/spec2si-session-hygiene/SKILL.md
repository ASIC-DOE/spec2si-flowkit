---
name: spec2si-session-hygiene
description: >
  Session startup verification, restore-point skepticism, provenance stamping,
  runlog accounting, and clean handoff discipline across spec2si repos. Use at
  session start, before citing prior numbers, and before ending a session.
metadata:
  spec2si_schema: 1
  pack: core
  roles: [supervisor]
  disclosure: public
  policy_rules: [provenance, runlog, model-is-a-variable, negative-control]
  max_tokens_frontier: 900
  max_tokens_slm: 260
  updated: "2026-12-23"
---

# spec2si-session-hygiene

Every session runs inside a repository where transcripts expire and handoff documents age quickly (`docs/howto/shared/run-an-agent-session.md`).

## Starting a session

1. Start the agent session **inside the target repository root** so transcripts, hooks, and `browse/runlog.py` attribute work to the right repo.
2. Treat any `RESUME.md` or handoff document as genre `log`: a **disposable snapshot, allowed to be stale**. Re-run live checks (`git status`, branch, HEAD, target gates) before citing any claim or number from it.
3. Verify which skill bundle and role were compiled (check the `skill_bundle_sha256` stamped by `skills/compile.py` or the `SessionStart` briefing).

## Recording provenance and outcomes

- Every report records what produced it: process variant, deck/model hashes, tool versions, host, timestamp, and **agent identity** (`model`, `session`, `harness`, `role`, `skill_bundle_sha256`).
- Treat `browse/runlog.py` terminal causes as **declared** from the closed enumeration, never inferred from heuristics; leave unreviewed attempts explicitly `unclassified`.
- Never claim a gate works until you have observed it fail under a negative control (`policy/flow_policy.core.json` rule `negative-control`).

## Ending a session

- Do not end with uncollected background jobs that this session started; either collect them or hand off their exact task keys and `collect` commands.
- Check `git diff --staged` before committing; commit measured results (not only changed filenames) and update the compact restore log with the exact next action and expected commit.
- Route recurring lessons to the strictest layer: deterministic check/hook first, then scoped `SKILL.md`, then `docs/` study/finding linked from references.

## Compact Invariants (SLM)

- Start sessions in the target repo root; verify branch, HEAD, and dirty state live.
- Treat `RESUME.md` as a disposable snapshot; re-run gates before citing prior numbers.
- Stamp provenance (deck hashes, tool versions, model, harness, role, bundle SHA-256).
- Leave unreviewed runlog causes as `unclassified`; never invent labels.
- Inspect staged diffs before committing; never discard another session's work.
