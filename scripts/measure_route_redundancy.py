"""Measure how much of a published route list is the same chemistry respelled.

Diagnostic only. identity-v1 is unchanged and nothing here is proposed as an
identity policy: tautomer canonicalization is used as a measuring instrument to
count how many published slots carry a transformation already published under a
different spelling.

Three levels, deliberately separated because they mean different things:

  L0  published identity, exactly what the engine counted.
  L1  tautomer-merged: every molecule replaced by its RDKit canonical tautomer.
      Two routes collapsing here are the same reaction written twice.
  L2  plan-level: only the step products (intermediates and target) are
      compared, tautomer-merged. Routes collapsing at L2 but not L1 are the
      same synthetic plan reached with a different reagent. That is real
      diversity, not duplication, and is reported apart from it.

A molecule whose canonical tautomer cannot be computed is kept under its own
published spelling, never merged, and counted.
"""

from __future__ import annotations

import argparse
import json
import pathlib
from typing import Any

from rdkit import Chem, RDLogger
from rdkit.Chem.MolStandardize import rdMolStandardize

from chemlab.reporting.bundles import read_bundle

RDLogger.DisableLog("rdApp.*")

_ENUMERATOR = rdMolStandardize.TautomerEnumerator()
_CACHE: dict[str, str] = {}
UNCANONICAL: set[str] = set()

# Tautomers of 3-methyl-1H-pyrazol-5(4H)-one, as the planner spelled them.
MERGE_CONTROL = ("CC1=NNC(=O)C1", "Cc1cc(O)[nH]n1", "Cc1cc(O)n[nH]1")
# Distinct compounds that must survive as distinct.
SPLIT_CONTROL = (
    ("CCOC(=O)CC(C)=O", "COC(=O)CC(C)=O"),
    ("CCOC(=O)CC(C)=O", "CC(=O)CC(=O)OC(C)(C)C"),
    ("O=Cc1ccccc1", "N#CCC#N"),
    ("Cc1cc(O)[nH]n1", "Cc1ccn[nH]1"),
)


def canonical_tautomer(smiles: str) -> str:
    if smiles in _CACHE:
        return _CACHE[smiles]
    try:
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            raise ValueError("unparsable")
        value = Chem.MolToSmiles(_ENUMERATOR.Canonicalize(mol))
    except Exception:
        UNCANONICAL.add(smiles)
        value = f"UNCANONICALIZED:{smiles}"
    _CACHE[smiles] = value
    return value


def controls() -> list[str]:
    failures = []
    merged = {canonical_tautomer(s) for s in MERGE_CONTROL}
    if len(merged) != 1:
        failures.append(f"tautomer control did not merge: {sorted(merged)}")
    for left, right in SPLIT_CONTROL:
        if canonical_tautomer(left) == canonical_tautomer(right):
            failures.append(f"distinct compounds merged: {left} / {right}")
    return failures


def signatures(route: dict[str, Any], molecules: dict[str, str]) -> tuple[tuple, tuple, tuple]:
    published, merged, plan = [], [], []
    for step in route["steps"]:
        precursors = tuple(sorted(molecules[p] for p in step["precursor_ids"]))
        product = molecules[step["product_id"]]
        published.append((precursors, product))
        merged.append(
            (
                tuple(sorted(canonical_tautomer(p) for p in precursors)),
                canonical_tautomer(product),
            )
        )
        plan.append(canonical_tautomer(product))
    return (
        tuple(sorted(published)),
        tuple(sorted(merged)),
        tuple(sorted(plan)),
    )


def measure(label: str, bundle_path: str) -> dict[str, Any]:
    bundle = read_bundle(bundle_path)
    published, merged = [], []
    steps_of: dict[tuple, int] = {}
    plan_of: dict[tuple, tuple] = {}
    for items in bundle["groups"].values():
        for item in items:
            route = bundle["objects"][item["route_ref"]]["payload"]
            molecules = {m["id"]: m["molecule"]["canonical_smiles"] for m in route["molecules"]}
            a, b, c = signatures(route, molecules)
            published.append(a)
            merged.append(b)
            steps_of[b] = len(route["steps"])
            plan_of[b] = c

    # A single-step route's product multiset is just the target, so every
    # one-step disconnection would collapse into one "plan". Those are genuinely
    # different disconnections, so they are excluded from the variant count and
    # reported on their own.
    groups: dict[tuple, list[tuple]] = {}
    for signature in set(merged):
        groups.setdefault(plan_of[signature], []).append(signature)
    variants = 0
    for members in groups.values():
        if all(steps_of[s] > 1 for s in members):
            variants += len(members) - 1
    one_step = sum(1 for s in set(merged) if steps_of[s] == 1)

    return {
        "label": label,
        "run_id": bundle["run_id"],
        "published": len(published),
        "distinct_published": len(set(published)),
        "distinct_tautomer_merged": len(set(merged)),
        "distinct_plans": len(groups),
        "respellings": len(published) - len(set(merged)),
        "reagent_variants": variants,
        "one_step_routes": one_step,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=pathlib.Path, help="JSON list of {label, bundle_path}")
    parser.add_argument("--out", type=pathlib.Path, required=True)
    args = parser.parse_args(argv)
    spec_path, out_path = args.spec, args.out

    failures = controls()
    if failures:
        for line in failures:
            print(f"CONTROL FAILED: {line}")
        return 2
    print("controls: tautomer spellings merge, distinct compounds stay distinct\n")

    spec = json.loads(pathlib.Path(spec_path).read_text(encoding="ascii"))
    results = []
    for entry in spec:
        results.append(measure(entry["label"], entry["bundle_path"]))
        print(json.dumps(results[-1], sort_keys=True), flush=True)

    published = sum(r["published"] for r in results)
    respellings = sum(r["respellings"] for r in results)
    variants = sum(r["reagent_variants"] for r in results)
    plans = sum(r["distinct_plans"] for r in results)
    affected = [r for r in results if r["respellings"]]
    summary = {
        "runs": len(results),
        "published_routes": published,
        "respellings": respellings,
        "respelling_share": round(respellings / published, 4) if published else 0.0,
        "runs_with_respellings": len(affected),
        "reagent_variants": variants,
        "reagent_variant_share": round(variants / published, 4) if published else 0.0,
        "one_step_routes": sum(r["one_step_routes"] for r in results),
        "distinct_plans": plans,
        "uncanonicalized_molecules": sorted(UNCANONICAL),
    }
    print("\n" + json.dumps(summary, indent=1, sort_keys=True))
    pathlib.Path(out_path).write_text(
        json.dumps({"summary": summary, "runs": results}, indent=1, sort_keys=True) + "\n",
        encoding="ascii",
    )
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
