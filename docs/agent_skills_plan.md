<!--docmeta
title: Agent skills — role-scoped, cross-platform skill architecture
genre: plan
status: active
area: top
owner: soumyajit
updated: 2026-12-23
summary: Architecture and phased rollout plan (Phases 0-3) for role-scoped, cross-platform Agent Skills across the spec2si repositories, covering a 3-tier disclosure contract, 9 role profiles (including sfq-design and em-sim), frontier and on-prem/local model compilation, SHA-256 vendoring, and executable staleness gates.
-->

# Agent skills — role-scoped, cross-platform skill architecture

> **Status (2026-12-23):** Phases 0, 1, 2, and 3 implemented across `spec2si-flowkit`, all 7 registered process ports (`tsmc65`, `aim`, `sky130`, `gf12lp`, `seeqc`, `xt011`, `tsmc28`), and the 3 standalone repos (`open`, `rhbd`, `slm`), plus matched-budget A/B ablation harness `worker/ablate_skills.py`. (`tsmc28` and `xt011` remain uncommitted on active feature branches; Phase 3 commits stay local pending review.)

## 1. Current status survey (baseline, 2026-12-23)

Across the `spec2si-*` repositories (7 registered process-port consumers in `consumers.json`, `spec2si-flowkit`, standalone R&D repos `spec2si-open`, `spec2si-rhbd`, `spec2si-slm`, plus `spec2si-tsmc22` and `spec2si-xt011-scn`) and user-level agent directories (`~/.claude`, `~/.codex`, `~/.agents`, `~/.gemini`), **zero `spec2si` `SKILL.md` files existed** prior to Phase 0.

### Existing foundations to build on

- **Vendored, SHA-256 hash-gated shared core** (`sync.py`): over 100 stdlib-only files (policy core, docs engine + runnable-claim gate `docs/test_claims.py`, `browse/`, `jobs/`, `integrations/cluster_jobs/`, `routekit/`, `drcloop/`, `irdrop/`, `housekeeping/`, `docs/howto/shared/`) distributed across 7 ports with explicit `skip` declarations for decided gaps.
- **Machine-read policy + conformance** (`policy/flow_policy.core.json`): 22 node-agnostic principles (`v1.3.0`), mapped per port in `analog/specs/flow_policy.json` to `enforced`, `partial`, `not-implemented`, or `waived`.
- **Cross-harness lifecycle hooks** (`integrations/cluster_jobs/hook.py`): common stdin/stdout JSON hook protocol (`SessionStart`, `PreToolUse`, `PostToolUse`, `Stop`) already wired into Claude Code and Codex in `tsmc65`, `tsmc28`, `xt011`, and `sky130`.
- **Bounded headless worker** (`worker/README.md`, `worker/harness.py`): contract-driven `claude -p --json-schema` and `codex exec --output-schema` execution in isolated worktrees with protected oracles and tracked cluster gates.
- **On-premise and local model stack**: BNL BRAIN open-weight endpoint (`gpt-oss-120b`, `nemotron-3-super-120b`, `gemma-4-26b`) with strict schema filtering for NDA/Distribution F text, laptop AMD XDNA2 NPU (`flm serve qwen3:8b`), and `spec2si-slm` 4B-9B RLVR/RFT specialist models.
- **Memory plan foundation** (`docs/agent_memory_plan.md`): established the rule that durable memory is structured lessons plus executable gates plus a bounded generated briefing (1,500-3,000 tokens), not monolithic narrative prose.

### Structural gaps addressed by this plan

1. **No task/role scoping:** monolithic standing instruction files (e.g. `spec2si-xt011/CLAUDE.md` at ~311 KB, `spec2si-tsmc65/analog/CLAUDE.md` at 674 lines, `spec2si-aim/CLAUDE.md` at 194 dense lines) load every rule into every session regardless of task.
2. **Platform fragmentation:** `CLAUDE.md` vs `AGENTS.md` vs missing `GEMINI.md` and `.agents/skills/` causes different models to receive different rules in the same repo.
3. **Heterogeneous model mismatch:** local 4B-9B models and on-site 26B-120B models have no native skill loader and cannot tolerate large standing prompts.
4. **Unstarted memory loop:** lessons accumulate in prose instead of being promoted to scoped skills or executable gates.
5. **All-or-nothing vendoring friction:** `sync.py --to` overwrites drifted files unconditionally, making selective group updates (such as `skills` or `docs`) necessary.

## 2. Design principles

1. **One canonical skill source per tier**, compatible with the open Agent Skills directory standard (`.agents/skills/<name>/SKILL.md` with YAML frontmatter `name`, `description`, and `metadata`).
2. **Progressive disclosure is not enough for safety-critical steps:** deterministic invariants (untracked cluster launches, inline-quoted tcsh SSH, disclosure leaks, uncollected jobs) stay in hooks and CI gates; skills carry workflows, domain checklists, and compact SLM invariants.
3. **Stdlib-only, Python 3.6.8+ floor, ASCII-only console output:** matching the rest of `spec2si-flowkit` so tooling runs offline on Windows, WSL, and cluster hosts with zero package installs.
4. **No third-party skill managers or committed symlinks:** distribution uses `sync.py` with SHA-256 drift gating and pack filtering. On Windows, optional `.claude/skills` adapters use gitignored local NTFS junctions (POSIX: relative symlinks) created by `skills/link_adapters.py`.
5. **Fail-closed NDA / Distribution F disclosure enforcement:** the compiler hard-refuses (`exit 2`) any `onsite-only` skill targeting a `cloud` endpoint.

## 3. Three-tier skill and disclosure model

Every skill declares `metadata.disclosure` in its YAML frontmatter:

| Tier | Home | Disclosure value | Eligible endpoints | Notes |
|---|---|---|---|---|
| **Layer A: Shared method** | `spec2si-flowkit` (`.agents/skills/spec2si-*/`) | `public` | `cloud`, `bnl-brain`, `local` | Node-agnostic workflows, vendored via `sync.py` in selectable packs. May cite only paths present in every receiving repo. |
| **Layer B: Port-local overlay** | Process port (`.agents/skills/port-*/`) | `port-internal` | `cloud`, `bnl-brain`, `local` | Tool bindings, measured traps, and repo conventions. Never vendored or overwritten by `sync.py`. |
| **Layer C: On-site private** | Process port (`tech/private/skills/`, gitignored) | `onsite-only` | `bnl-brain`, `local` | NDA rule tables, deck internals, kit cell catalogs. Compiler fails closed for `cloud`. |

### Skill packs

| Pack | Shared skills | Target repos |
|---|---|---|
| `core` | `spec2si-supervisor`, `spec2si-cluster-ops`, `spec2si-session-hygiene` | All ports and standalone repos |
| `cmos-analog` | `spec2si-analog-schematic`, `spec2si-analog-layout`, `spec2si-physical-verify` | CMOS ASIC ports (`tsmc65`, `tsmc28`, `xt011`, `sky130`, `gf12lp`) |
| `cmos-digital` | `spec2si-digital-design` | CMOS ASIC ports with RTL/PnR flows |
| `photonics` | `spec2si-pic-sim`, `spec2si-pic-layout` | Silicon photonics ports (`aim`) |
| `sfq` | `spec2si-sfq-design` | Superconducting SFQ ports (`seeqc`) |
| `em` | `spec2si-em-sim` | Ports running EM solvers (`tsmc65`, `tsmc28`, `aim`, `seeqc`) |

### Standard `SKILL.md` frontmatter schema

```yaml
---
name: spec2si-analog-layout
description: >
  Headless analog layout generation, diffusion sharing, routing, and pre-signoff
  audits across spec2si CMOS ports. Use when writing or debugging PCell placement,
  routing, abstracts, or layout geometry.
metadata:
  spec2si_schema: 1
  pack: cmos-analog
  roles: [analog-layout, physical-verify]
  disclosure: public
  policy_rules: [sd-sharing, real-slabs, derived-interface, audit-enclosure, render-before-acting]
  max_tokens_frontier: 1200
  max_tokens_slm: 350
  updated: "2026-12-23"
---
```

Every skill carries a `## Compact Invariants (SLM)` section (at most 450 estimated tokens) so `skills/compile.py` can emit dense micro-prompts for 4B-120B models without maintaining duplicate files.

## 4. Role profiles (9 roles)

Defined in `skills/profiles.json` (vendored to consumers as `skills/profiles.core.json`) and extended per port via optional `skills/profiles.local.json`:

| Role | Mandatory shared skills | Discoverable shared skills | Frontier | On-prem 120B | Local SLM | Default path hints |
|---|---|---|---|---|---|---|
| `supervisor` | `spec2si-supervisor`, `spec2si-session-hygiene` | all | 3,000 tok | 2,000 tok | N/A | `docs/`, `policy/`, `README.md` |
| `analog-schematic` | `spec2si-analog-schematic`, `spec2si-cluster-ops` | `spec2si-em-sim`, `spec2si-physical-verify` | 3,000 tok | 1,800 tok | 500 tok | `analog/lib/`, `analog/char/`, `analog/bench/`, `circuit_env/` |
| `digital-design` | `spec2si-digital-design`, `spec2si-cluster-ops` | `spec2si-physical-verify` | 3,000 tok | 1,800 tok | 600 tok | `dig_flows/`, `rtl/`, `digital/`, `sim/` |
| `analog-layout` | `spec2si-analog-layout`, `spec2si-cluster-ops` | `spec2si-physical-verify`, `spec2si-em-sim` | 3,000 tok | 1,800 tok | 500 tok | `analog/layout/`, `analog/engine/layout/`, `chip/floorplan/`, `routekit/` |
| `physical-verify` | `spec2si-physical-verify`, `spec2si-cluster-ops` | `spec2si-analog-layout`, `spec2si-digital-design` | 3,000 tok | 1,800 tok | 500 tok | `drcloop/`, `tech/signoff/`, `tech/wp1/` |
| `pic-sim` | `spec2si-pic-sim`, `spec2si-em-sim`, `spec2si-cluster-ops` | `spec2si-pic-layout` | 3,000 tok | 2,000 tok | 500 tok | `tech/wp3/`, `tech/wp5/`, `tech/wp7/` |
| `pic-layout` | `spec2si-pic-layout`, `spec2si-cluster-ops` | `spec2si-pic-sim`, `spec2si-physical-verify` | 3,000 tok | 1,800 tok | 500 tok | `tech/wp2/`, `tech/render/` |
| `sfq-design` | `spec2si-sfq-design`, `spec2si-cluster-ops` | `spec2si-em-sim`, `spec2si-physical-verify`, `spec2si-digital-design` | 3,000 tok | 2,000 tok | 500 tok | `sfqtime/`, `cells/`, `flows/`, `testbenches/sfq` |
| `em-sim` | `spec2si-em-sim`, `spec2si-cluster-ops` | `spec2si-pic-sim`, `spec2si-sfq-design`, `spec2si-analog-layout` | 3,000 tok | 2,000 tok | 500 tok | `em/`, `tech/wp4/`, `rfpro`, `fdtd`, `momentum` |

Any port-local overlay matching `.agents/skills/port-*/SKILL.md` (and `tech/private/skills/*/SKILL.md` when authorized) whose `metadata.roles` contains the resolved role is automatically promoted into the mandatory set.

## 5. Four-layer automatic acquisition

1. **Interactive CLI `SessionStart` hook (`skills/session_hook.py`):** resolves role from `SPEC2SI_ROLE`, then deterministic path hints against `cwd`, runs `skills/compile.py`, and injects the compiled pack, live git HEAD/dirty count, and `skill_bundle_sha256` via `hookSpecificOutput.additionalContext`.
2. **Headless worker and subagents (Phase 2):** worker contracts carry `role` and optional `extra_skills`; `worker/controller.py` injects the compiled bundle and stamps `skill_bundle_sha256` in `ledger.jsonl` and `review.json`.
3. **On-prem and local open-weight models:** `skills/compile.py --format system-prompt --tier onsite-120b|local-slm --endpoint bnl-brain|local --disclosure onsite-only` emits terse system prompts containing compact invariants and permitted private overlays.
4. **Native progressive disclosure fallback:** standard `.agents/skills/<name>/SKILL.md` discovery works across Claude Code, Codex, Gemini CLI, and Antigravity even without hooks.

## 6. Cross-platform adapter matrix

| Platform | Root instruction shim (<=80 lines) | Skill discovery | Hook config | Adapter strategy |
|---|---|---|---|---|
| **Claude Code** | `CLAUDE.md` | `.claude/skills/` | `.claude/settings.json` | Thin shim + `SessionStart` hook + gitignored local junction/symlink via `skills/link_adapters.py` |
| **OpenAI Codex** | `AGENTS.md` | `.agents/skills/` (native) | `.codex/hooks.json` | Thin shim + same `skills/session_hook.py` |
| **Gemini CLI / Antigravity** | `GEMINI.md` | `.agents/skills/` (native) | `.gemini/settings.json` | Thin shim + same `skills/session_hook.py` |
| **BNL BRAIN (26B-120B)** | None | None | Controller-side | `skills/compile.py --tier onsite-120b --endpoint bnl-brain` |
| **Local NPU / SLM (4B-9B)** | None | None | Controller-side | `skills/compile.py --tier local-slm --endpoint local` |

## 7. Staleness gates and promotion loop

- **Schema and budget gate (`skills/test_skills.py`):** checks frontmatter schema, `name == dir`, disclosure enum, valid role names, `<= 250` lines per `SKILL.md`, `<= 450` estimated tokens per `## Compact Invariants (SLM)` section, valid `policy_rules` IDs, `<= 80` lines per root shim, and clean compilation of all 9 profiles across frontier and SLM tiers. Includes `--self-test` negative controls.
- **Doc model exclusion (`docs/docmodel.py`):** excludes `.agents/` so `docs/gen.py` never flags skill files as untagged `docmeta` documentation.
- **Runnable-claim gate (`docs/test_claims.py`):** treats `.agents/skills/*/SKILL.md` as gating genre `skill`, catching dead paths, deleted scripts, and renamed CLI flags.
- **Disclosure gate (port-side):** `check_disclosure.py` in `spec2si-aim` gates all tracked skills against private Distribution F name tables.
- **Promotion rule:** mechanically preventable failures move to hooks or script refusals; recurring workflow/judgment rules move to scoped skills; one-off investigations stay in `docs/` studies; transient state stays in compact restore logs.

## 8. Phased rollout

| Phase | Scope and deliverables | Exit gate |
|---|---|---|
| **Phase 0: Core tooling** | `skills/` package (`__init__.py`, `frontmatter.py`, `profiles.json`, `compile.py`, `session_hook.py`, `link_adapters.py`, `test_skills.py`), 11 shared method skills across 6 packs, root shims, `docs/docmodel.py` + `docs/test_claims.py` updates, CI wiring, `sync.py --update <group>`. | `test_skills.py --self-test`, `test_skills.py .`, `test_claims.py --self-test`, `test_claims.py .`, `test_mdrender.py`, and `test_texrender.py` all pass. |
| **Phase 1: Two-port pilot** | Vendor `skills` and `docs` groups selectively into `spec2si-tsmc65` (CMOS reference) and `spec2si-aim` (PIC + Distribution F). Decompose `analog/CLAUDE.md` and `spec2si-aim/CLAUDE.md` into `port-*` overlay skills, add `profiles.local.json`, trim root shims to <=80 lines, wire `SessionStart` hooks across Claude/Codex/Gemini, link `.claude/skills`. | `sync.py --check`, `test_skills.py`, `test_claims.py`, `test_policy_conformance.py`, `docs/gen.py check`, and `spec2si-aim` `check_disclosure.py` pass; zero unexpected `MISSING` on non-pilot ports. |
| **Phase 2: Multi-harness & local/on-prem** | Wire `role` and `compile.py` into `worker/controller.py`; add Gemini and OpenAI-compatible (BNL BRAIN + local `flm`) adapters to `worker/harness.py`; version machine-wide shell-safety hooks under `site/hooks/`. | Headless worker passes frozen smoke contracts across Claude, Codex, Gemini, and BNL BRAIN with `skill_bundle_sha256` recorded. |
| **Phase 3: Fleet rollout & benchmark** | Decompose `spec2si-xt011/CLAUDE.md` (~311 KB) and enable packs for `tsmc28`, `xt011`, `sky130`, `seeqc`, `gf12lp`, and standalone repos (`spec2si-open`, `spec2si-rhbd`, `spec2si-slm`). Run matched-budget A/B ablations on frozen contracts and `spec2si-slm` evals; start weekly `knowledge/themes.py` triage. | All repos have root shims <=80 lines; measured reduction in prompt tokens and repeat errors on benchmark tasks. |
