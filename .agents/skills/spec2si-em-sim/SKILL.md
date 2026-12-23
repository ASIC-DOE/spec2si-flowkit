---
name: spec2si-em-sim
description: >
  Electromagnetic solver workflows (FDTD, FDE, Momentum, FEM, RFPro): mesh
  convergence ladders, port reference planes, GPU/CPU limitations, temperature
  and substrate settings, and de-embedding verification. Use for any EM run.
metadata:
  spec2si_schema: 1
  pack: em
  roles: [em-sim]
  disclosure: public
  policy_rules: [provenance, negative-control, bench-honest, baseline-delta]
  max_tokens_frontier: 1000
  max_tokens_slm: 300
  updated: "2026-12-23"
---

# spec2si-em-sim

Electromagnetic solvers silently deliver physically wrong S-parameters, inductances, or losses when mesh settings, port frames, temperatures, or windowing options are assumed rather than verified.

## Solver setup and verification checklist

- **Mesh convergence ladder:** never trust a single mesh resolution for excess loss, inductance, Q, or coupling. For structures compared against straight references, run a mesh ladder to separate physical excess from grid-anisotropy error.
- **Explicit analysis settings:** substrate or project names do **not** guarantee physical parameters (e.g., cryogenic temperature, conductivity, kinetic inductance, dielectric loss). Set and read back temperature, frequency sweep, and solver mode on **every** individual analysis before solving.
- **Close GUI/cached workspaces before file edits:** many EM suites cache substrates and setups in memory; editing project/substrate files on disk while the tool is open silently solves stale parameters.
- **Verify engine execution and license limits:** require an explicit completion sentinel in the solver log (not merely exit code 0 or API `run()` return) and match thread counts to licensed core entitlements.

## Ports, frames, and spectral monitors

- **Port reference planes and orientation:** check port return paths, de-embedding distance, and modal field orientation after rotations (a 90-degree turn can flip mode phase by pi; project modes onto the local waveguide/line frame).
- **Frequency-monitor windowing (especially GPU):** verify whether time-domain apodization actually executes on the chosen backend (GPU engines often force unwindowed DFTs while still reading back the requested setting). Fit the applied window on a point time monitor or synthesize the window offline.
- **Override flags on sources:** verify actual source pulse/bandwidth settings after toggling per-source override flags.
- **Verify phase sign and passivity:** check S-parameter reciprocity/passivity and positive passive group delay before feeding EM exports into circuit simulators.

## Compact Invariants (SLM)

- Always run a mesh convergence ladder before trusting excess loss, Q, or coupling numbers.
- Set and read back temperature, frequencies, and solver flags on every analysis explicitly.
- Close cached EM workspaces before editing substrate or setup files on disk.
- Require solver-log completion sentinels; never trust silent API `run()` or exit code 0.
- Check port return paths, de-embedding, rotated mode frames, and passive S-parameter sign.
- On GPU FDTD, confirm monitor apodization actually applied or window offline.
