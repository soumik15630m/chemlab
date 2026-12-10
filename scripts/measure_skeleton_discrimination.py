"""Is skeleton provenance worth anything, measured rather than assumed.

Valence's skeleton rule reports which product bonds no listed precursor
accounts for. It emits an estimate and refutes nothing, which is correct: bond
formation is what a reaction does. The open question is whether the numbers
separate chemistry an expert calls plausible from chemistry they do not, which
decides whether a caller should rank on them.

One predicate is declared here before the run: `atoms_unsourced > 0`, meaning
the product contains heavy atoms that no listed precursor can account for at
all. The threshold is not tuned - it is the qualitative statement, and zero is
the only non-arbitrary cut. Unlisted reagents mean a genuine step can trip it,
so a rate on plausible chemistry is expected to be non-zero and is reported.

This measures; it proposes nothing. A rule whose scope or threshold came from
this partition would be fitted to it, and the frozen partition is neither
scored nor read here.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

from valence.l1_conservation.skeleton import MCS_SETTINGS, coverage

from chemlab.evidence.reaction_library import reaction_input
from chemlab.records import canonical_bytes, digest
from scripts.measure_evidence_discrimination import (
    INPUT_COLUMN,
    LABEL_COLUMN,
    PINNED_BLOB,
    PINNED_BYTES,
    REFERENCES,
    _split_reaction,
    git_blob,
    likelihood_ratio,
)

PARTITION = "development"

#: Declared before the run. Zero is the only cut that is not a tuned number.
PREDICATE = "atoms_unsourced > 0"


def observations(product: str, precursors: tuple[str, ...]) -> dict[str, Any]:
    """The per-step numbers, or the reason the search could not decide."""
    found = coverage(product, precursors)
    if found["status"] != "decided":
        return {"decided": False, "reason": found["reason"]}
    return {
        "decided": True,
        "formed_bonds": len(found["formed_bonds"]),
        "new_rings": found["new_rings"],
        "atoms_unsourced": len(found["atoms_unsourced"]),
        "non_contributing": len(found["non_contributing"]),
        "coverage_fraction": round(found["atoms_sourced"] / found["product_atoms"], 4)
        if found["product_atoms"]
        else None,
    }


def _distribution(values: list[int]) -> dict[str, Any]:
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "mean": round(statistics.fmean(values), 3),
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
    }


def summarize(rows: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    """Per-label distributions and the declared predicate's likelihood ratio.

    Kept pure so the arithmetic is testable without RDKit: an undecided row is
    never counted as though the predicate were false.
    """
    by_label: dict[str, list[dict[str, Any]]] = {"0": [], "1": []}
    undecided: dict[str, Counter[str]] = {"0": Counter(), "1": Counter()}
    for label, entry in rows:
        if label not in by_label:
            continue
        if entry["decided"]:
            by_label[label].append(entry)
        else:
            undecided[label][entry["reason"]] += 1

    report: dict[str, Any] = {
        "predicate": PREDICATE,
        "settings": MCS_SETTINGS,
        "decided": {label: len(entries) for label, entries in by_label.items()},
        "undecided": {label: dict(counts) for label, counts in undecided.items()},
        "distributions": {},
        "predicate_counts": {},
    }
    for label, entries in by_label.items():
        report["distributions"][label] = {
            field: _distribution([e[field] for e in entries])
            for field in ("formed_bonds", "new_rings", "atoms_unsourced", "non_contributing")
        }
        report["predicate_counts"][label] = sum(1 for e in entries if e["atoms_unsourced"] > 0)

    fires_0 = report["predicate_counts"]["0"]
    fires_1 = report["predicate_counts"]["1"]
    total_0 = len(by_label["0"])
    total_1 = len(by_label["1"])
    if total_0 and total_1:
        report["discrimination"] = likelihood_ratio(fires_0, total_0, fires_1, total_1)
    report["interpretation"] = (
        "A likelihood ratio here is discriminative power against a human label, "
        "never evidence of chemical truth. The predicate is an observation: an "
        "unlisted reagent can supply an atom the listed precursors do not, so a "
        "non-zero rate on expert-plausible chemistry is expected. No rule is "
        "proposed from these numbers; one thresholded on this partition would be "
        "fitted to it."
    )
    return report


def measure(labelled: Path, *, limit: int | None = None) -> dict[str, Any]:
    data = labelled.read_bytes()
    blob = git_blob(data)
    if blob != PINNED_BLOB or len(data) != PINNED_BYTES:
        raise ValueError(
            f"{labelled} is not the pinned reference set: blob {blob} length {len(data)}"
        )
    partitions = {
        key: row["partition"] for key, row in json.loads(REFERENCES.read_text())["inputs"].items()
    }
    rows = list(csv.DictReader(data.decode("utf-8").splitlines()))
    if limit is not None:
        rows = rows[:limit]

    scored: list[tuple[str, dict[str, Any]]] = []
    errors: list[dict[str, Any]] = []
    skipped = 0
    for row in rows:
        label = str(row[LABEL_COLUMN]).strip()
        if label not in ("0", "1"):
            continue
        try:
            product, precursors = _split_reaction(row[INPUT_COLUMN])
            if partitions.get(digest(reaction_input(product, precursors))) != PARTITION:
                skipped += 1
                continue
            scored.append((label, observations(product, tuple(precursors))))
        except Exception as exc:
            errors.append({"reaction": row[INPUT_COLUMN], "error": f"{type(exc).__name__}: {exc}"})

    report = summarize(scored)
    report.update(
        {
            "labelled_set_blob": blob,
            "partition": PARTITION,
            "rows_outside_partition": skipped,
            "input_errors": errors,
        }
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labelled", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    report = measure(args.labelled, limit=args.limit)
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
