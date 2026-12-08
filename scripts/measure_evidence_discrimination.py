"""Measure how well each evidence finding separates expert labels.

No check in this repository has a published discriminative power. A status is
not evidence until its likelihood ratio is known: a finding that fires equally
often on good and bad chemistry carries no information however confident it
sounds.

Two modes, because the data for them is not equally available.

`outcomes` works from a frozen metrics report and needs nothing else. It gives
the likelihood ratio of the existing outcome classes.

`checks` needs the expert-labelled reaction set, pinned by git blob and byte
count. It also lists the proposals an expert called implausible that the engine
nonetheless supported: those are the cases that say which obligation is missing.

That list is the design input for new rules, so it is restricted to the
development partition. Mining the final-reference partition would be tuning on
the frozen evaluation, and no rule may be designed against it.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any

from chemlab.evidence.chemical_checks import POLICY, assess_reaction
from chemlab.evidence.reaction_library import reaction_input
from chemlab.records import canonical_bytes, digest

#: From configs/chemical-evaluation/protocol.json. A labelled set that does not
#: match this is not the reference set and is refused.
PINNED_BLOB = "0db2fcb2979fa00d5e633fd876e29978e5c60653"
PINNED_BYTES = 90374
REFERENCES = Path("evaluation/reports/chemical-reference-2026-10-31/references.json")
LABEL_COLUMN = "expert_score"
INPUT_COLUMN = "reaction_smiles"
FORBIDDEN = ("expert_score", "chemcensor_score", "chemcensor_score_bin")


def git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def likelihood_ratio(
    fires_on_positive: int, positives: int, fires_on_negative: int, negatives: int
) -> dict[str, Any]:
    """Ratio of firing rates, with the rates kept visible beside it.

    A ratio alone hides sensitivity: a finding can be sharply discriminative and
    still fire on almost nothing, which is the situation the existing
    contradiction check is in.
    """
    if positives <= 0 or negatives <= 0:
        raise ValueError("Both label groups need members")
    positive_rate = fires_on_positive / positives
    negative_rate = fires_on_negative / negatives
    if negative_rate == 0.0:
        ratio: float | None = None
    else:
        ratio = positive_rate / negative_rate
    return {
        "fires_on_implausible": fires_on_positive,
        "implausible_total": positives,
        "implausible_rate": round(positive_rate, 4),
        "fires_on_plausible": fires_on_negative,
        "plausible_total": negatives,
        "plausible_rate": round(negative_rate, 4),
        "likelihood_ratio": None if ratio is None else round(ratio, 2),
        "likelihood_ratio_note": (
            "no plausible proposal triggered this finding, so the ratio is unbounded "
            "from this sample"
            if ratio is None
            else "implausible rate over plausible rate"
        ),
    }


def outcome_discrimination(metrics_path: Path) -> dict[str, Any]:
    """Likelihood ratios of the existing outcome classes, per split and pooled."""
    report = json.loads(metrics_path.read_text())
    metrics = report["metrics"]
    splits: dict[str, Any] = {}
    pooled: dict[str, dict[str, int]] = {"implausible": {}, "plausible": {}}
    for split, values in metrics.items():
        if not isinstance(values, dict) or "expert_0/inputs" not in values:
            continue
        implausible = values["expert_0/inputs"]
        plausible = values["expert_1/inputs"]
        entry: dict[str, Any] = {}
        for outcome in ("support", "contradiction", "unresolved"):
            on_implausible = values.get(f"expert_0/{outcome}", 0)
            on_plausible = values.get(f"expert_1/{outcome}", 0)
            entry[outcome] = likelihood_ratio(on_implausible, implausible, on_plausible, plausible)
            pooled["implausible"][outcome] = pooled["implausible"].get(outcome, 0) + on_implausible
            pooled["plausible"][outcome] = pooled["plausible"].get(outcome, 0) + on_plausible
        pooled["implausible"]["inputs"] = pooled["implausible"].get("inputs", 0) + implausible
        pooled["plausible"]["inputs"] = pooled["plausible"].get("inputs", 0) + plausible
        splits[split] = entry
    combined = {
        outcome: likelihood_ratio(
            pooled["implausible"][outcome],
            pooled["implausible"]["inputs"],
            pooled["plausible"][outcome],
            pooled["plausible"]["inputs"],
        )
        for outcome in ("support", "contradiction", "unresolved")
    }
    return {
        "source_metrics": str(metrics_path),
        "frozen_policy_sha256": report.get("frozen_policy_sha256"),
        "measured_policy_hash": report.get("policy_hash"),
        "live_policy_hash": digest(POLICY),
        "comparability": (
            "The measured policy hash is the instrument these counts came from. A "
            "different live hash means the engine has changed and new counts are not "
            "comparable with these"
        ),
        "by_split": splits,
        "pooled": combined,
        "limitation": report.get("limitation"),
    }


def _load_labelled(path: Path, *, require_pin: bool) -> list[dict[str, str]]:
    data = path.read_bytes()
    blob = git_blob(data)
    if require_pin and (blob != PINNED_BLOB or len(data) != PINNED_BYTES):
        raise ValueError(
            f"{path} is not the pinned reference set: blob {blob} length {len(data)}, "
            f"expected {PINNED_BLOB} length {PINNED_BYTES}"
        )
    rows = list(csv.DictReader(data.decode("utf-8").splitlines()))
    if not rows:
        raise ValueError("The labelled set is empty")
    missing = {INPUT_COLUMN, LABEL_COLUMN} - set(rows[0])
    if missing:
        raise ValueError(f"The labelled set lacks {sorted(missing)}")
    return rows


def _split_reaction(reaction: str) -> tuple[str, tuple[str, ...]]:
    left, _, right = reaction.partition(">>")
    if not left or not right:
        raise ValueError(f"Not a reaction: {reaction!r}")
    return right, tuple(part for part in left.split(".") if part)


def load_partitions(path: Path = REFERENCES) -> dict[str, str]:
    """Reaction identity key to evaluation partition, from the frozen report."""
    data = json.loads(path.read_text())
    return {key: row["partition"] for key, row in data["inputs"].items()}


def final_reference_identities(path: Path = REFERENCES) -> frozenset[str]:
    """Identity keys the protocol forbids as operational precedent evidence."""
    data = json.loads(path.read_text())
    return frozenset(
        key for key, row in data["inputs"].items() if row["partition"] == "final_reference"
    )


@contextmanager
def bound_knowledge(path: Path | None) -> Iterator[tuple[Any, Any]]:
    """Open the configured libraries once, as one evidence snapshot each.

    A session verifies the database hash on entry, which is why it is opened
    around the whole scoring batch: per-row sessions would re-hash gigabytes
    for every reaction and change nothing about what is checked.
    """
    if path is None:
        yield None, None
        return
    from chemlab.evidence.chemical_service import KnowledgeConfig, load_knowledge

    library, contexts = load_knowledge(KnowledgeConfig.model_validate_json(path.read_bytes()))
    with ExitStack() as stack:
        yield (
            stack.enter_context(library.session()) if library is not None else None,
            stack.enter_context(contexts.session()) if contexts is not None else None,
        )


def check_discrimination(
    path: Path,
    *,
    require_pin: bool = True,
    limit: int | None = None,
    partition: str = "development",
    partitions: dict[str, str] | None = None,
    library: Any = None,
    contexts: Any = None,
) -> dict[str, Any]:
    """Per-check likelihood ratios, plus the cases the engine failed to catch.

    The checker never sees a label: inputs are split from the reaction and the
    label is only joined afterwards, when counting.
    """
    if partition not in ("development", "final_reference", "all"):
        raise ValueError("Partition must be development, final_reference or all")
    if partitions is None and partition != "all":
        partitions = load_partitions()
    # The protocol forbids answering any query from a final-reference row.
    excluded = final_reference_identities()
    rows = _load_labelled(path, require_pin=require_pin)
    if limit is not None:
        rows = rows[:limit]
    fires: dict[str, dict[str, int]] = {}
    totals = {"0": 0, "1": 0}
    missed: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    skipped: Counter[str] = Counter()
    for row in rows:
        label = str(row[LABEL_COLUMN]).strip()
        if label not in totals:
            continue
        try:
            product, precursors = _split_reaction(row[INPUT_COLUMN])
            if partitions is not None:
                where = partitions.get(digest(reaction_input(product, precursors)))
                if where is None:
                    skipped["identity_absent_from_the_frozen_reference"] += 1
                    continue
                if where != partition:
                    skipped["outside_the_requested_partition"] += 1
                    continue
            # Only molecular inputs reach the checker.
            result = assess_reaction(
                product,
                precursors,
                library=library,
                contexts=contexts,
                excluded=excluded,
            )
        except Exception as exc:
            errors.append({"reaction": row[INPUT_COLUMN], "error": f"{type(exc).__name__}: {exc}"})
            continue
        totals[label] += 1
        findings = {
            name: entry
            for name, entry in result["checks"].items()
            if isinstance(entry, dict) and entry.get("status") in ("fail", "contradiction")
        }
        for name in findings:
            fires.setdefault(name, {"0": 0, "1": 0})[label] += 1
        outcome = result["evidence_outcome"]
        fires.setdefault(f"outcome:{outcome}", {"0": 0, "1": 0})[label] += 1
        if label == "0" and outcome == "support":
            missed.append(
                {
                    "product": product,
                    "precursors": list(precursors),
                    "outcome": outcome,
                    "findings": sorted(findings),
                    "question": "which obligation would have caught this",
                }
            )
    # A truncated or one-sided sample is a legitimate run; it just cannot carry a
    # ratio. Report the counts and say so rather than failing the measurement.
    both_labels = totals["0"] > 0 and totals["1"] > 0
    ranked = {
        name: (
            likelihood_ratio(counts["0"], totals["0"], counts["1"], totals["1"])
            if both_labels
            else {
                "fires_on_implausible": counts["0"],
                "implausible_total": totals["0"],
                "fires_on_plausible": counts["1"],
                "plausible_total": totals["1"],
                "likelihood_ratio": None,
                "likelihood_ratio_note": (
                    "only one expert label is present in this sample, so no ratio is computable"
                ),
            }
        )
        for name, counts in sorted(fires.items())
    }
    return {
        "labelled_set": str(path),
        "labelled_set_blob": git_blob(path.read_bytes()),
        "pinned": require_pin,
        "partition": partition,
        "partition_source": str(REFERENCES) if partitions is not None else None,
        "library_ref": library.manifest_ref if library is not None else None,
        "context_ref": contexts.manifest_ref if contexts is not None else None,
        "excluded_identities": len(excluded),
        "exclusion": "final_reference identities are never used as precedent evidence",
        "skipped": dict(skipped),
        "policy_version": POLICY["version"],
        "live_policy_hash": digest(POLICY),
        "scored": totals,
        "input_errors": errors,
        "by_check": ranked,
        "supported_but_expert_implausible": missed if partition == "development" else [],
        "mining_note": (
            "Listed for the development partition only. Designing a rule against the "
            "final-reference partition would be tuning on the frozen evaluation"
        ),
        "interpretation": (
            "A likelihood ratio above one means the finding is more common on "
            "expert-implausible proposals. These are expert judgements, not measured "
            "experimental outcomes, so a ratio here is discriminative power against a "
            "human label and never evidence of chemical truth."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    outcomes = sub.add_parser("outcomes", help="likelihood ratios from a frozen metrics report")
    outcomes.add_argument("metrics", type=Path)
    outcomes.add_argument("--out", type=Path)
    checks = sub.add_parser("checks", help="per-check ratios from the labelled reference set")
    checks.add_argument("labelled", type=Path)
    checks.add_argument("--out", type=Path)
    checks.add_argument("--limit", type=int)
    checks.add_argument(
        "--knowledge",
        type=Path,
        help="KnowledgeConfig JSON binding the reported-reaction and context libraries",
    )
    checks.add_argument(
        "--partition",
        choices=("development", "final_reference", "all"),
        default="development",
        help="evaluation partition to score; outside development the mining list is withheld",
    )
    checks.add_argument(
        "--allow-unpinned",
        action="store_true",
        help="score a set that is not the pinned reference set; the report records this",
    )
    args = parser.parse_args(argv)

    if args.mode == "outcomes":
        report = outcome_discrimination(args.metrics)
    else:
        with bound_knowledge(args.knowledge) as (library, contexts):
            report = check_discrimination(
                args.labelled,
                require_pin=not args.allow_unpinned,
                limit=args.limit,
                partition=args.partition,
                library=library,
                contexts=contexts,
            )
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
