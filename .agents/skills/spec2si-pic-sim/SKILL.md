---
name: spec2si-pic-sim
description: >
  Silicon photonics circuit simulation, compact-model sanity checks, phase-sign
  verification, frequency-grid hygiene, and surrogate bounds checking. Use when
  running photonic circuit sims, time-domain dynamics, or surrogate fitting.
metadata:
  spec2si_schema: 1
  pack: photonics
  roles: [pic-sim]
  disclosure: public
  policy_rules: [bench-honest, negative-control, provenance, evaluated-set]
  max_tokens_frontier: 950
  max_tokens_slm: 280
  updated: "2026-12-23"
---

# spec2si-pic-sim

Photonic circuit simulators frequently return plausible waveforms under misconfigured signal modes, aliased grids, or inverted phase conventions.

## Verification before reading numbers

- **Phase-sign convention:** measure the simulator's phase-sign convention against a simple passive waveguide before interpreting group delay or dispersion; a passive waveguide's group delay must come out positive.
- **Uniform frequency grids:** verify start/stop/point-count semantics (stop-included vs stop-excluded) and rebuild declared grids explicitly instead of silently resampling jittered wavelength dumps.
- **Time-domain mode and rate convergence:** confirm the required output signal mode (e.g. sample vs block) for every active/passive compact model, set the time window **before** sample rate so step size is preserved, and demonstrate convergence at **2x the sample rate** before trusting resonator or modulator dynamics.
- **Static cross-check:** verify low-frequency and record-length outputs against a static reference before blaming a model for unexpected behavior.

## Surrogates and interchange contracts

- Check every surrogate's out-of-range (`oor`) flag on every consumer run; out-of-range evaluations are non-passing results.
- Inspect piecewise-interpolated model drives for table knots when held-out errors alternate in sign; place surrogate nodes on the knots rather than adding high-degree polynomials.
- Keep interchange schemas PDK-agnostic; score candidate optimizations against the reference mirror and pinned contract, not only the accelerated search model.

## Compact Invariants (SLM)

- Verify phase-sign convention on a passive waveguide (group delay must be positive).
- Verify stop-included vs stop-excluded sweep grids; never silently resample.
- Check model signal mode, set time window before sample rate, and prove 2x-rate convergence.
- Assert surrogate out-of-range flags are zero on every consumer run.
- Always report final scores from the reference model, not only the fast optimizer mirror.
