#!/usr/bin/env python3
"""Which simulator, and which mode of it, a bench runs on -- read, never guessed.

Three sources, in this order:

1. ``SIMSEL_ARGS`` in the environment: raw simulator arguments for this
   process (``"+preset=cx +mt=4"``; ``""`` is plain). An experiment, so the
   choice reports ``source="env"`` and names no gate.
2. The port's declaration, ``analog/specs/simulators.json``: per bench, an
   engine and a mode, and -- for anything other than the port's REFERENCE
   (usually plain Spectre) -- the id of a recorded gate that justified it.
3. The port's ``default`` bench entry, else plain Spectre.

The site table beside this file (``simulators.json``, vendored) says what
each engine/mode passes on the command line and what it checks out of which
licence pool, as measured.

⛔ A choice that leaves the reference without a recorded gate is REFUSED
(ValueError), not quietly used. Switching a bench family to another solver or
simulator is a claim that the numbers do not move; the gate is that claim's
evidence, and the ledger is what stops it being re-derived every session
(docs/howto/shared/choose-the-simulator.md, rule 4).

Stdlib only, Python 3.6+: it runs on the cluster inside the PDK wrapper, too.

  python3 simsel/choose.py [bench] [--licences]
"""
import importlib.util
import json
import os
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "simulators.json")
DECL_REL = os.path.join("analog", "specs", "simulators.json")
ENV = "SIMSEL_ARGS"
REFERENCE = {"engine": "spectre", "mode": "plain"}
#: verdicts a declaration may cite. "provisional" is allowed and SAID every
#: time the choice is described; anything else ("fail", "open") is refused.
USABLE = ("pass", "provisional")


def repo_root():
    """The checkout this copy sits in (simsel/ is at its top)."""
    return os.path.dirname(HERE)


def load_site(path=SITE):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_decl(root=None):
    """The port's declaration, or {} when it has none (every bench is then
    on the reference)."""
    path = os.path.join(root or repo_root(), DECL_REL)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def choose(bench=None, root=None, site=None, decl=None, env=None):
    """A dict: engine, mode, args, tokens, gate, source, bench.

    Raises ValueError for an engine or mode the site table does not know, and
    for a non-reference choice whose gate is missing or not usable."""
    site = load_site() if site is None else site
    decl = load_decl(root) if decl is None else decl
    env = os.environ if env is None else env
    if ENV in env:
        return dict(engine="spectre", mode=None, args=shlex.split(env[ENV]), tokens=None, gate=None,
                    source="env", bench=bench)
    benches = decl.get("benches", {})
    if bench and bench in benches:
        entry, source = benches[bench], "declaration"
    elif "default" in benches:
        entry, source = benches["default"], "default"
    else:
        entry, source = dict(REFERENCE), "reference"
    engine, mode = entry.get("engine"), entry.get("mode")
    eng = site.get("engines", {}).get(engine)
    if eng is None:
        raise ValueError("simsel: bench %r names engine %r, which the site table does not know" % (bench, engine))
    m = eng.get("modes", {}).get(mode)
    if m is None:
        raise ValueError("simsel: bench %r names %s mode %r, which the site table does not know (it has: %s)"
                         % (bench, engine, mode, ", ".join(sorted(eng.get("modes", {})))))
    gate = None
    ref = decl.get("reference", REFERENCE)
    if (engine, mode) != (ref.get("engine"), ref.get("mode")):
        gid = entry.get("gate")
        gates = {g.get("id"): g for g in decl.get("gates", [])}
        if not gid or gid not in gates:
            raise ValueError("simsel: bench %r is declared on %s/%s, away from the reference %s/%s, and names no "
                             "recorded gate -- record the paired run in the declaration's gates first"
                             % (bench, engine, mode, ref.get("engine"), ref.get("mode")))
        gate = gates[gid]
        if gate.get("verdict") not in USABLE:
            raise ValueError("simsel: bench %r cites gate %r with verdict %r; only %s may be used"
                             % (bench, gid, gate.get("verdict"), "/".join(USABLE)))
    return dict(engine=engine, mode=mode, args=list(m.get("args", [])), tokens=m.get("tokens"), gate=gate,
                source=source, bench=bench)


def describe(ch):
    """One line for a run log: what was chosen, from where, on what evidence."""
    if ch["source"] == "env":
        return "simsel: %s %s (from $%s, ungated)" % (ch["engine"], " ".join(ch["args"]) or "plain", ENV)
    s = "simsel: %s/%s %s(bench %s, %s)" % (ch["engine"], ch["mode"],
                                            (" ".join(ch["args"]) + " ") if ch["args"] else "",
                                            ch["bench"] or "-", ch["source"])
    if ch["gate"]:
        s += "; gate %s %s" % (ch["gate"].get("id"), ch["gate"].get("verdict"))
        if ch["gate"].get("verdict") == "provisional":
            s += " -- " + ch["gate"].get("why_provisional", "see the declaration")
    return s


def _license_module(root=None):
    """The port's vendored license.py (or the flowkit's), loaded by path; on
    the cluster, where the checkout carries no deployment/bnl/jobs, the copy
    the job picker ships to ~/.asicjobs/bin."""
    root = root or repo_root()
    cands = [os.path.join(root, *rel) for rel in (("deployment", "bnl", "jobs", "bin", "license.py"),
                                                   ("jobs", "bin", "license.py"))]
    cands.append(os.path.expanduser(os.path.join("~", ".asicjobs", "bin", "license.py")))
    for p in cands:
        if os.path.exists(p):
            spec = importlib.util.spec_from_file_location("simsel_license", p)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    return None


def licences(ch, seats=None, root=None):
    """(ok, text): whether every pool the choice draws from has the tokens free
    now. ok is None when it cannot be told (no table entry, or no lmstat here:
    off the cluster, or outside the PDK wrapper). Never raises."""
    tokens = ch.get("tokens")
    if tokens is None:
        return None, "licence need not measured for this mode"
    if not tokens:
        return True, "no licence"
    if seats is None:
        mod = _license_module(root)
        if mod is None:
            return None, "no license.py in this checkout"
        seats = mod.seats
    ok, parts = True, []
    for feat, n in sorted(tokens.items()):
        try:
            s = seats(feat)
        except Exception as e:                      # lmstat absent, server down: say so, never stop a run
            s, why = None, str(e)[:60]
        else:
            why = "lmstat unavailable"
        if not s or s.get("free") is None:
            ok = None if ok else ok
            parts.append("%s needs %d, free unknown (%s)" % (feat, n, why))
            continue
        if s["free"] < n:
            ok = False
        parts.append("%s needs %d, %d of %d free" % (feat, n, s["free"], s.get("issued", -1)))
    return ok, "; ".join(parts)


def main(argv):
    bench = next((a for a in argv if not a.startswith("-")), None)
    ch = choose(bench)
    print(describe(ch))
    if "--licences" in argv:
        print("licences: %s" % licences(ch)[1])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
