"""Plan a list of targets end to end and report how many were regenerated.

A target is "regenerated" when the planner returns at least one route whose
root is the requested target, whose every terminal is in the pinned stock, and
which the verifier reconstructs independently: `structural_status == "verified"`.
Nothing weaker counts. A candidate route the verifier rejected is not a result,
and a budget that ran out is not a statement about the molecule.

Targets come from the pinned labelled set: the expert-plausible products that
are not already in the stock snapshot, so a solved target means a route was
built rather than looked up. Stocked targets are availability, not synthesis,
and are excluded before the run rather than counted as successes.

The checkpoints are trained on Pistachio with unaudited overlap against this
set, so a solve rate here is a capability measurement and not a generalisation
claim. That limitation is recorded in the report rather than argued away.

A batch is long enough that it will be interrupted, so every finished target is
appended to a journal before the next one starts. A resumed run reuses a
journalled record only when the journal's header binds the same labelled set,
stock, manifests and budgets; otherwise it refuses, because a record produced
under a different checkpoint or budget is a different measurement.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

from chemlab.application import Application
from chemlab.chemistry import require_molecule
from chemlab.evidence.checks import load_stock
from chemlab.records import RunConfig, canonical_bytes
from chemlab.store import Store
from chemlab.verification.verifier import verification_policy
from scripts.measure_evidence_discrimination import (
    INPUT_COLUMN,
    LABEL_COLUMN,
    PINNED_BLOB,
    PINNED_BYTES,
    git_blob,
)

#: A route counts only if the verifier reconstructed it.
SOLVED = "verified"

#: First line of a journal; a file without it is not a journal.
JOURNAL_KIND = "plan-batch-journal"

#: Bumped whenever a record gains or loses a field. An older journal is refused
#: rather than merged: summing a counter half the rows never carried would
#: under-report it silently.
JOURNAL_VERSION = 2


def targets(labelled: Path, stock: frozenset[str], *, allow_unpinned: bool = False) -> list[str]:
    """Expert-plausible products of the pinned set that are not already stocked."""
    data = labelled.read_bytes()
    blob = git_blob(data)
    if not allow_unpinned and (blob != PINNED_BLOB or len(data) != PINNED_BYTES):
        raise ValueError(
            f"{labelled} is not the pinned reference set: blob {blob} length {len(data)}"
        )
    import csv

    found: set[str] = set()
    for row in csv.DictReader(data.decode("utf-8").splitlines()):
        if str(row[LABEL_COLUMN]).strip() != "1":
            continue
        product = str(row[INPUT_COLUMN]).split(">>")[-1].strip()
        result = require_molecule(product)
        if result.canonical_smiles in stock:
            continue
        found.add(result.canonical_smiles)
    return sorted(found)


def restrict(chosen: list[str], only: frozenset[str]) -> list[str]:
    """`chosen` narrowed to `only`, refusing anything `only` asks for and is not there.

    A restriction filters the pinned target list; it is never a second source
    of targets. Silently dropping a name would shrink the denominator without
    saying so, which is the one thing a solve rate cannot survive.
    """
    missing = sorted(only - set(chosen))
    if missing:
        raise ValueError(
            "requested targets are not expert-plausible unstocked products of the "
            f"pinned set: {missing}"
        )
    return [target for target in chosen if target in only]


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Solve rate and why the rest did not solve.

    Kept pure so the arithmetic is testable without a model: the denominator is
    every attempted target, and an error is never folded into "unsolved by
    chemistry".
    """
    attempted = len(records)
    solved = [r for r in records if r["solved"]]
    states = Counter(r["state"] for r in records)
    termination = Counter(r.get("termination_reason") or "none" for r in records)
    verified_routes = sum(r.get("verified_routes") or 0 for r in records)
    candidate_routes = sum(r.get("candidate_routes") or 0 for r in records)
    return {
        "targets_attempted": attempted,
        "targets_solved": len(solved),
        "solve_rate": round(len(solved) / attempted, 4) if attempted else None,
        "run_states": dict(states),
        "termination_reasons": dict(termination),
        "verified_routes_total": verified_routes,
        "candidate_routes_total": candidate_routes,
        "logical_expansions_total": sum(r.get("logical_expansions") or 0 for r in records),
        "unsupported_expansions_total": sum(r.get("unsupported_expansions") or 0 for r in records),
        "targets_with_a_declined_expansion": sum(
            1 for r in records if (r.get("unsupported_expansions") or 0) > 0
        ),
        "declined_molecules": sorted(
            {m for r in records for m in (r.get("unsupported_molecules") or ())}
        ),
        "forward_inferences_total": sum(r.get("forward_inferences") or 0 for r in records),
        "cache_hits_total": sum(r.get("cache_hits") or 0 for r in records),
        "seconds_total": round(sum(r.get("seconds") or 0.0 for r in records), 1),
    }


def binding(labelled: Path, config: RunConfig, stock_size: int) -> dict[str, Any]:
    """Everything a record is a measurement of; nothing that varies within a run."""
    return {
        "labelled_set_blob": git_blob(labelled.read_bytes()),
        "stock_ref": config.stock_ref,
        "stock_size": stock_size,
        "backward_manifest_ref": config.backward_manifest,
        "forward_manifest_ref": config.forward_manifest,
        # What "verified" means here. A verifier whose meaning moved carries a
        # new label, so a journalled record from before the move is refused
        # rather than counted beside records from after it.
        "verification_policy": verification_policy(config.forward_profile),
        "budget": {
            "prediction_count": config.prediction_count,
            "forward_k": config.forward_k,
            "logical_expansion_limit": config.logical_expansion_limit,
            "route_limit": config.route_limit,
            "max_depth": config.max_depth,
            "seed": config.seed,
        },
    }


def resume(journal: Path, bound: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Journalled records for this exact binding, keyed by target.

    A journal written under other checkpoints, stock or budgets is refused
    rather than merged: the resulting solve rate would belong to no single
    configuration.
    """
    if not journal.exists():
        return {}
    rows = [
        json.loads(line)
        for line in journal.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not rows or rows[0].get("kind") != JOURNAL_KIND:
        raise ValueError(f"{journal} is not a {JOURNAL_KIND}")
    if rows[0].get("version") != JOURNAL_VERSION:
        raise ValueError(
            f"{journal} holds version {rows[0].get('version')} records, not "
            f"{JOURNAL_VERSION}; the record shape changed since it was written"
        )
    if canonical_bytes(rows[0].get("binding")) != canonical_bytes(bound):
        raise ValueError(
            f"{journal} was written for a different configuration; a record cannot "
            "be reused across a changed labelled set, stock, manifest or budget"
        )
    return {row["target"]: row for row in rows[1:]}


def _record(app: Application, target: str, config: RunConfig) -> dict[str, Any]:
    started = time.monotonic()

    def failed(run_id: str | None, exc: BaseException) -> dict[str, Any]:
        # A crash is a recorded outcome, never a silent zero, and never the end
        # of the batch: one target the engine cannot take is not the others.
        return {
            "target": target,
            "run_id": run_id,
            "state": "error",
            "error": f"{type(exc).__name__}: {exc}",
            "solved": False,
            "seconds": round(time.monotonic() - started, 2),
        }

    try:
        run_id = app.prepare(target, config)
    except Exception as exc:
        return failed(None, exc)
    try:
        app.execute(run_id)
    except Exception as exc:
        return failed(run_id, exc)
    row = app.run(run_id)
    entry: dict[str, Any] = {
        "target": target,
        "run_id": run_id,
        "state": row["state"],
        "error": row["error"],
        "solved": False,
        "seconds": round(time.monotonic() - started, 2),
    }
    if row["state"] != "complete":
        return entry
    # The bundle is a published directory, not a store artifact: `run` reads and
    # validates it, so a tampered or incomplete bundle cannot be counted here.
    bundle = row["result"]
    manifest = bundle["objects"][bundle["run_ref"]]["payload"]
    search = manifest["search"]
    counts = manifest.get("counts") or {}
    entry.update(
        {
            "bundle_path": row["bundle"],
            "candidate_routes": search.get("candidate_routes_found", 0),
            "verified_routes": counts.get(SOLVED, 0),
            "route_statuses": counts,
            "termination_reason": search.get("termination_reason"),
            "logical_expansions": search.get("logical_expansions", 0),
            # Declined expansions are why a route may be missing; without them
            # an absent route reads as absent chemistry.
            "unsupported_expansions": search.get("unsupported_expansions", 0),
            "unsupported_molecules": search.get("unsupported_molecules", []),
            # Which limit actually bound. A target can exhaust the expansion
            # budget entirely on branches the depth cap had already cut, and
            # budget_exhausted alone would send the next run after more budget.
            "depth_limited_expansions": search.get("depth_limited_expansions", 0),
            "depth_limited_molecules": search.get("depth_limited_molecules", []),
            # Logical expansions are the primary budget; the bundle records
            # actual inference counts for the forward model only.
            "forward_inferences": (manifest.get("forward_statistics") or {}).get(
                "actual_inferences", 0
            ),
            "cache_hits": (manifest.get("forward_statistics") or {}).get("cache_hits", 0),
            "solved": counts.get(SOLVED, 0) > 0,
        }
    )
    return entry


def run_batch(
    labelled: Path,
    *,
    store_root: Path,
    config_file: Path,
    limit: int | None = None,
    allow_unpinned: bool = False,
    journal: Path | None = None,
    only: frozenset[str] | None = None,
) -> dict[str, Any]:
    store = Store(store_root)
    config = RunConfig.model_validate(json.loads(config_file.read_text(encoding="utf-8")))
    stock = frozenset(load_stock(store, config.stock_ref).identities)
    chosen = targets(labelled, stock, allow_unpinned=allow_unpinned)
    if limit is not None:
        chosen = chosen[:limit]
    if only is not None:
        chosen = restrict(chosen, only)
    bound = binding(labelled, config, len(stock))
    done = resume(journal, bound) if journal is not None else {}
    if journal is not None and not journal.exists():
        journal.parent.mkdir(parents=True, exist_ok=True)
        header = {"kind": JOURNAL_KIND, "version": JOURNAL_VERSION, "binding": bound}
        journal.write_text(json.dumps(header, sort_keys=True) + "\n", encoding="utf-8")
    app = Application(store)
    records: list[dict[str, Any]] = []
    for index, target in enumerate(chosen, 1):
        if target in done:
            records.append(done[target])
            print(f">>> [{index}/{len(chosen)}] journalled {target}", flush=True)
            continue
        entry = _record(app, target, config)
        records.append(entry)
        if journal is not None:
            # Append before the next target starts: an interrupted batch keeps
            # every target it actually finished.
            with journal.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, sort_keys=True) + "\n")
        outcome = "solved" if entry["solved"] else entry["state"]
        print(f">>> [{index}/{len(chosen)}] {outcome} {entry['seconds']}s {target}", flush=True)
    return {
        **bound,
        "restricted_to": sorted(only) if only is not None else None,
        "solved_criterion": (
            "at least one route with structural_status 'verified': the verifier "
            "rebuilt the route, confirmed the requested root and matched every "
            "terminal against the pinned stock snapshot"
        ),
        "limitations": (
            "The generator and checker are trained on Pistachio with unaudited "
            "overlap against this labelled set, so this is a capability "
            "measurement and not a generalisation claim. A verified route is "
            "structurally sound; it is not evidence that the chemistry works."
        ),
        "summary": summarize(records),
        "runs": records,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labelled", type=Path)
    parser.add_argument("--store", type=Path, default=Path("var/plan-store"))
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--allow-unpinned", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--journal",
        type=Path,
        help="append each finished target here and reuse it on a resumed run",
    )
    parser.add_argument(
        "--only",
        type=Path,
        help="restrict the batch to the canonical targets listed in this file",
    )
    args = parser.parse_args(argv)
    report = run_batch(
        args.labelled,
        store_root=args.store,
        config_file=args.config,
        limit=args.limit,
        allow_unpinned=args.allow_unpinned,
        journal=args.journal,
        only=(
            frozenset(
                line.strip()
                for line in args.only.read_text(encoding="utf-8").splitlines()
                if line.strip()
            )
            if args.only
            else None
        ),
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
