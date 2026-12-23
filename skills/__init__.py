"""Shared constants for the spec2si Agent Skills system.

Stdlib-only, Python 3.6.8+. Vendored from spec2si-flowkit via sync.py.
"""

SCHEMA_VERSION = 1

DISCLOSURE_TIERS = ("public", "port-internal", "onsite-only")
DISCLOSURE_RANK = {
    "public": 0,
    "port-internal": 1,
    "onsite-only": 2,
}

MODEL_TIERS = ("frontier", "onsite-120b", "local-slm")
ENDPOINTS = ("cloud", "bnl-brain", "local")
ONSITE_ENDPOINTS = ("bnl-brain", "local")

MAX_SKILL_LINES = 250
MAX_SLM_TOKENS = 450
MAX_SHIM_LINES = 80

SLM_HEADING = "## Compact Invariants (SLM)"
