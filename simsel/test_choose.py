"""simsel.choose: the reference by default, a declared choice only with a usable gate, and an honest licence line.

  python3 -m pytest simsel/test_choose.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from simsel import choose as C  # noqa: E402

SITE = C.load_site()
GATE = {"id": "g1", "verdict": "pass"}


def decl(**benches):
    return {"benches": benches, "gates": [GATE, {"id": "g2", "verdict": "provisional", "why_provisional": "half done"},
                                          {"id": "g3", "verdict": "fail"}]}


def raises(fn):
    try:
        fn()
    except ValueError as e:
        return str(e)
    raise AssertionError("expected ValueError")


def test_no_declaration_is_plain_spectre():
    ch = C.choose("anything", decl={}, env={})
    assert (ch["engine"], ch["mode"], ch["args"], ch["source"]) == ("spectre", "plain", [], "reference")


def test_declared_bench_with_a_passing_gate():
    ch = C.choose("b", decl=decl(b={"engine": "spectre", "mode": "x_cx_mt4", "gate": "g1"}), env={})
    assert ch["args"] == ["+preset=cx", "+mt=4"] and ch["gate"]["id"] == "g1" and ch["source"] == "declaration"
    assert ch["tokens"] == {"Virtuoso_Multi_mode_Simulation": 6, "Spectre_X_MMSIM_Lk": 6}


def test_a_choice_off_the_reference_without_a_gate_is_refused():
    assert "no recorded gate" in raises(lambda: C.choose("b", decl=decl(b={"engine": "spectre", "mode": "aps_mt2"}),
                                                         env={}))
    assert "no recorded gate" in raises(lambda: C.choose(
        "b", decl=decl(b={"engine": "spectre", "mode": "aps_mt2", "gate": "nope"}), env={}))


def test_a_failed_gate_is_refused_and_a_provisional_one_is_said():
    assert "fail" in raises(lambda: C.choose("b", decl=decl(b={"engine": "spectre", "mode": "aps_mt2", "gate": "g3"}),
                                             env={}))
    ch = C.choose("b", decl=decl(b={"engine": "spectre", "mode": "aps_mt2", "gate": "g2"}), env={})
    assert "provisional" in C.describe(ch) and "half done" in C.describe(ch)


def test_unknown_engine_or_mode_is_refused():
    assert "engine" in raises(lambda: C.choose("b", decl=decl(b={"engine": "hspice", "mode": "x"}), env={}))
    assert "x_cx_mt8" in raises(lambda: C.choose("b", decl=decl(b={"engine": "spectre", "mode": "x_cx_mt8"}),
                                                  env={}))


def test_an_undeclared_bench_takes_the_port_default():
    d = decl(default={"engine": "spectre", "mode": "plain"})
    assert C.choose("other", decl=d, env={})["source"] == "default"


def test_a_port_whose_reference_is_not_spectre_needs_no_gate_for_it():
    d = {"reference": {"engine": "josim", "mode": "default"}, "benches": {"default": {"engine": "josim",
                                                                                     "mode": "default"}}}
    ch = C.choose("sfq", decl=d, env={})
    assert ch["engine"] == "josim" and ch["gate"] is None and ch["tokens"] == {}


def test_the_environment_overrides_and_says_it_is_ungated():
    ch = C.choose("b", decl=decl(b={"engine": "spectre", "mode": "x_cx_mt4", "gate": "g1"}),
                  env={C.ENV: "+aps +mt=2"})
    assert ch["args"] == ["+aps", "+mt=2"] and ch["source"] == "env" and "ungated" in C.describe(ch)
    assert C.choose("b", decl={}, env={C.ENV: ""})["args"] == []


def test_licences_reads_free_seats_and_never_raises():
    ch = C.choose("b", decl=decl(b={"engine": "spectre", "mode": "x_cx_mt4", "gate": "g1"}), env={})
    free = {"Virtuoso_Multi_mode_Simulation": dict(free=14, issued=54), "Spectre_X_MMSIM_Lk": dict(free=3, issued=42)}
    ok, text = C.licences(ch, seats=lambda f: free[f])
    assert ok is False and "needs 6, 3 of 42 free" in text
    free["Spectre_X_MMSIM_Lk"]["free"] = 36
    assert C.licences(ch, seats=lambda f: free[f])[0] is True

    def boom(f):
        raise OSError("no lmstat")
    ok, text = C.licences(ch, seats=boom)
    assert ok is None and "unknown" in text
    assert C.licences(dict(tokens=None))[0] is None
    assert C.licences(dict(tokens={})) == (True, "no licence")


def test_the_site_table_says_how_every_token_count_was_measured():
    for name, eng in SITE["engines"].items():
        for mode, m in eng["modes"].items():
            assert isinstance(m.get("args"), list), (name, mode)
            if m.get("tokens"):
                assert m.get("measured"), "%s/%s has a token count with no measurement" % (name, mode)
                for feat in m["tokens"]:
                    assert feat in SITE["pools"], "%s/%s draws from %s, which pools does not list" % (name, mode,
                                                                                                  feat)
            if m.get("tokens") is None:
                assert m.get("measured") is None, "%s/%s: unmeasured tokens must say so" % (name, mode)
