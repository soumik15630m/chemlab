"""Measure Valence's refuting rules against reported reactions.

Valence's promotion gate needs 748 consecutive clean expert-plausible samples
and the expert benchmark holds 406, so the gate can never be cleared on that
set however the rules improve. This measures the same quantity on a different
and much larger named set: reactions reported in patents, which is documented
chemistry a refuting rule must not contradict.

This is an additional instrument, not a replacement for the expert set. A
patent corpus carries publication bias and extraction error, so a refutation
found here needs reading before it is called a false refutation: the rule may
be right and the extracted row wrong. Every refutation is therefore recorded,
and the reported bound counts all of them, including ones later read as corpus
defects. A measurement that discounts its own inconvenient rows is not a
measurement.

Measurement only. Nothing here promotes a rule; promotion is a separate
recorded act and the owner's decision.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sqlite3
from collections.abc import Iterator
from typing import Any

from rdkit import RDLogger
from valence.l1_conservation.balance import check_deficit
from valence.l2_reactivity.structure import check_isolable
from valence.ruleset import (
    MAX_FALSE_REFUTATION,
    RULESET_VERSION,
    false_refutation_bound,
    required_clean_sample,
)

RDLogger.DisableLog("rdApp.*")

#: The rules that reach a ChemLab consumer. Both refute, so both are gated.
RULES = {
    "L1.balance.deficit": check_deficit,
    "L2.structure.isolable": check_isolable,
}

#: Enough refutations to read individually without turning the report into the
#: corpus. The counts are complete; only the examples are capped.
MAX_EXAMPLES = 25


Row = tuple[str, int, str, tuple[str, ...]]


def sample(db_path: pathlib.Path, stride: int, limit: int) -> Iterator[Row]:
    """A deterministic stride through the clean rows, so a rerun is the rerun."""
    if stride < 1:
        raise ValueError("The stride must be at least one")
    uri = f"file:{pathlib.Path(db_path).as_posix()}?mode=ro&immutable=1"
    con = sqlite3.connect(uri, uri=True)
    try:
        query = (
            "SELECT source, row_number, product, precursors FROM records "
            "WHERE error IS NULL AND rowid % ? = 0 LIMIT ?"
        )
        for source, row_number, product, precursors in con.execute(query, (stride, limit)):
            yield source, row_number, product, tuple(json.loads(precursors))
    finally:
        con.close()


def measure(db_path: pathlib.Path, stride: int = 331, limit: int = 5000) -> dict[str, Any]:
    counts = dict.fromkeys(RULES, 0)
    errors = dict.fromkeys(RULES, 0)
    examples: dict[str, list[dict[str, Any]]] = {name: [] for name in RULES}
    examined = 0

    for source, row_number, product, precursors in sample(db_path, stride, limit):
        # A row with no precursors claims no transformation, so a conservation
        # rule has nothing to source from and would record an error that says
        # nothing about the rule.
        if not precursors:
            continue
        examined += 1
        for name, check in RULES.items():
            try:
                verdicts = check(product, precursors)
            except Exception as exc:  # a crash is never a pass
                errors[name] += 1
                if len(examples[name]) < MAX_EXAMPLES:
                    examples[name].append(
                        {"kind": "error", "claim": f"{type(exc).__name__}: {exc}"}
                    )
                continue
            for verdict in verdicts:
                if verdict.kind != "refutation":
                    continue
                counts[name] += 1
                if len(examples[name]) < MAX_EXAMPLES:
                    examples[name].append(
                        {
                            "source": source,
                            "row": row_number,
                            "product": product,
                            "precursors": list(precursors),
                            "claim": verdict.claim,
                        }
                    )

    report: dict[str, Any] = {
        "ruleset_version": RULESET_VERSION,
        "reference_set": f"lowe reported reactions, every {stride}th clean row, first {limit}",
        "examined": examined,
        "ceiling": MAX_FALSE_REFUTATION,
        "clean_sample_needed": required_clean_sample(MAX_FALSE_REFUTATION),
        "rules": {},
    }
    for name in RULES:
        bound = false_refutation_bound(counts[name], examined) if examined else None
        report["rules"][name] = {
            "refutations": counts[name],
            "errors": errors[name],
            "examined": examined,
            "upper_bound_95": bound,
            "clears_ceiling": bound is not None and bound <= MAX_FALSE_REFUTATION,
            "examples": examples[name],
        }
    return report


def describe(report: dict[str, Any]) -> list[str]:
    lines = []
    for name, result in report["rules"].items():
        bound = result["upper_bound_95"]
        if bound is None:
            lines.append(f"{name}: nothing examined")
            continue
        verdict = "clears" if result["clears_ceiling"] else "over the ceiling"
        lines.append(
            f"{name}: {result['refutations']} refutations and {result['errors']} "
            f"errors in {result['examined']}; 95% upper bound {bound:.5f} {verdict}"
        )
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=pathlib.Path, help="reported-reaction SQLite library")
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("--stride", type=int, default=331)
    parser.add_argument("--limit", type=int, default=5000)
    args = parser.parse_args(argv)

    report = measure(args.library, stride=args.stride, limit=args.limit)
    for line in describe(report):
        print(line)
    if args.out:
        args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="ascii")
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
