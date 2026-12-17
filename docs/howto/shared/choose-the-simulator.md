<!--docmeta
title: How to choose the simulator
genre: guide
status: active
area: top
owner: soumyajit
updated: 2026-12-16
summary: Which simulator, and which mode of it, a bench should run on -- Spectre plain / APS / X, the ngspice fork, JoSIM, Lumerical -- decided by device coverage, then licence cost, then speed, with a recorded gate before any bench leaves its reference. Where the measured facts live (simsel/simulators.json), where a port records its choices and gates (analog/specs/simulators.json), and how a bench reads them (simsel/choose.py). Vendored from spec2si-flowkit; identical in every port.
-->

# How to choose the simulator

This page is vendored from spec2si-flowkit and is the same in every port. It is the decision; the facts it decides
on live in two tables, so that nothing here has to be rediscovered by the next session:

| What | Where | Who edits it |
|---|---|---|
| What each engine and mode passes on the command line, and what it checks out of which licence pool, measured | [`simsel/simulators.json`](../../../simsel/simulators.json) (vendored) | the flowkit, when a measurement is new |
| Which engine and mode each of THIS port's benches uses, and the gate that justified it | [`analog/specs/simulators.json`](../../../analog/specs/simulators.json), the port's own: its `reference` engine (plain Spectre in the CMOS ports and aim, JoSIM in seeqc), its benches, its gates | the port, when a bench is gated |
| What a bench actually runs with | [`simsel/choose.py`](../../../simsel/choose.py) reads both; `python3 simsel/choose.py <bench> --licences` prints it | nobody: it only reads |

## The engines on this site

| Engine | Kits | Licence | Coverage authority |
|---|---|---|---|
| Spectre 25.1: plain, APS, Spectre X | every CMOS port; spec2si-aim's electronics | the shared Cadence pools -- see the site table | the PDK |
| ngspice (the spec2si fork) | tsmc65, xt011, gf12lp, sky130 validated; tsmc28 for its non-TMI devices only | none | the fork's docs/pdk/README.md (in the ngspice repository, not this one), per device family |
| JoSIM (spec2si-seeqc's fork) | SFQ (spec2si-seeqc) | none | spec2si-seeqc's docs/josim-*.md |
| Lumerical INTERCONNECT / solvers | photonics (spec2si-aim) | ONE seat each on its own server | spec2si-aim |

## The rules, in order

1. **Devices first.** An engine whose coverage list misses any device in the deck is out, whatever it saves. The
   ngspice fork runs TSMC 28 nm's core and 1.8 V IO devices (TMI2 models) only through a refit / surrogate
   workaround, not as validated devices: for those, it is not a substitute for Spectre.
2. **Licence-free when it qualifies.** If ngspice covers every device AND the bench family has a passing gate (rule
   4), run it there: it takes nothing from the pools everyone shares.
3. **Otherwise Spectre, sized to the deck.**
   - A schematic or small deck runs **plain**: 1 token, and the reference every other mode is gated against.
   - An extracted or long transient runs **Spectre X** (`x_cx_mt4`) or **APS**. Measured on 2026-12-16 on an
     extracted CCO (spec2si-tsmc28's first gate): Spectre X took 4 min 47 s against 2 h 36 min plain, the same read to
     0.0001 %, for 12 tokens (6 from each of two pools) against 1. That is 5.5x fewer token-hours in the contended
     Multi_mode pool and 2.7x fewer counting both, but 12 at once: check both pools before launching (`--licences`).
   - Several corners: run the deciding one first (usually SS), the rest after it reads clean. Three plain jobs in
     parallel for hours are a cost to everyone sharing the pool, too.
4. **Leaving the reference takes a gate, recorded once.** Before a bench family's numbers on another engine or mode
   count, run ONE deck both ways and record it in the port's `gates`: the deck, both runs' directories, the metric,
   the tolerance (from the requirement, not from what came out) and the verdict. `choose.py` refuses a declared
   choice whose gate is missing or failed, and says "provisional" in every run log while a gate is.
5. **SFQ and photonics** have one engine each (JoSIM; Lumerical with Spectre for the electronics); rule 4 still
   applies when a second one is tried.

## Measure, don't assume

- **A token count is a measurement.** `lmstat -a` while ONE job of that mode runs alone, by feature and by pid. The
  table's `null` means nobody has done it. Spectre X is NOT a separate free pool: it holds tokens in both.
- **A speed claim names its deck.** The ratio above is one extracted deck on one host. A schematic deck gains far
  less, and the gate run is also the speed measurement.
- **An env override is an experiment.** `SIMSEL_ARGS="+aps +mt=2"` replaces the choice for that process and is
  logged as ungated. Turn the result into a gate before relying on it.

## Recording a gate

In the port's `analog/specs/simulators.json`:

```json
{
 "reference": {"engine": "spectre", "mode": "plain"},
 "benches": {
  "default": {"engine": "spectre", "mode": "plain"},
  "<script>.<analysis>[.<variant>]": {"engine": "spectre", "mode": "x_cx_mt4", "gate": "<gate id>"}
 },
 "gates": [{"id": "<gate id>", "date": "YYYY-MM-DD", "bench": "...", "deck": "...",
            "a": {"engine": "spectre", "mode": "plain", "run": "<dir>"},
            "b": {"engine": "spectre", "mode": "x_cx_mt4", "run": "<dir>"},
            "metric": "...", "tolerance": "...", "result": "...", "verdict": "pass | provisional | fail"}]
}
```

A bench passes its name to the runner (in the CMOS ports, `libgen.simulate(..., bench=...)`), so naming a bench
is what lets one gate cover every later run of it.
