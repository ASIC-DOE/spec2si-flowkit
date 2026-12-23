---
name: spec2si-cluster-ops
description: >
  Cluster job submission, host selection, tcsh-safe SSH transport, simulator
  selection, and tracked-job lifecycle across BNL ASIC hosts. Use before
  launching remote simulations, synthesis, P&R, DRC, LVS, or EM jobs.
metadata:
  spec2si_schema: 1
  pack: core
  roles: [analog-schematic, digital-design, analog-layout, physical-verify, pic-sim, pic-layout, sfq-design, em-sim]
  disclosure: public
  policy_rules: [iterate-at-failing-tool, provenance]
  max_tokens_frontier: 1000
  max_tokens_slm: 300
  updated: "2026-12-23"
---

# spec2si-cluster-ops

Cluster work runs against shared BNL ASIC hosts and licenses (`deployment/bnl/CLUSTER.md`). Run the **offline tier** (stdlib Python checks, milliseconds) until green before paying for a **site/cluster tier** round trip (minutes to hours).

## Transport and shell rules

- The cluster login shell on ASIC hosts is **tcsh**. Never hand-quote an inline remote command (`ssh asic6 "..."`). Write a script file and pipe it over stdin: `ssh <host> bash -s < script.sh`.
- From PowerShell, pass structured job requests via `--parameters-file` instead of inline quoted JSON.
- Do not bypass a `PreToolUse` hook denial by switching shells or wrapping commands inline.

## Host and simulator selection

- Cluster hosts differ by up to ~5x in calibrated speed. Before launching a manual heavy run, pick a host by measurement with the host picker (`jobs hosts --threads N --pick` via `deployment/bnl/jobs/workflow.py` package), not by load alone.
- Check simulator mode and license-pool usage through `simsel/choose.py` and `docs/howto/shared/choose-the-simulator.md` rather than guessing from memory.

## Tracked job workflow

- For migrated workloads, use `deployment/bnl/jobs/workflow.py` (`start`, `status`, `resume`, `collect`):
  1. Reuse a stable `--task-key` for every logical run.
  2. If a launch reply is lost or uncertain, **resume or repeat `start` with the same task key**; never clear a reservation or mint a new key to retry.
  3. **Collect before reporting pass/fail.** Process exit code 0 and valid file hashes do not establish an engineering pass; read the validated engineering verdict.
  4. In headless or one-shot sessions, wait in the foreground (`collect --wait <seconds>`, capped per call) or end by reporting each open task key and its exact `collect` command.
- Debug a failed stage by re-running **that gate in its own work directory**, never the entire pipeline.

## Compact Invariants (SLM)

- Pass offline checks before launching cluster or licensed EDA jobs.
- Always pipe cluster commands via `ssh <host> bash -s < script.sh`; never inline-quote tcsh SSH.
- For migrated flows, use `deployment/bnl/jobs/workflow.py` with a stable `--task-key`.
- Never clear a reservation or use a new key to retry an uncertain submission; resume it.
- Report pass/fail only from a completed `collect` engineering verdict, never from exit code 0 alone.
