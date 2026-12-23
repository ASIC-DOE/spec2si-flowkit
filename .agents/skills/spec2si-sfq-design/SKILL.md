---
name: spec2si-sfq-design
description: >
  Superconducting SFQ circuit design, timing-budget-first methodology,
  transient margin simulation, cell-database provenance, and equivalence
  checking. Use when designing, timing, simulating, or verifying SFQ circuits.
metadata:
  spec2si_schema: 1
  pack: sfq
  roles: [sfq-design]
  disclosure: public
  policy_rules: [spec-as-contract, bench-honest, worst-corner-centering, provenance, negative-control]
  max_tokens_frontier: 950
  max_tokens_slm: 280
  updated: "2026-12-23"
---

# spec2si-sfq-design

Superconducting SFQ circuits (RSFQ/ERSFQ/xSFQ) are designed from **explicit timing budgets and predictions first**; transient simulation confirms a prediction rather than blindly searching.

## Budget-and-prediction-first loop

1. **Write the timing budget before editing:** allocate allowed timing residual per stage (logic arcs, PTL hops, bias variation) across **all** required corners, including combined worst cases.
2. **Record the hypothesis before every simulation:** state the predicted margin/failure before running JoSIM (or equivalent transient engine) and compare result against prediction afterward. A run with no prediction is a diagnosis; feed its lesson back into the timing model or rule set.
3. **Three-round stop rule:** if three consecutive re-spins, re-routes, or tunings fail to widen the window at the target corners, stop and return to architecture and budget reallocation—do not apply a fourth ad-hoc tweak.
4. **Promote findings in the same change:** capture newly discovered hazards (e.g. floating shunts, sneak bias paths) as an automated audit or model term so later blocks cannot rediscover them.

## Provenance, equivalence, and scratch hygiene

- **Drawn cells only for chip decks:** bind every chip/macro deck strictly to captured cells in the design database with stamped cell manifests; refuse research/unlaid-out cell fallbacks or stale rebinds toward any criterion.
- **Equivalence and continuity:** prove routed-vs-placed netlist continuity deterministically and verify lowered logic/stream fabrics against RTL with formal proof engines; record explicit bypass reasons when a scarce-seat checker is unavailable (`require` mode for signoff).
- **Treat raw waveforms as regenerable cache:** preserve netlists, provenance, and reduced metrics; retain raw transient dumps only for failed/incomplete runs or explicit debugging.

## Compact Invariants (SLM)

- Write stage timing budgets and predict corner margins before running transient simulation.
- Record a testable hypothesis before each simulation; compare measured vs predicted afterward.
- Stop after 3 rounds without corner-margin gain and reopen architecture/budget.
- Never pull unlaid-out research cells into chip decks; require design-db provenance manifests.
- Run continuity/equivalence checks before signoff; treat raw waveforms as regenerable cache.
