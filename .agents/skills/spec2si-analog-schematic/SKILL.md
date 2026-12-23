---
name: spec2si-analog-schematic
description: >
  Headless analog and mixed-signal schematic design, spec-as-contract checks,
  corner centering, and honest testbench practices across spec2si CMOS ports.
  Use when designing, sizing, optimizing, or reviewing analog/AMS circuits.
metadata:
  spec2si_schema: 1
  pack: cmos-analog
  roles: [analog-schematic]
  disclosure: public
  policy_rules: [bench-honest, worst-corner-centering, evaluated-set, spec-as-contract, negative-control]
  max_tokens_frontier: 950
  max_tokens_slm: 280
  updated: "2026-12-23"
---

# spec2si-analog-schematic

Analog circuit design in `spec2si` separates **topology exploration** (interactive chat) from **bounded sizing/verification campaigns** (optimizer + corner sweeps + hard spec gates).

## Spec as contract and evaluated set

- The machine-readable spec file is the contract (`policy/flow_policy.core.json` rules `spec-as-contract` and `evaluated-set`). Re-negotiate bounds only inside the versioned spec file with the measured justification recorded.
- Every evaluation reports what it actually scored: `evaluated`, `not_evaluated`, `unclaimed`, `dropped`, and the spec-name fingerprint. A missing metric scores as a violation; deleting a spec item must surface in `dropped`, never silently raise pass rate.

## Honest testbenches

- Model the real on-chip environment (`bench-honest`): realistic source impedance where the in-system driver is high-Z, realistic loads/caps, and full loop tests (e.g., CMFB phase margin, not only amplifier open-loop metrics). Ideal voltage sources hide kickback and coupling offsets.
- Always report residuals at the chosen design point and the **worst corner**, not just nominal numbers; a loop that stopped is indistinguishable from a loop that converged without residuals.
- Failed simulator convergence is a non-passing result, never a valid objective value or benign outlier.

## Sizing and promotion

- Center against worst corners with the optimizer in the loop (`worst-corner-centering`), keeping topology and bounds frozen during a numeric search campaign.
- Check simulator/engine selection and license cost before running large sweeps (`simsel/choose.py`, `docs/howto/shared/choose-the-simulator.md`).
- After any topology change, re-verify bench assumptions, loop stability, and extraction/post-layout specs; schematic closure never substitutes for post-PEX closure.

## Compact Invariants (SLM)

- Treat the spec JSON as the contract; report evaluated, missing, and dropped spec items.
- Model realistic source impedance, loads, and dedicated loop-stability benches (e.g. CMFB).
- Optimize against worst corners, never nominal alone; report residuals at the chosen point.
- Treat non-convergence or missing metrics as hard failures, never usable objective values.
- Keep topology fixed during numeric optimization; re-validate after any topology change.
