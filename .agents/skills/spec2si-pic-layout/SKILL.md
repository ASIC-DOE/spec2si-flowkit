---
name: spec2si-pic-layout
description: >
  Silicon photonics layout generation, connector placement, polygon-based
  connectivity audits, and disclosure-safe rendering. Use when generating or
  auditing photonic GDS, waveguides, bends, pads, or optical/RF interconnects.
metadata:
  spec2si_schema: 1
  pack: photonics
  roles: [pic-layout]
  disclosure: public
  policy_rules: [real-slabs, render-before-acting, derive-from-geometry, provenance]
  max_tokens_frontier: 850
  max_tokens_slm: 250
  updated: "2026-12-23"
---

# spec2si-pic-layout

Photonic layouts mix curved/tapered polygons, non-axis-aligned ports, and strict foundry disclosure rules.

## Geometry and connectivity

- **Place by measured bounding box / port frame**, never by unverified rotation conventions; verify both port coordinates and propagation direction vectors after every transform.
- **Audit connectivity using true polygons, not bounding boxes (`real-slabs`):** tapered RF launches (such as GSG pads) have overlapping bounding boxes even when legally separated, and bbox-only checks both miss shorts and produce false positives.
- **Normalize line endings (CRLF to LF)** on copies of any vendor layer map or text deck before feeding tools that parse them strictly.
- Verify the active layout engine's required environment flags (e.g., photonics PCell license/option flags) so empty-drawn cells are refused immediately rather than logged quietly.

## Disclosure and rendering

- Render layouts by layer number and keep private layer-name tables on approved local/cluster storage (`render-before-acting`).
- Never commit raw GDS/OAS streams, PDK layer tables, or kit cell/rule names extracted from rendered images or decks.
- Capture qualified layouts through the library/cell/view design record so manifests hold metadata and hashes only, never confidential bytes.

## Compact Invariants (SLM)

- Place connectors by measured bbox/port frame and check port direction vectors.
- Audit curved and tapered pads (e.g. GSG) with true polygons, never bounding boxes.
- Normalize CRLF to LF on copies of vendor layer maps and text decks.
- Refuse empty PCell draws caused by missing photonics environment flags.
- Never commit GDS/OAS, layer maps, or kit-derived names from renders or decks.
