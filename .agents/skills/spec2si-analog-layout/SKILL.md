---
name: spec2si-analog-layout
description: >
  Headless analog layout generation, diffusion sharing, derived interfaces,
  routing audits, and geometry-first inspection across spec2si CMOS ports.
  Use when editing PCell placement, routing, pin slabs, or abstract generation.
metadata:
  spec2si_schema: 1
  pack: cmos-analog
  roles: [analog-layout, physical-verify]
  disclosure: public
  policy_rules: [sd-sharing, import-qualified-view, real-slabs, derived-interface, audit-enclosure, derive-from-geometry, supply-drop-is-computed, render-before-acting]
  max_tokens_frontier: 1050
  max_tokens_slm: 320
  updated: "2026-12-23"
---

# spec2si-analog-layout

Headless analog layout generators rely on **mechanical defaults derived from geometry and topology**, verified offline before running licensed signoff (`policy/flow_policy.core.json`).

## Placement and device-sharing defaults

- **Diffusion sharing is the default (`sd-sharing`):** matched pairs with a shared S/D terminal use cross-device brackets; matched pairs without a shared terminal stay unmerged; single-instance finger rows merge; ratio-critical mirror banks stay unmerged. Any opt-out requires a cited measurement.
- **Import foundry cells from qualified base libraries (`import-qualified-view`)**, never stream-file-first, because stream paths can silently swap variants.
- **Space blocks by measured bounding boxes and widest marker extents**, never by placement origins or bare diffusion width; guard rings, wells, and thick-oxide markers often extend past drawn shapes.

## Geometry, pins, and routing

- **Real slabs, never polygon bounding boxes (`real-slabs`):** record pins and rails as true metal rectangles; never draw metal over an imported cell's interior.
- **Derived interfaces (`derived-interface`):** compute exported rail/pin manifests from the layout plan inside the generator; never hand-edit or stage them beside it.
- **Derive routing constants from the geometry (`derive-from-geometry`):** compute offsets, landing windows, and via ladders from actual widths and tiers rather than frozen numbers.
- **Offline enclosure + spacing checks (`audit-enclosure`):** net-blind spacing checks miss missing metal under a via cut; treat enclosure failures as hard errors.
- **Supply sizing (`supply-drop-is-computed`):** verify both electromigration (peak current near pad, via counts included) and IR drop (longest cumulative path at far tap) using foundry RC data stamped with metal option, corner, and temperature.
- **Draw before acting (`render-before-acting`):** when a geometric hypothesis survives two measurements and is about to trigger an edit, render the actual stream first.

## Compact Invariants (SLM)

- Default to bracket sharing for matched pairs with shared S/D; unmerged for mirror banks.
- Import foundry cells from qualified base libraries, never stream-first.
- Space cells by full bounding box and widest marker extent, never origin points.
- Record true metal slabs for pins/rails; derive exported interfaces from code, never by hand.
- Check both via enclosure and spacing offline; check both EM (with via count) and IR drop.
- Render disputed layout geometry before patching it.
