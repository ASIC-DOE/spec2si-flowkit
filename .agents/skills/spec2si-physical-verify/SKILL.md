---
name: spec2si-physical-verify
description: >
  Physical verification (DRC, LVS, PEX), deck-marker-driven repair loops,
  baseline-delta scoring, and extraction integrity across spec2si ports.
  Use when running, parsing, triaging, or repairing DRC/LVS/PEX failures.
metadata:
  spec2si_schema: 1
  pack: cmos-analog
  roles: [physical-verify]
  disclosure: public
  policy_rules: [lvs-hierarchical, iterate-at-failing-tool, verify-log, negative-control, marker-is-the-position, baseline-delta, render-before-acting]
  max_tokens_frontier: 1000
  max_tokens_slm: 310
  updated: "2026-12-23"
---

# spec2si-physical-verify

Physical verification catches silent failures where tools exit 0 or report zero errors over the wrong shapes, wrong stack, or wrong comparison (`policy/flow_policy.core.json`).

## Core verification rules

- **Hierarchical LVS (`lvs-hierarchical`):** preserve every block (including imported standard cells) as an hcell with a balanced source subcircuit. Never flatten to hide bookkeeping errors.
- **Marker is the position (`marker-is-the-position`):** repairs answer the signoff deck's own markers measured against the exact stream the deck read. The plan may attribute ownership (which net), never locate a violation. Refuse unrepairable markers by name with the blocking clearance.
- **Baseline delta (`baseline-delta`):** a total violation count is not a verdict. Judge every change by what it **added** relative to the exact same cell before the change. When a full run is unreadable, shrink the cell while preserving coordinates—never shrink the check.
- **Positive and negative controls (`negative-control`):** a "clean" deck is credible only if a known violation fires in the same rule family, and input-bound expectations are pinned by hash.
- **Iterate at the failing tool (`iterate-at-failing-tool`):** re-run the single failed DRC/LVS/PEX step in its work directory, not the full place-and-route pipeline.
- **Verify-log bookkeeping (`verify-log`):** record every verdict partitioned by rule-deck hash so PDK bumps never pollute historical rankings.

## Freshness and invalidation

- Any geometry change invalidates downstream extraction (PEX), timing, and post-layout simulation artifacts. Bind every repair patch to the digest of the stream it answered.
- Check stack/process switches and input geometry counts on every deck run; zero original geometry or truncated metal mapping is a hard failure regardless of exit status.
- Re-running a parser or scorer on an old report is **not** verification of a modified layout.

## Compact Invariants (SLM)

- Keep LVS hierarchical; never flatten to bypass bookkeeping errors.
- Locate repairs strictly from the signoff deck's own markers, never re-derived plan math.
- Judge changes by baseline delta (what was added on the same cell), not raw totals.
- Require positive/negative controls and verify non-zero original geometry and deck switches.
- Geometry edits invalidate prior PEX and post-layout results; always bind digests.
- Re-run only the failing verification stage when debugging.
