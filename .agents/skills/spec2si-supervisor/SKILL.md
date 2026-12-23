---
name: spec2si-supervisor
description: >
  System architecture, explore-to-implement task contracts, multi-repo
  coordination, and review discipline for supervisory spec2si sessions.
  Use when planning work, delegating tasks, or reviewing changes across ports.
metadata:
  spec2si_schema: 1
  pack: core
  roles: [supervisor]
  disclosure: public
  policy_rules: [spec-as-contract, evaluated-set, negative-control, model-is-a-variable, provenance]
  max_tokens_frontier: 1100
  max_tokens_slm: 300
  updated: "2026-12-23"
---

# spec2si-supervisor

Supervisory sessions own **intent, architecture, tradeoffs, and task contracts**; implementation sessions execute decided contracts and return verified artifacts or structured failure reports (`docs/howto/shared/the-method.md`, `docs/howto/shared/run-an-agent-session.md`).

## Exploration vs. implementation

- **Explore (interactive supervisor):** topology choice, spec ambiguity, partition tradeoffs, first-time PDK interpretation, root-cause diagnosis after a failed implementation round.
- **Implement (bounded worker or specialist subagent):** write a narrow task contract first (goal, editable paths, protected oracles, acceptance gates, resource/run budget, escalation condition). Never silently reopen an upstream decision inside an implementation run.
- **Failure report is a first-class handoff:** when implementation cannot meet its contract, stop and report failed checks, evidence paths, budget spent, terminal cause class, and the concrete decision question. Never loosen a gate or edit the oracle to pass.

## Multi-repo and vendoring discipline

- Core node-agnostic code, policies, docs backends, browser, cluster transport, and `spec2si-*` shared skills live in `spec2si-flowkit` and are vendored with SHA-256 drift gating (`docs/howto/shared/vendoring.md`).
- **Never hand-edit a vendored file inside a process port.** Fix it upstream and re-vendor only the changed group or files.
- Before committing in a shared tree, inspect `git status` and the staged diff so another session's work is never discarded or bundled unintentionally.
- Keep root instruction shims (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) at or below 80 lines; promote recurring lessons to hooks/gates first, then scoped skills, never to monolithic prose.

## Delegation and review

- When delegating to a subagent or bounded worker, assign an explicit role (`analog-schematic`, `digital-design`, `analog-layout`, `physical-verify`, `pic-sim`, `pic-layout`, `sfq-design`, `em-sim`) and pass only the compiled briefing from `skills/compile.py`, not the full supervisor transcript.
- Check disclosure tier before routing work to any cloud endpoint: `onsite-only` skills and private PDK payloads stay exclusively on approved local or on-premises endpoints.
- Decisions that remain human-owned: widening task scope, accepting a waiver against a core policy rule, discarding another session's work, and renaming interfaces cited across repositories.

## Compact Invariants (SLM)

- Separate exploration (decisions, tradeoffs) from implementation (fixed contract + protected oracle).
- Never modify tests, specs, decks, or waivers to turn a failing check green.
- Never hand-edit vendored core files inside a consumer repo.
- Escalate blockers with failed checks, evidence paths, and one concrete decision question.
- Never route `onsite-only` skills or proprietary PDK payloads to cloud endpoints.
