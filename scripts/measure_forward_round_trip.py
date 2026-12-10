"""Does the forward model refuse reactions an expert calls plausible?

`RunConfig.forward_profile = "round-trip-required"` makes the forward check
mandatory, so a step the project's own forward model cannot reproduce is
rejected. That profile is opt-in until this measurement exists, because a
required round trip is only an improvement if it refuses bad chemistry more
often than good.

The number that decides it is the false-failure rate on expert-plausible
proposals, read through the same upper confidence bound Valence uses for rule
promotion: an observed rate of zero on a few hundred samples is not a rate
below the ceiling, and neither is a low one.

Parameters are declared here before the run and recorded in the report: the
top-k is the checkpoint's own beam size, the device and dtype come from the
registered manifest, and only the development partition is scored.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from valence.ruleset import MAX_FALSE_REFUTATION, false_refutation_bound, required_clean_sample

from chemlab.adapters.models import ModelService
from chemlab.adapters.sdk import content_hash
from chemlab.chemistry import require_molecule
from chemlab.evidence.checks import forward_check
from chemlab.evidence.reaction_library import reaction_input
from chemlab.records import Candidate, ModelManifest, canonical_bytes, digest
from chemlab.registry import Registry
from chemlab.store import Store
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

#: The checkpoint's own beam size. Declared before the run, not tuned after it.
TOP_K = 10
PARTITION = "development"


def gate(fails_on_plausible: int, sample: int) -> dict[str, Any]:
    """The promotion decision, read through the upper bound rather than the rate."""
    bound = false_refutation_bound(fails_on_plausible, sample) if sample else None
    return {
        "fails_on_plausible": fails_on_plausible,
        "sample": sample,
        "observed_rate": round(fails_on_plausible / sample, 5) if sample else None,
        "upper_bound_95": None if bound is None else round(bound, 5),
        "ceiling": MAX_FALSE_REFUTATION,
        "required_clean_sample": required_clean_sample(MAX_FALSE_REFUTATION),
        "clears_the_ceiling": bool(bound is not None and bound <= MAX_FALSE_REFUTATION),
    }


def register_forward_model(store: Store, models: Path) -> str:
    """Register the official forward checkpoint exactly as `setup-pretrained` does."""
    checkpoint = (models / "checker").resolve()
    tokenizer = checkpoint / "vocab.txt"
    source = json.loads((models / "checker-source.json").read_text(encoding="utf-8"))
    if source["license"]["name"] != "MIT":
        raise ValueError("Checkpoint license changed; inspect before proceeding")
    manifest = ModelManifest(
        name=source["title"],
        kind="forward",
        backend="syntheseus",
        checkpoint=str(checkpoint),
        checkpoint_hash=content_hash(checkpoint),
        training_provenance="Pistachio; overlap with evaluation not yet audited",
        license=source["license"]["name"],
        score_semantics="probability",
        score_direction="higher",
        model_class="retrochimera:ForwardChimeraDeNovoModel",
        architecture_id="R-SMILES-2",
        representation="smiles",
        tokenizer_path=str(tokenizer),
        tokenizer_hash=content_hash(tokenizer),
        determinism="seeded",
        inference_seed=0,
        device="cpu",
        dtype="float32",
        decoding={
            "beam_size": 10,
            "augmentation_size": 1,
            "max_generated_seq_len": 512,
            "probability_from_score_temperature": 3.0,
            "filter_duplicate_augmentations": True,
        },
    )
    return Registry(store).register_model("checker-v1", manifest)


def measure(
    labelled: Path,
    *,
    store_root: Path,
    models: Path,
    k: int = TOP_K,
    limit: int | None = None,
) -> dict[str, Any]:
    data = labelled.read_bytes()
    blob = git_blob(data)
    if blob != PINNED_BLOB or len(data) != PINNED_BYTES:
        raise ValueError(
            f"{labelled} is not the pinned reference set: blob {blob} length {len(data)}"
        )
    partitions = {
        key: row["partition"] for key, row in json.loads(REFERENCES.read_text())["inputs"].items()
    }
    store = Store(store_root)
    forward_ref = register_forward_model(store, models)
    service = ModelService(store, forward_ref)
    manifest = service.manifest

    rows = list(csv.DictReader(data.decode("utf-8").splitlines()))
    if limit is not None:
        rows = rows[:limit]
    by_label: dict[str, Counter[str]] = {"0": Counter(), "1": Counter()}
    reasons: dict[str, Counter[str]] = {"0": Counter(), "1": Counter()}
    errors: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    for row in rows:
        label = str(row[LABEL_COLUMN]).strip()
        if label not in by_label:
            continue
        try:
            product, precursors = _split_reaction(row[INPUT_COLUMN])
            if partitions.get(digest(reaction_input(product, precursors))) != PARTITION:
                continue
            candidate = Candidate(
                index=0,
                product=require_molecule(product),
                precursors=tuple(require_molecule(s) for s in precursors),
                score=1.0,
                cost=0.0,
            )
        except Exception as exc:
            errors.append({"reaction": row[INPUT_COLUMN], "error": f"{type(exc).__name__}: {exc}"})
            continue
        check = forward_check(service, candidate, k, mandatory=True)
        by_label[label][check.status] += 1
        reasons[label][check.reason] += 1
        if label == "1" and check.status == "fail":
            # The cost of the profile: good chemistry the model will not reproduce.
            refused.append(
                {
                    "product": candidate.product.canonical_smiles,
                    "precursors": [m.canonical_smiles for m in candidate.precursors],
                    "reason": check.reason,
                }
            )

    plausible = sum(by_label["1"].values())
    implausible = sum(by_label["0"].values())
    fails_on_plausible = by_label["1"]["fail"]
    report: dict[str, Any] = {
        "labelled_set_blob": blob,
        "partition": PARTITION,
        "top_k": k,
        "forward_manifest_ref": forward_ref,
        "checkpoint_hash": manifest.checkpoint_hash,
        "tokenizer_hash": manifest.tokenizer_hash,
        "decoding": manifest.decoding,
        "device": manifest.device,
        "dtype": manifest.dtype,
        "inference_seed": manifest.inference_seed,
        "scored": {"expert_implausible": implausible, "expert_plausible": plausible},
        "status_counts": {label: dict(counts) for label, counts in by_label.items()},
        "reason_counts": {label: dict(counts) for label, counts in reasons.items()},
        "input_errors": errors,
        "cache_hits": service.cache_hits,
        "inference_executions": implausible + plausible - service.cache_hits,
        "gate": gate(fails_on_plausible, plausible),
        "refused_plausible": sorted(refused, key=lambda e: e["product"]),
        "limitations": (
            "Expert labels are judgements, not experimental outcomes. A forward "
            "prediction is evidence about the model, not about the reaction: a refusal "
            "here means this checkpoint did not reproduce the product in its top k, "
            "under no stated conditions, and nothing more."
        ),
    }
    if implausible and plausible:
        report["discrimination"] = likelihood_ratio(
            by_label["0"]["fail"], implausible, fails_on_plausible, plausible
        )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labelled", type=Path)
    parser.add_argument("--models", type=Path, default=Path("models"))
    parser.add_argument("--store", type=Path, default=Path("var/forward-store"))
    parser.add_argument("--k", type=int, default=TOP_K)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    report = measure(
        args.labelled,
        store_root=args.store,
        models=args.models,
        k=args.k,
        limit=args.limit,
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
