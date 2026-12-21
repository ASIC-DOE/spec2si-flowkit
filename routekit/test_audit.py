#!/usr/bin/env python3
"""Gates for routekit.audit -- every check paired with a poison control.

The stub rules object below is the WHOLE process interface the engine may
touch; a new `rules.` access in audit.py fails here first, which is the
point -- the seam is load-bearing.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                os.pardir))
from routekit import audit                                 # noqa: E402

GAP = 0.05


class StubRules(object):
    """A minimal, self-consistent fictional process."""

    def min_space(self, layer):
        return 0.05

    def line_end_space(self, layer):
        return 0.07

    def wide_metal_tiers(self, layer):
        return [{"width_gt_um": 1.5, "parallel_run_gt_um": 1.5,
                 "space_um": 0.5}]

    def min_width(self, layer):
        return 0.05

    def min_area(self, layer):
        return 0.014

    def landing_pad(self, layer):
        return 0.12

    def compact_edge(self):
        return 0.13

    def via_geometry(self, cut):
        return (0.05, 0.05, 0.0)

    def via_enclosure_crowded(self):
        return None

    def via_tier(self, cut):
        return "VIAx"

    def via_redundancy_tiers(self, tier):
        return ({"rule": "VIAx.R.2", "width_and_length_gt_um": 0.18,
                 "max_space_um": 0.1},)

    def via_pair_space(self, cut):
        return 0.1

    def via_rect_cut(self, cut=None):
        raise KeyError("no rectangular cut in the stub kit")

    def plate_proximity_rules(self):
        return ({"rule": "VIA1.R.4", "plate_min_width_um": 0.18,
                 "plate_min_length_um": 0.18, "max_distance_um": 0.5},)


R = StubRules()


def _r(layer, x1, y1, x2, y2, net):
    return (layer, x1, y1, x2, y2, net)


# ---- shorts / opens / run ----------------------------------------------

def test_shorts_fires_on_touching_foreign_nets():
    rec = [_r("M2", 0, 0, 1, 0.1, "a"), _r("M2", 1, 0, 2, 0.1, "b")]
    sh, nr = audit.shorts(rec, GAP)
    assert len(sh) == 1 and "SHORT" in sh[0]


def test_shorts_clean_when_separated():
    rec = [_r("M2", 0, 0, 1, 0.1, "a"), _r("M2", 1.2, 0, 2, 0.1, "b")]
    sh, nr = audit.shorts(rec, GAP)
    assert sh == [] and nr == []


def test_near_fires_on_unbridged_same_net_pair():
    rec = [_r("M2", 0, 0, 1, 0.1, "a"), _r("M2", 1.02, 0, 2, 0.1, "a")]
    sh, nr = audit.shorts(rec, GAP)
    assert sh == [] and len(nr) == 1 and "NEAR" in nr[0]


def test_near_silent_when_a_third_shape_bridges():
    rec = [_r("M2", 0, 0, 1, 0.1, "a"), _r("M2", 1.02, 0, 2, 0.1, "a"),
           _r("M2", 0.9, 0.1, 1.1, 0.3, "a"),
           _r("M2", 0.9, 0.05, 1.1, 0.15, "a")]
    # the two bridge shapes touch both halves: one component, no finding
    sh, nr = audit.shorts(rec, GAP)
    assert sh == []
    assert all("NEAR M2 a/a" not in ln or "x0" in ln for ln in nr) or nr == []


def test_via_short_fires_on_foreign_metal_over_cut():
    rec = [_r("VIA1", 0, 0, 0.05, 0.05, "a"),
           _r("M2", -0.1, -0.1, 0.1, 0.1, "b")]
    sh, _nr = audit.shorts(rec, GAP)
    assert any("VIA1>M2" in ln for ln in sh)


def test_opens_fires_on_a_split_net():
    rec = [_r("M1", 0, 0, 1, 0.1, "a"), _r("VIA1", 0.4, 0, 0.5, 0.1, "a"),
           _r("M1", 2, 0, 3, 0.1, "a"), _r("VIA1", 2.4, 0, 2.5, 0.1, "a")]
    out = audit.opens(rec)
    assert len(out) == 1 and out[0].startswith("OPEN a")


def test_opens_ignores_single_conductor_island():
    # a lone terminal reaches its net THROUGH the device: not an open
    rec = [_r("M1", 0, 0, 1, 0.1, "a"), _r("VIA1", 0.4, 0, 0.5, 0.1, "a"),
           _r("M1", 2, 0, 3, 0.1, "a")]
    assert audit.opens(rec) == []


def test_opens_connected_through_via_overlap():
    rec = [_r("M1", 0, 0, 1, 0.1, "a"), _r("VIA1", 0.4, 0.02, 0.5, 0.08, "a"),
           _r("M2", 0.3, -0.5, 0.6, 0.5, "a"),
           _r("M2", 0.3, 0.5, 0.6, 1.5, "a"),
           _r("VIA2", 0.4, 0.6, 0.5, 0.7, "a"),
           _r("M3", 0.3, 0.55, 0.6, 0.75, "a")]
    assert audit.opens(rec) == []


def test_run_reports_an_untagged_block():
    rec = [_r("M1", 0, 0, 1, 0.1, None), _r("M2", 0, 0.3, 1, 0.4, None)]
    n, lines = audit.run(rec, GAP, verbose=False)
    assert n == 1 and lines and lines[0].startswith("UNTAGGED")


def test_run_clean_on_a_tagged_clean_layout():
    rec = [_r("M1", 0, 0, 1, 0.1, "a"), _r("M1", 0, 0.3, 1, 0.4, "b")]
    n, lines = audit.run(rec, GAP, verbose=False)
    assert n == 0


# ---- spacing ------------------------------------------------------------

def test_spacing_fires_under_the_rule():
    rec = [_r("M2", 0, 0, 1, 0.2, "a"), _r("M2", 0, 0.24, 1, 0.5, "b")]
    out = audit.spacing(R, rec, layers=("M2",))
    assert len(out) == 1 and "SPACE M2" in out[0]


def test_spacing_clean_at_the_rule():
    rec = [_r("M2", 0, 0, 1, 0.2, "a"), _r("M2", 0, 0.26, 1, 0.5, "b")]
    assert audit.spacing(R, rec, layers=("M2",)) == []


def test_spacing_diagonal_pair_is_not_exempt():
    # 0.03 apart in BOTH axes is 0.042 apart -- and it drew a real M2.S.1
    rec = [_r("M2", 0, 0, 1, 1, "a"), _r("M2", 1.03, 1.03, 2, 2, "b")]
    out = audit.spacing(R, rec, layers=("M2",))
    assert len(out) == 1


def test_spacing_line_end_takes_the_larger_value():
    # 0.06 clears the 0.05 flat rule; a 0.05-tall line end wants 0.07
    rec = [_r("M2", 0, 0, 1, 0.05, "a"), _r("M2", 1.06, 0, 2, 0.05, "b")]
    out = audit.spacing(R, rec, layers=("M2",))
    assert len(out) == 1 and "line-end" in out[0]


def test_spacing_two_line_ends_take_the_pair_value():
    """tsmc28's M2.S.12 class: BOTH facing edges are line-ends -> a
    third, stricter number. 0.075 clears the flat 0.05 AND the 0.07
    either-edge value; with a 0.08 pair value recorded it must fire --
    and stay quiet at 0.08, and stay an either-edge case when only ONE
    facing edge is a line-end."""
    import copy as _copy
    from routekit.test_card import MINI_CARD
    from routekit import card as _card
    c = _copy.deepcopy(MINI_CARD)
    c["metal"]["Mxf"]["line_end_pair_space_um"] = {"value": 0.08,
                                                  "rule": "Mx.S.12"}
    Rp = _card.CardRules(c)
    end_end = [_r("M2", 0, 0, 1, 0.05, "a"),
               _r("M2", 1.075, 0, 2, 0.05, "b")]
    assert len(audit.spacing(Rp, end_end, layers=("M2",))) == 1
    clean = [_r("M2", 0, 0, 1, 0.05, "a"),
             _r("M2", 1.08, 0, 2, 0.05, "b")]
    assert audit.spacing(Rp, clean, layers=("M2",)) == []
    end_side = [_r("M2", 0, 0, 1, 0.05, "a"),
                _r("M2", 1.075, -1, 1.2, 1, "b")]
    assert audit.spacing(Rp, end_side, layers=("M2",)) == []
    # and WITHOUT the pair value the same end-end gap is legal -- the
    # negative control that proves the new number is doing the work
    assert audit.spacing(R, end_end, layers=("M2",)) == []


def test_spacing_ref_vs_ref_is_not_ours():
    ref = [_r("M2", 0, 0, 1, 0.2, "a"), _r("M2", 0, 0.22, 1, 0.5, "b")]
    assert audit.spacing(R, [], ref=ref, layers=("M2",)) == []


def test_spacing_same_polygon_notch_is_reported():
    # two arms of one net joined further east: the 0.04 slot between them
    # is a violation even though they are one component
    rec = [_r("M2", 0, 0.0, 1.0, 0.2, "a"),
           _r("M2", 0, 0.24, 1.0, 0.44, "a"),
           _r("M2", 0.9, 0.0, 1.0, 0.44, "a")]
    out = audit.spacing(R, rec, layers=("M2",))
    assert len(out) == 1 and "notch" in out[0]


# ---- min_area / min_edge ------------------------------------------------

def test_min_area_fires_on_a_small_island():
    rec = [_r("M2", 0, 0, 0.11, 0.05, "a"),
           _r("M2", 5, 5, 6, 6, "b")]
    out = audit.min_area(R, rec, layers=("M2",))
    assert any("A.2" in ln for ln in out)


def test_min_area_compact_island_fails_at_any_area():
    # 0.12 x 0.12 = 0.0144 um2 clears A.2's 0.014 and still fails A.3
    rec = [_r("M2", 0, 0, 0.12, 0.12, "a")]
    out = audit.min_area(R, rec, layers=("M2",))
    assert len(out) == 1 and "A.3" in out[0]


def test_min_area_island_merged_with_ref_is_clean():
    rec = [_r("M2", 0, 0, 0.11, 0.05, "a")]
    ref = [_r("M2", 0.05, -0.5, 0.5, 0.5, "a")]
    assert audit.min_area(R, rec, ref=ref, layers=("M2",)) == []


def test_min_edge_fires_where_both_edges_are_short():
    # a 0.11 foot proud of a 0.09 stub by 0.01, with the stub ending
    # 0.03 past the foot: the 0.01 step edge meets the 0.03 remnant of
    # the stub end at one vertex -- both under min width
    rec = [_r("M2", 0, 0, 0.09, 0.60, "a"),
           _r("M2", -0.01, 0.46, 0.10, 0.57, "a")]
    out = audit.min_edge(R, rec, layers=("M2",))
    assert out and all("G.4" in ln for ln in out)


def test_min_edge_clean_on_a_plain_wire():
    rec = [_r("M2", 0, 0, 0.09, 5.0, "a")]
    assert audit.min_edge(R, rec, layers=("M2",)) == []


# ---- via gates ----------------------------------------------------------

def test_via_enclosure_fires_on_an_uncovered_cut():
    rec = [_r("VIA1", 0, 0, 0.05, 0.05, "a"),
           _r("M1", 0, 0, 0.05, 0.05, "a"),          # flush: no e_along
           _r("M2", -0.2, -0.2, 0.3, 0.3, "a")]
    out = audit.via_enclosure(R, rec)
    assert len(out) == 1 and "ENC VIA1:M1" in out[0]


def test_via_enclosure_either_orientation_passes():
    # enclosure along y only -- the disjunction accepts it
    rec = [_r("VIA1", 0, 0, 0.05, 0.05, "a"),
           _r("M1", 0, -0.05, 0.05, 0.10, "a"),
           _r("M2", 0, -0.05, 0.05, 0.10, "a")]
    assert audit.via_enclosure(R, rec) == []


def test_via_enclosure_skips_an_undeclared_landing():
    rec = [_r("VIA1", 0, 0, 0.05, 0.05, "a"),
           _r("M2", -0.2, -0.2, 0.3, 0.3, "a")]
    assert audit.via_enclosure(R, rec) == []     # no M1 at all: not ours


def test_wide_landing_fires_on_a_lone_cut():
    rec = [_r("VIA1", 0.5, 0.5, 0.55, 0.55, "a"),
           _r("M1", 0, 0, 1, 1, "a")]
    out = audit.via_wide_landing(R, rec)
    assert len(out) == 1 and "WIDE VIAx.R.2" in out[0]


def test_wide_landing_pair_within_space_is_clean():
    rec = [_r("VIA1", 0.5, 0.5, 0.55, 0.55, "a"),
           _r("VIA1", 0.5, 0.62, 0.55, 0.67, "a"),
           _r("M1", 0, 0, 1, 1, "a")]
    assert audit.via_wide_landing(R, rec) == []


def test_via_plates_fires_on_a_branch_cut_near_a_plate():
    rec = [_r("M2", 0, 0, 1, 1, "p"),                    # the plate
           _r("M2", 1, 0.45, 1.4, 0.55, "p"),            # the branch
           _r("VIA1", 1.3, 0.47, 1.35, 0.52, "p")]       # lone square cut
    out = audit.via_plates(R, rec)
    assert len(out) == 1 and "PLATE VIA1.R.4" in out[0]


def test_via_plates_cut_on_the_plate_is_not_this_rule():
    rec = [_r("M2", 0, 0, 1, 1, "p"),
           _r("VIA1", 0.5, 0.5, 0.55, 0.55, "p")]
    assert audit.via_plates(R, rec) == []


def test_via_enclosure_per_layer_override_governs_that_metal_only():
    class OverrideRules(StubRules):
        def via_enclosure_for(self, cut, metal):
            return (0.3, 0.3) if metal == "M2" else None
    # covered to the TIER's enclosure on both metals: clean without the
    # override, and the M2 side alone fails once M2 wants 0.3
    rec = [_r("VIA1", 0, 0, 0.05, 0.05, "a"),
           _r("M1", 0, -0.05, 0.05, 0.10, "a"),
           _r("M2", 0, -0.05, 0.05, 0.10, "a")]
    assert audit.via_enclosure(R, rec) == []
    out = audit.via_enclosure(OverrideRules(), rec)
    assert len(out) == 1 and "VIA1:M2" in out[0]


# ---- via_wide_landing: the SITE has two conductors (viapair_probe) ------

def _r3_rules():
    """A two-tier card: R.2 above 0.18, R.3 above 0.44 wanting FOUR
    squares -- the shape the 28 nm deck measured over 31 islands."""
    import copy as _copy
    from routekit.test_card import MINI_CARD
    from routekit import card as _card
    c = _copy.deepcopy(MINI_CARD)
    c["via"]["VIAx"]["redundancy_tiers"] = [
        {"rule": "VIAx.R.2", "width_and_length_gt_um": 0.18,
         "options": [{"count": 2, "shape": "square",
                      "max_space_um": 0.1}]},
        {"rule": "VIAx.R.3", "width_and_length_gt_um": 0.44,
         "options": [{"count": 4, "shape": "square",
                      "max_space_um": 0.1}]},
    ]
    return _card.CardRules(c)


def _stub_bus(cuts):
    """A 0.05 um M1 stub landing on a 1.0 um M2 bus -- the R.3 site
    that hid on the tile's own geometry: the stub's width, the only
    number its caller declared, is 0.05."""
    return ([_r("M1", 0, 0, 0.05, 2.0, "a"),
             _r("M2", -0.5, 0, 0.5, 2.0, "a")] + cuts)


def test_wide_landing_tier_is_the_sites_not_one_conductors():
    """The pair this gate used to PASS on an R.3 site: the tier comes
    from the WIDEST conductor over the cut, and two squares are not in
    R.3's table at any spacing."""
    R = _r3_rules()
    pair = [_r("VIA1", 0, 0.2, 0.05, 0.25, "a"),
            _r("VIA1", 0, 0.345, 0.05, 0.395, "a")]
    out = audit.via_wide_landing(R, _stub_bus(pair))
    assert len(out) == 2 and "VIAx.R.3" in out[0]
    quad = [_r("VIA1", x, y, x + 0.05, y + 0.05, "a")
            for x in (0.0, 0.145) for y in (0.2, 0.345)]
    # the stub is 0.05 wide; the 2x2 needs a wider one -- widen it and
    # the site tier STAYS R.3 (the bus's), which is the point
    rec = [_r("M1", 0, 0, 0.195, 2.0, "a"),
           _r("M2", -0.5, 0, 0.5, 2.0, "a")] + quad
    assert audit.via_wide_landing(R, rec) == []


def test_wide_landing_a_row_counts_like_a_square():
    """It is the COUNT, not the shape: four cuts in a ROW at the
    ceiling are one merged chain (`SIZE BY space/2` merges on
    abutment), and the deck accepts the row (stub_bus_4sq100)."""
    R = _r3_rules()
    row = [_r("VIA1", 0, 0.2 + i * 0.15, 0.05, 0.25 + i * 0.15, "a")
           for i in range(4)]
    assert audit.via_wide_landing(R, _stub_bus(row)) == []


def test_wide_landing_r2_site_pair_at_the_ceiling_is_legal():
    """Measured: the flow's own pair is legal at 0.080, 0.095 AND at
    0.100 -- the ceiling merges on abutment -- and a lone square
    fires."""
    R = _r3_rules()
    site = [_r("M1", 0, 0, 0.36, 0.36, "a"),
            _r("M2", 0.05, -0.5, 0.15, 0.5, "a")]
    pair = [_r("VIA1", 0.05, 0.05, 0.1, 0.1, "a"),
            _r("VIA1", 0.05, 0.2, 0.1, 0.25, "a")]     # gap exactly 0.10
    assert audit.via_wide_landing(R, site + pair) == []
    lone = [_r("VIA1", 0.05, 0.05, 0.1, 0.1, "a")]
    out = audit.via_wide_landing(R, site + lone)
    assert len(out) == 1 and "VIAx.R.2" in out[0]


def _naive_components(shapes):
    """The O(n^2) merge this module used until the grid replaced it."""
    from routekit import geom
    n = len(shapes)
    find, union = geom.union_find(n)
    for i in range(n):
        ax1, ay1, ax2, ay2 = shapes[i][1:5]
        for j in range(i + 1, n):
            bx1, by1, bx2, by2 = shapes[j][1:5]
            if (ax1 <= bx2 + 1e-9 and bx1 <= ax2 + 1e-9 and
                    ay1 <= by2 + 1e-9 and by1 <= ay2 + 1e-9):
                union(i, j)
    return [find(i) for i in range(n)]


def _partition(comp):
    seen, out = {}, []
    for c in comp:
        out.append(seen.setdefault(c, len(seen)))
    return out


def test_the_grid_merge_gives_the_SAME_partition_as_the_double_loop():
    """STOP **THIS IS AN OPTIMISATION OF A SIGNOFF GATE**, so the thing
    that matters is that it changed nothing. `_merge_components` was
    O(n^2) and is called on the REFERENCE set: the 4x ADC assembly hands
    it 71,517 M1 rects, 2.56 billion overlap tests, ~130 s per call --
    twenty minutes of a twenty-one minute build, silent while it ran.

    Two rects that touch must share a grid cell, so the grid finds every
    edge the double loop finds. Checked here on shapes chosen to exercise
    what a grid can get wrong: touching-only-at-an-edge, touching only at
    a CORNER, one rect spanning many cells, and coincident rects."""
    import random
    from routekit import audit as A
    random.seed(3)
    cases = []
    # abutting chain, corner touch, a long spanner, duplicates
    cases.append([("M1", 0.0, 0.0, 1.0, 1.0), ("M1", 1.0, 0.0, 2.0, 1.0),
                  ("M1", 2.0, 0.0, 3.0, 1.0)])
    cases.append([("M1", 0.0, 0.0, 1.0, 1.0), ("M1", 1.0, 1.0, 2.0, 2.0)])
    cases.append([("M1", 0.0, 0.0, 100.0, 0.1)]
                 + [("M1", float(k), 0.1, k + 0.5, 0.6) for k in range(60)])
    cases.append([("M1", 0.0, 0.0, 1.0, 1.0)] * 5)
    cases.append([("M1", 5.0, 5.0, 6.0, 6.0), ("M1", 50.0, 50.0, 51.0, 51.0)])
    for _ in range(12):
        n = random.randint(2, 60)
        rects = []
        for _k in range(n):
            x1, x2 = sorted((round(random.uniform(0, 8), 2),
                             round(random.uniform(0, 8), 2)))
            y1, y2 = sorted((round(random.uniform(0, 8), 2),
                             round(random.uniform(0, 8), 2)))
            rects.append(("M1", x1, y1, x2, y2))
        cases.append(rects)
    # ...and one deliberately INVERTED rect: not valid input, but the two
    # implementations must not disagree about it either
    cases.append([("M1", 3.0, 4.0, 1.0, 2.0), ("M1", 0.5, 0.5, 3.5, 4.5)])
    for k, sh in enumerate(cases):
        got = _partition(A._merge_components(list(sh)))
        want = _partition(_naive_components(list(sh)))
        assert got == want, "case %d: %s" % (k, sh[:4])


def test_the_near_index_never_misses_a_shape_within_reach():
    """The spacing gate stopped scanning every reference shape and now
    asks a grid which ones are within `reach`. That is only sound if the
    grid is EXACT: a missed neighbour is a spacing violation that is
    never reported, which is the silent direction."""
    import random
    from routekit import audit as A
    random.seed(5)
    sh = [("M1", round(random.uniform(0, 40), 3), round(random.uniform(0, 40), 3),
           0.0, 0.0) for _ in range(300)]
    sh = [(r[0], r[1], r[2], r[1] + round(random.uniform(0.02, 3.0), 3),
           r[2] + round(random.uniform(0.02, 3.0), 3)) for r in sh]
    idxs = list(range(len(sh)))
    for reach in (0.0, 0.05, 0.5, 2.0):
        idx = A._NearIndex(sh, idxs, reach)
        for q in sh[:40]:
            got = set(idx.query(q[1], q[2], q[3], q[4]))
            want = set()
            for j in idxs:
                dx = max(sh[j][1] - q[3], q[1] - sh[j][3])
                dy = max(sh[j][2] - q[4], q[2] - sh[j][4])
                if dx <= reach + 1e-12 and dy <= reach + 1e-12:
                    want.add(j)
            assert want <= got, (reach, sorted(want - got)[:5])


# ---- the index: same findings as all pairs, in a fraction of the pairs --

def test_the_grid_never_misses_a_box_within_reach():
    """`_Grid` proposes and the gates decide, so a box it fails to propose is
    a finding nobody makes. Mixed sizes are the point: cut-sized, rail-long,
    plate-large, zero-area and (invalid, but it must not vanish) inverted."""
    import random
    rng = random.Random(11)
    boxes = []
    for _ in range(600):
        x, y = rng.uniform(0, 60), rng.uniform(0, 60)
        w, h = rng.choice([(0.05, 0.05), (rng.uniform(1, 50), 0.05),
                           (0.05, rng.uniform(1, 50)), (8.0, 8.0),
                           (0.0, 0.3), (rng.uniform(0, 1), rng.uniform(0, 1))])
        boxes.append((x, y, x + w, y + h))
    boxes.append((5.0, 5.0, 3.0, 4.0))
    grid = audit._Grid(boxes)
    norm = [(min(a, c), min(b, d), max(a, c), max(b, d))
            for a, b, c, d in boxes]
    for reach in (0.0, 0.05, 2.0):
        for k in range(0, len(boxes), 7):
            q = norm[k]
            for after in (-1, k):
                got = grid.query(q[0], q[1], q[2], q[3], reach, after)
                assert got == sorted(set(got)) and all(j > after for j in got)
                want = set(j for j, b in enumerate(norm) if j > after
                           and max(b[0] - q[2], q[0] - b[2]) <= reach + 1e-9
                           and max(b[1] - q[3], q[1] - b[3]) <= reach + 1e-9)
                assert want <= set(got), (reach, sorted(want - set(got))[:5])


class _EveryGrid(object):
    """The index that rules nothing out: with it the gates are all-pairs."""

    def __init__(self, boxes):
        self._n = len(list(boxes))

    def query(self, x1, y1, x2, y2, reach=0.0, after=-1):
        return list(range(after + 1, self._n))


class _BusyRules(StubRules):
    """Every optional rule switched on, so that every branch has a say."""

    def line_end_pair_space(self, layer):
        return 0.08

    def wide_metal_tiers(self, layer):
        return [{"width_gt_um": 0.15, "parallel_run_gt_um": 0.1,
                 "space_um": 0.12}]

    def via_geometry(self, cut):
        return (0.05, 0.03, 0.0)

    def via_enclosure_crowded(self):
        return {"rule": "Mx.EN.11", "metal_width_gt_um": 0.04,
                "metal_width_le_um": 0.3, "neighbour_space_lt_um": 0.2,
                "parallel_run_gt_um": 0.0, "value_um": 0.05}

    def via_redundancy_tiers(self, tier):
        return ({"rule": "VIAx.R.2", "width_and_length_gt_um": 0.18,
                 "options": ({"count": 2, "shape": "square",
                              "max_space_um": 0.1},)},
                {"rule": "VIAx.R.3", "width_and_length_gt_um": 0.44,
                 "options": ({"count": 4, "shape": "square",
                              "max_space_um": 0.13},
                             {"count": 1, "shape": "rectangular"})})

    def via_par_space(self, cut):
        return (0.1, -0.04)

    def via_rect_cut(self, cut=None):
        return (0.13, 0.05)


def _random_block(seed):
    """Dense rects on a 0.01 lattice: wires, pads, cut chains, plates with
    branches, duplicates -- enough for every gate to find something."""
    import random
    rng = random.Random(seed)
    side = rng.choice([1.5, 4.0, 12.0])
    nets = ["a", "b", "c", "d"][:rng.randint(2, 4)]

    def box(layer, x, y, w, h, net):
        return (layer, round(x, 2), round(y, 2), round(x + w, 2),
                round(y + h, 2), net)

    out = []
    for _ in range(rng.choice([30, 120, 300])):
        x, y = rng.uniform(0, side), rng.uniform(0, side)
        net, kind = rng.choice(nets), rng.random()
        if kind < 0.3:
            n = rng.randint(1, 3)
            step = rng.choice([0.1, 0.12, 0.18])
            for k in range(rng.choice([1, 1, 2, 4])):
                out.append(box("VIA%d" % n, x + k * step, y, 0.05, 0.05, net))
            e = rng.choice([0.0, 0.01, 0.05, 0.3])
            out.append(box("M%d" % n, x - e, y - 0.02, 0.05 + 2 * e, 0.09, net))
        elif kind < 0.55:
            long_ = rng.uniform(0.2, side)
            w, h = rng.choice([(long_, 0.05), (0.05, long_)])
            out.append(box(rng.choice(["M1", "M2", "M3", "M4"]), x, y, w, h,
                           net))
        elif kind < 0.95:
            out.append(box(rng.choice(["M1", "M2", "M3", "M4", "PO"]), x, y,
                           rng.uniform(0.02, 0.3), rng.uniform(0.02, 0.3), net))
        else:
            n = rng.randint(1, 3)
            w = rng.choice([0.3, 0.6])
            out.append(box("M%d" % n, x, y, w, w, net))
            out.append(box("M%d" % n, x + w, y + 0.02, 1.0, 0.08, net))
            for _k in range(rng.randint(1, 2)):
                out.append(box("VIA%d" % n, x + w + rng.uniform(0, 0.9),
                               y + 0.03, 0.05, 0.05, net))
        if rng.random() < 0.03:
            out.append(out[-1])
    return out


def _every_gate(rec, ref):
    rules = _BusyRules()
    layers = ("M1", "M2", "M3", "M4")
    sh, nr = audit.shorts(rec, GAP)
    return {
        "shorts": sh + nr,
        "opens": audit.opens(rec + ref),
        "enclosure": audit.via_enclosure(rules, rec, ref),
        "crowded": audit.via_crowded_enclosure(rules, rec, ref),
        "cut-space": audit.via_cut_space(rules, rec, ref),
        "wide": audit.via_wide_landing(rules, rec, ref),
        "plates": audit.via_plates(rules, rec, ref),
        "spacing": audit.spacing(rules, rec, ref, layers=layers),
        "min-area": audit.min_area(rules, rec, ref, layers=layers),
        "min-edge": audit.min_edge(rules, rec, ref, layers=layers),
    }


def test_the_index_changes_no_finding():
    """STOP **AN OPTIMISATION OF A SIGNOFF GATE HAS TO CHANGE NOTHING.** The
    same strings, counts, dedupe keys and example locations, with the index
    and with one that proposes every shape."""
    seen = {}
    real = audit._Grid
    for seed in range(60):
        rec = _random_block(seed)
        ref = _random_block(1000 + seed)[:40] if seed % 2 else []
        got = _every_gate(rec, ref)
        try:
            audit._Grid = _EveryGrid
            want = _every_gate(rec, ref)
        finally:
            audit._Grid = real
        for gate in want:
            assert got[gate] == want[gate], (seed, gate)
            seen[gate] = seen.get(gate, 0) + len(want[gate])
    # a comparison of two empty lists proves nothing
    assert all(seen.values()), seen


def _all_pairs_shorts(rec, gap):
    """`shorts` as it was before the index, reduced to (dicts of pairs)."""
    by, sh, nr = {}, {}, {}
    for ly, x1, y1, x2, y2, net in rec:
        by.setdefault(ly, []).append((x1, y1, x2, y2, net))

    def sep(a, b):
        return (max(a[0] - b[2], b[0] - a[2]), max(a[1] - b[3], b[1] - a[3]))

    for ly in audit.SHORT_LAYERS:
        shp = by.get(ly, [])
        find, union = audit._union_find(len(shp))
        for i, a in enumerate(shp):
            for j in range(i + 1, len(shp)):
                if a[4] == shp[j][4] and max(sep(a, shp[j])) <= 1e-6:
                    union(i, j)
        for i, a in enumerate(shp):
            for j in range(i + 1, len(shp)):
                b = shp[j]
                if max(sep(a, b)) > gap - 1e-6:
                    continue
                touch = max(sep(a, b)) <= 1e-6
                key = (ly,) + tuple(sorted((str(a[4]), str(b[4]))))
                if a[4] == b[4]:
                    if not touch and find(i) != find(j):
                        nr.setdefault(key, []).append((a, b))
                else:
                    (sh if touch else nr).setdefault(key, []).append((a, b))
    for vly, mls in audit.VIA_MET.items():
        for c in by.get(vly, ()):
            for ml in mls:
                for m in by.get(ml, ()):
                    if (m[4] != c[4] and m[0] < c[2] - 1e-6
                            and c[0] < m[2] - 1e-6 and m[1] < c[3] - 1e-6
                            and c[1] < m[3] - 1e-6):
                        key = (vly + ">" + ml,) + tuple(
                            sorted((str(c[4]), str(m[4]))))
                        sh.setdefault(key, []).append((c, m))

    def fmt(tag, d):
        return ["{} {} {}: x{} @ ({:.3f},{:.3f})".format(
            tag, k[0], "/".join(k[1:]), len(p),
            (max(p[0][0][0], p[0][1][0]) + min(p[0][0][2], p[0][1][2])) / 2,
            (max(p[0][0][1], p[0][1][1]) + min(p[0][0][3], p[0][1][3])) / 2)
            for k, p in sorted(d.items())]
    return fmt("SHORT", sh), fmt("NEAR", nr)


def _all_pairs_split_nets(rec):
    """`opens` as it was: every pair of one net's conductors."""
    by_net = {}
    conductors = (set(audit.METALS) | set(audit.VIA_MET) | set(audit.CONTACT)
                  | set(("OD", "PO", "M1")))
    for r in rec:
        if r[0] in conductors and r[5] is not None:
            by_net.setdefault(r[5], []).append(r)
    out = []
    for net, shp in sorted(by_net.items()):
        find, union = audit._union_find(len(shp))
        for i, a in enumerate(shp):
            for j in range(i + 1, len(shp)):
                b = shp[j]
                dx = max(a[1] - b[3], b[1] - a[3])
                dy = max(a[2] - b[4], b[2] - a[4])
                if a[0] == b[0]:
                    conn = dx <= 1e-6 and dy <= 1e-6
                else:
                    conn = dx < -1e-6 and dy < -1e-6 and (
                        b[0] in audit.VIA_MET.get(a[0], ())
                        or a[0] in audit.VIA_MET.get(b[0], ())
                        or b[0] in audit.CONTACT.get(a[0], ())
                        or a[0] in audit.CONTACT.get(b[0], ()))
                if conn:
                    union(i, j)
        comps = {}
        for i in range(len(shp)):
            comps.setdefault(find(i), []).append(i)
        big = [c for c in comps.values() if len(c) >= 2]
        if len(big) > 1:
            pieces = sorted(big, key=len)
            small = pieces[0]
            out.append(
                "OPEN {}: {} routed pieces (sizes {}), smallest at "
                "({:.3f},{:.3f})-({:.3f},{:.3f})".format(
                    net, len(big), "/".join(str(len(p)) for p in pieces),
                    min(shp[i][1] for i in small),
                    min(shp[i][2] for i in small),
                    max(shp[i][3] for i in small),
                    max(shp[i][4] for i in small)))
    return out


def test_shorts_and_opens_match_the_all_pairs_versions():
    """These two are restructured as well as indexed -- `opens` now asks only
    the layer pairs that can connect -- so they are held to the old code."""
    nshort = nopen = 0
    for seed in range(60):
        rec = _random_block(2000 + seed)
        for gap in (0.0, GAP, 0.2):
            want = _all_pairs_shorts(rec, gap)
            assert audit.shorts(rec, gap) == want, (seed, gap)
            nshort += len(want[0]) + len(want[1])
        assert audit.opens(rec) == _all_pairs_split_nets(rec), seed
        nopen += len(_all_pairs_split_nets(rec))
    assert nshort and nopen


def test_via_plates_a_second_cut_on_the_branch_clears_it():
    """The sibling count is by polygon, and a cut is not its own sibling even
    when the caller lists the same rect twice."""
    plate = [_r("M1", 0, 0, 0.4, 0.4, "a"),
             _r("M1", 0.4, 0.1, 1.4, 0.18, "a")]
    one = _r("VIA1", 0.6, 0.11, 0.65, 0.16, "a")
    two = _r("VIA1", 1.0, 0.11, 1.05, 0.16, "a")
    assert len(audit.via_plates(R, plate + [one])) == 1
    assert audit.via_plates(R, plate + [one, two]) == []
    # one finding, not two: the gate stops at its first cut per tier
    assert len(audit.via_plates(R, plate + [one, one])) == 1


def _drawn_array(ncol, nrow):
    """A drawn-metal capacitor array: every unit a few lines and a dozen cuts,
    every row one long bar, nearly all of it one net."""
    out = []
    for r in range(nrow):
        y = r * 0.75
        net = "B%d" % (0 if r % 4 else 1 + r // 4)
        for c in range(ncol):
            x = c * 1.3
            out.append(("M4", x, y, x + 1.2, y + 0.45, net))
            for yl in (0.0, 0.2, 0.4):
                out.append(("M5", x, y + yl, x + 1.2, y + yl + 0.05, net))
                for xv in (0.1, 0.22, 0.93, 1.05):
                    out.append(("VIA4", x + xv, y + yl, x + xv + 0.05,
                                y + yl + 0.05, net))
            for xv in (0.5, 0.62):
                out.append(("VIA3", x + xv, y + 0.2, x + xv + 0.05, y + 0.25,
                            net))
        out.append(("M3", -0.5, y + 0.13, ncol * 1.3, y + 0.31, net))
    # one rail per net, full height, joining that net's row bars
    for k, net in enumerate(sorted(set(q[5] for q in out))):
        x = -0.6 - 0.4 * k
        for r in range(nrow):
            if "B%d" % (0 if r % 4 else 1 + r // 4) == net:
                out.append(("M2", x, r * 0.75 + 0.13, 0.0, r * 0.75 + 0.31, net))
                out.append(("VIA2", -0.45, r * 0.75 + 0.2, -0.4,
                            r * 0.75 + 0.25, net))
        out.append(("M2", x, 0.0, x + 0.1, nrow * 0.75, net))
    return out


def test_a_large_array_is_audited_in_seconds():
    """The case that forced the index: 40 minutes of all-pairs on a 77k-rect
    array. Work is bounded in candidates proposed, which no slow host can
    change, and by a wall clock wide enough for any."""
    import time
    rec = _drawn_array(40, 40)
    assert len(rec) > 27000
    rules = _BusyRules()
    proposed = [0]
    real = audit._Grid.query

    def counting(self, *a, **k):
        got = real(self, *a, **k)
        proposed[0] += len(got)
        return got

    t0 = time.time()
    try:
        audit._Grid.query = counting
        audit.run(rec, GAP, verbose=False)
        audit.via_enclosure(rules, rec)
        audit.via_cut_space(rules, rec)
        audit.via_wide_landing(rules, rec)
        audit.via_crowded_enclosure(rules, rec)
        audit.via_plates(rules, rec)
        audit.spacing(rules, rec, layers=("M2", "M3", "M4", "M5"))
    finally:
        audit._Grid.query = real
    assert proposed[0] < 200 * len(rec), proposed[0]
    assert time.time() - t0 < 120.0
    # and the gate that matters here still sees one unit cut off its row
    cut = [q for q in rec
           if not (q[0] == "VIA3" and q[5] == "B0" and q[2] < 1.2
                   and 0.0 < q[1] < 1.2)]
    assert len(cut) < len(rec)
    assert any(ln.startswith("OPEN B0") for ln in audit.opens(cut))
