"""Thin adapter over the Valence engine.

Valence is an external artifact with recorded provenance, never an authority.
Only its `verdict` module carries a compatibility obligation, so this adapter
touches nothing else and pins the ruleset major version it was written against.
A verdict whose ruleset major version differs is not interpreted.
"""

from __future__ import annotations

from typing import Any

from valence import BOUNDARY_VERSION, RULESET_VERSION
from valence import assess_reaction as _assess
from valence.verdict import digest as _valence_digest

#: Interpreted ruleset major version. A refuting rule added upstream can turn a
#: consistent claim into a refuted one, so a major bump is not interpreted until
#: this adapter is reviewed against it.
PINNED_RULESET_MAJOR = "0"
PINNED_BOUNDARY = "valence-verdict-v1"


class BoundaryError(RuntimeError):
    """The installed Valence does not match the pinned boundary."""


def _major(version: str) -> str:
    return version.rsplit("-", 1)[-1].split(".", 1)[0]


def provenance() -> dict[str, Any]:
    return {
        "ruleset_version": RULESET_VERSION,
        "boundary_version": BOUNDARY_VERSION,
        "pinned_ruleset_major": PINNED_RULESET_MAJOR,
    }


def verify_boundary() -> None:
    if BOUNDARY_VERSION != PINNED_BOUNDARY:
        raise BoundaryError(
            f"Valence boundary {BOUNDARY_VERSION} is not the pinned {PINNED_BOUNDARY}"
        )
    if _major(RULESET_VERSION) != PINNED_RULESET_MAJOR:
        raise BoundaryError(
            f"Valence ruleset {RULESET_VERSION} is outside pinned major {PINNED_RULESET_MAJOR}"
        )


#: Valence rule id to the ChemLab check name that reports it.
REPORTED: dict[str, str] = {
    "L1.balance.deficit": "element_sourcing",
    "L1.balance.closure": "stoichiometric_closure",
    "L1.redox.electrons": "carbon_redox",
    "L1.charge.net": "formal_charge",
    "L1.provenance.atom_map": "mapped_product_provenance",
    "L1.provenance.skeleton": "skeleton_provenance",
    "L2.role.contribution": "precursor_roles",
    "L2.structure.isolable": "structural_isolability",
    "L3.mechanism.elementary_path": "elementary_mechanism",
}

#: Which reported checks may contribute a contradiction to the evidence
#: outcome. Both are sound without a condition model: an element the product
#: needs and nothing supplies, and a species that cannot be isolated.
CONTRADICTING: frozenset[str] = frozenset({"element_sourcing", "structural_isolability"})

_STATUS = {
    "refutation": "fail",
    "consistency": "pass",
    "estimate": "observed",
    "unknown": "unknown",
    "error": "error",
    "conformal": "unknown",
}


def assess(
    product: str, precursors: tuple[str, ...], *, mapped_reaction: str | None = None
) -> dict[str, Any]:
    """Run Valence and translate its verdicts into ChemLab check shapes.

    Scope text travels with every entry. A refutation here is bounded by the
    scope Valence printed, and dropping that text would turn a scoped finding
    into a claim of impossibility. A measured false-refutation bound travels
    with it where upstream attached one, for the same reason: it qualifies the
    finding, and it is a property of the rule rather than of the chemistry.
    """
    verify_boundary()
    try:
        assessment = _assess(product, list(precursors), mapped_reaction=mapped_reaction)
    except Exception as exc:
        return {
            "status": "error",
            "reason": f"{type(exc).__name__}: {exc}",
            "provenance": provenance(),
            "checks": {},
        }
    checks: dict[str, Any] = {}
    for verdict in (*assessment.verdicts, *assessment.conformal_rejections):
        name = REPORTED.get(verdict.rule)
        if name is None:
            continue
        entry: dict[str, Any] = {
            "status": _STATUS[verdict.kind],
            "reason": verdict.claim,
            "scope": verdict.scope,
            "valence_rule": verdict.rule,
            "valence_kind": verdict.kind,
            "derivation": list(verdict.derivation),
            "observations": verdict.data,
        }
        # Upstream attaches a measured false-refutation bound to a refutation
        # from a rule it has promoted to mandatory, and nothing else. That
        # measurement is what distinguishes a refutation worth acting on from an
        # advisory one, so it travels with the finding rather than being left
        # behind at the boundary. Renamed: `error` is already a check status
        # here, and the two are unrelated. Absent when upstream measured
        # nothing, so an advisory finding's shape does not change.
        if verdict.error_rate is not None and verdict.reference_set is not None:
            entry["false_refutation_bound"] = verdict.error_rate
            entry["false_refutation_reference_set"] = verdict.reference_set
        # A rule may report more than once; keep the strongest finding and the
        # count, rather than letting a later pass hide an earlier failure.
        existing = checks.get(name)
        if existing is None or (existing["status"] != "fail" and entry["status"] == "fail"):
            checks[name] = entry
        checks[name]["occurrences"] = (existing or {}).get("occurrences", 0) + 1
    envelope = assessment.envelope()
    return {
        "status": "observed",
        "reason": "valence_assessment_recorded",
        "outcome": assessment.outcome,
        "chemical_feasibility": assessment.feasibility,
        "coverage": assessment.coverage.payload(),
        "provenance": provenance(),
        "assessment_digest": envelope["assessment_digest"],
        "checks": checks,
    }


def contradictions(result: dict[str, Any]) -> list[str]:
    """Check names whose finding is a sound contradiction."""
    return sorted(
        name
        for name, entry in result.get("checks", {}).items()
        if name in CONTRADICTING and entry["status"] == "fail"
    )


def digest(payload: Any) -> str:
    return _valence_digest(payload)
