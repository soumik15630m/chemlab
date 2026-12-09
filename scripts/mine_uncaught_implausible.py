"""Which obligation is missing: the proposals the engine cannot object to.

The measured coverage gap, not the ranking, is what bounds accuracy. On the
development partition the engine returns `unresolved` or `support` for most
expert-implausible proposals, which means no rule in it is capable of objecting.
Those rows are free adversarial examples and this script turns them into a
ranked list of candidate obligations.

Method, and its limits. Every row is reduced to a deterministic signature: the
functional groups the step consumes and installs, from the Valence L2 group
delta. A signature is then scored by how much commoner it is among uncaught
implausible proposals than among expert-plausible ones. A high ratio is a
hypothesis about which rule would pay, never a rule and never a chemical claim:
the same signature covers both a real transformation and an invented one, and
only a written rule with a scope and a citation can separate them.

Development partition only. Mining the final-reference partition would be
tuning a rule on the frozen evaluation.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from valence.l2_reactivity.transformation import group_delta

from chemlab.evidence.chemical_checks import POLICY, assess_reaction
from chemlab.evidence.reaction_library import reaction_input
from chemlab.records import canonical_bytes, digest
from scripts.measure_evidence_discrimination import (
    INPUT_COLUMN,
    LABEL_COLUMN,
    PINNED_BLOB,
    PINNED_BYTES,
    REFERENCES,
    _split_reaction,
    bound_knowledge,
    final_reference_identities,
    git_blob,
    likelihood_ratio,
)

#: Outcomes that mean no rule objected. `support` is the worse of the two: the
#: engine returned positive evidence for a proposal an expert rejected.
UNCAUGHT = ("support", "unresolved")
PARTITION = "development"


def signature(product: str, precursors: tuple[str, ...]) -> str:
    """Deterministic transformation signature from the encoded group delta."""
    delta = group_delta(product, list(precursors))
    consumed = "+".join(sorted(delta["consumed"])) or "none"
    installed = "+".join(sorted(delta["installed"])) or "none"
    return f"{consumed} -> {installed}"


#: A signature seen fewer times than this is not a hypothesis, it is one row.
MIN_SUPPORT = 3


def ranking_score(
    uncaught: int, uncaught_total: int, plausible: int, plausible_total: int
) -> float:
    """Add-half smoothed rate ratio, used only to order candidates.

    The unsmoothed ratio is unbounded whenever a signature misses the plausible
    rows entirely, which on a fine-grained signature space makes a single row
    outrank a signature seen eight times. Smoothing exists to break that tie in
    favour of evidence; it is an ordering device and is deliberately not
    reported as the measured ratio, which stays beside it with its raw counts.
    """
    if uncaught_total <= 0 or plausible_total <= 0:
        raise ValueError("Both groups need members")
    return ((uncaught + 0.5) / (uncaught_total + 1)) / ((plausible + 0.5) / (plausible_total + 1))


def rank_signatures(
    signatures: dict[str, dict[str, int]],
    totals: dict[str, int],
    *,
    min_support: int = MIN_SUPPORT,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Candidate obligations, and the long tail that cannot support one.

    Returns (ranked, tail). A signature below `min_support` keeps its counts but
    is not ranked: with 181 signatures over 344 rows most are singletons, and
    ranking them would be reading noise as a roadmap.
    """
    ranked: list[dict[str, Any]] = []
    tail: list[dict[str, Any]] = []
    for mark, counts in sorted(signatures.items()):
        seen = counts["uncaught_implausible"]
        if seen == 0:
            continue
        entry = {
            "signature": mark,
            **likelihood_ratio(
                seen,
                totals["uncaught_implausible"],
                counts["plausible"],
                totals["plausible"],
            ),
            "ranking_score": round(
                ranking_score(
                    seen,
                    totals["uncaught_implausible"],
                    counts["plausible"],
                    totals["plausible"],
                ),
                3,
            ),
        }
        (ranked if seen >= min_support else tail).append(entry)
    ranked.sort(key=lambda e: (-e["ranking_score"], e["signature"]))
    tail.sort(key=lambda e: (-e["fires_on_implausible"], e["signature"]))
    return ranked, tail


def mine(
    labelled: Path,
    *,
    limit: int | None = None,
    library: Any = None,
    contexts: Any = None,
) -> dict:
    data = labelled.read_bytes()
    blob = git_blob(data)
    if blob != PINNED_BLOB or len(data) != PINNED_BYTES:
        raise ValueError(
            f"{labelled} is not the pinned reference set: blob {blob} length {len(data)}"
        )
    partitions = {
        key: row["partition"] for key, row in json.loads(REFERENCES.read_text())["inputs"].items()
    }
    excluded = final_reference_identities()
    rows = list(csv.DictReader(data.decode("utf-8").splitlines()))
    if limit is not None:
        rows = rows[:limit]
    uncaught: list[dict[str, Any]] = []
    outcomes: Counter[str] = Counter()
    signatures: dict[str, dict[str, int]] = {}
    totals = {"uncaught_implausible": 0, "plausible": 0, "implausible": 0}
    errors: list[dict[str, Any]] = []
    for row in rows:
        label = str(row[LABEL_COLUMN]).strip()
        if label not in ("0", "1"):
            continue
        try:
            product, precursors = _split_reaction(row[INPUT_COLUMN])
            if partitions.get(digest(reaction_input(product, precursors))) != PARTITION:
                continue
            result = assess_reaction(
                product, precursors, library=library, contexts=contexts, excluded=excluded
            )
            mark = signature(product, precursors)
        except Exception as exc:
            errors.append({"reaction": row[INPUT_COLUMN], "error": f"{type(exc).__name__}: {exc}"})
            continue
        outcome = result["evidence_outcome"]
        outcomes[f"expert_{label}/{outcome}"] += 1
        bucket = signatures.setdefault(mark, {"uncaught_implausible": 0, "plausible": 0})
        if label == "1":
            totals["plausible"] += 1
            bucket["plausible"] += 1
            continue
        totals["implausible"] += 1
        if outcome not in UNCAUGHT:
            continue
        totals["uncaught_implausible"] += 1
        bucket["uncaught_implausible"] += 1
        uncaught.append(
            {
                "product": product,
                "precursors": sorted(precursors),
                "outcome": outcome,
                "signature": mark,
                "findings": sorted(
                    name
                    for name, entry in result["checks"].items()
                    if isinstance(entry, dict) and entry.get("status") in ("fail", "contradiction")
                ),
            }
        )

    ranked, tail = rank_signatures(signatures, totals)
    return {
        "labelled_set_blob": blob,
        "partition": PARTITION,
        "library_ref": library.manifest_ref if library is not None else None,
        "context_ref": contexts.manifest_ref if contexts is not None else None,
        "excluded_identities": len(excluded),
        "policy_version": POLICY["version"],
        "live_policy_hash": digest(POLICY),
        "totals": totals,
        "outcomes": dict(sorted(outcomes.items())),
        "input_errors": errors,
        "min_support": MIN_SUPPORT,
        "candidate_obligations": ranked,
        "unsupported_signatures": tail,
        "uncaught": sorted(uncaught, key=lambda e: (e["outcome"], e["product"])),
        "interpretation": (
            "Every row listed here is a proposal an expert called implausible that the "
            "engine could not object to. A ranked signature is a hypothesis about which "
            "obligation would pay, measured against a human label; it is not a rule, not "
            "a chemical claim, and not evidence that any listed reaction fails. The "
            "signature space is finer than the sample, so most signatures fall below "
            "min_support and are listed unranked: a single row is not a roadmap."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labelled", type=Path)
    parser.add_argument("--knowledge", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    with bound_knowledge(args.knowledge) as (library, contexts):
        report = mine(args.labelled, limit=args.limit, library=library, contexts=contexts)
    body = canonical_bytes(report)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(body)
        print(f"wrote {args.out} ({len(body)} bytes)")
    else:
        print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
