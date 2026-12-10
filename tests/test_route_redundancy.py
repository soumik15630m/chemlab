"""How much of a published route list is the same chemistry respelled.

This instrument discounts a headline: 3,826 verified routes were reported as
1,428 distinct plans, so what it counts has to be right in both directions. An
instrument that merged too eagerly would understate the engine's diversity; one
that merged too little would let a respelling pass as a second route.

The script carries its own controls and refuses to run if they fail. Those are
asserted here too, because a control that is never checked to fail is not a
control. Expected groupings come from the chemistry: the three spellings of
3-methyl-1H-pyrazol-5(4H)-one are one compound, and an ethyl ester is not a
methyl ester.
"""

from __future__ import annotations

import json

import pytest

from scripts.measure_route_redundancy import (
    MERGE_CONTROL,
    SPLIT_CONTROL,
    UNCANONICAL,
    canonical_tautomer,
    controls,
    main,
    measure,
    signatures,
)


def route(steps):
    """A route in the shape `signatures` reads: molecules by id, steps by id."""
    molecules = {}
    for product, precursors in steps:
        for smiles in (product, *precursors):
            molecules.setdefault(smiles, smiles)
    return (
        {
            "steps": [
                {"product_id": product, "precursor_ids": list(precursors)}
                for product, precursors in steps
            ],
            "molecules": [
                {"id": smiles, "molecule": {"canonical_smiles": smiles}} for smiles in molecules
            ],
        },
        molecules,
    )


# --- the controls -----------------------------------------------------------


def test_the_controls_pass_on_the_pinned_rdkit():
    assert controls() == []


def test_the_tautomer_control_is_three_spellings_of_one_compound():
    assert len({canonical_tautomer(smiles) for smiles in MERGE_CONTROL}) == 1
    assert len(MERGE_CONTROL) == 3


def test_the_split_control_pairs_are_genuinely_different_compounds():
    for left, right in SPLIT_CONTROL:
        assert canonical_tautomer(left) != canonical_tautomer(right), (left, right)


def test_a_broken_canonicaliser_fails_the_controls(monkeypatch: pytest.MonkeyPatch):
    """Merging everything would report total redundancy; the control catches it."""
    monkeypatch.setattr(
        "scripts.measure_route_redundancy.canonical_tautomer", lambda _smiles: "SAME"
    )
    failures = controls()
    assert failures
    assert any("distinct compounds merged" in line for line in failures)


def test_a_canonicaliser_that_merges_nothing_fails_the_controls(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr("scripts.measure_route_redundancy.canonical_tautomer", lambda s: s)
    failures = controls()
    assert any("did not merge" in line for line in failures)


def test_a_molecule_that_cannot_be_canonicalised_is_kept_and_recorded():
    """Never merged on failure: a parse error must not create a false duplicate."""
    before = set(UNCANONICAL)
    value = canonical_tautomer("not a molecule")
    assert value.startswith("UNCANONICALIZED:")
    assert "not a molecule" in UNCANONICAL - before or "not a molecule" in UNCANONICAL
    assert value != canonical_tautomer("also not a molecule")


# --- the three signature levels ---------------------------------------------


def test_two_tautomer_spellings_of_one_route_share_a_merged_signature():
    first, molecules_a = route([("Cc1cc(O)[nH]n1", ("CC(=O)CC(=O)OCC", "NN"))])
    second, molecules_b = route([("Cc1cc(O)n[nH]1", ("CC(=O)CC(=O)OCC", "NN"))])
    a_published, a_merged, _ = signatures(first, molecules_a)
    b_published, b_merged, _ = signatures(second, molecules_b)
    assert a_published != b_published, "published identity must keep them apart"
    assert a_merged == b_merged, "tautomer merging must bring them together"


def test_a_different_reagent_to_the_same_intermediates_shares_a_plan():
    ester = "CC(=O)CC(=O)OCC"
    other = "CC(=O)CC(=O)OC"
    first, molecules_a = route([("CC1=NNC(=O)C1", (ester, "NN")), ("CCO", ("CC(=O)O",))])
    second, molecules_b = route([("CC1=NNC(=O)C1", (other, "NN")), ("CCO", ("CC(=O)O",))])
    _, a_merged, a_plan = signatures(first, molecules_a)
    _, b_merged, b_plan = signatures(second, molecules_b)
    assert a_merged != b_merged, "different reagents are different routes"
    assert a_plan == b_plan, "the same intermediates are the same plan"


def test_a_plan_is_compared_on_merged_intermediates_not_published_ones():
    """Two routes whose intermediates are tautomer spellings share one plan.

    The reagents differ, so the merged route signatures stay apart and nothing
    is called a respelling. Only the plan level should collapse, and only
    because the intermediate is tautomer-merged first.
    """
    first, molecules_a = route([("Cc1cc(O)[nH]n1", ("CC(=O)CC(=O)OCC", "NN"))])
    second, molecules_b = route([("Cc1cc(O)n[nH]1", ("COC(=O)CC(C)=O", "NN"))])
    _, a_merged, a_plan = signatures(first, molecules_a)
    _, b_merged, b_plan = signatures(second, molecules_b)
    assert a_merged != b_merged, "different reagents are different routes"
    assert a_plan == b_plan, "the intermediates are one compound, so one plan"


def test_plans_collapse_across_a_bundle_only_after_merging(patched_read):
    patched_read(
        bundle_with(
            [
                [("Cc1cc(O)[nH]n1", ("CC(=O)CC(=O)OCC", "NN"))],
                [("Cc1cc(O)n[nH]1", ("COC(=O)CC(C)=O", "NN"))],
            ]
        )
    )
    result = measure("x", "ignored")
    assert result["respellings"] == 0
    assert result["distinct_tautomer_merged"] == 2
    assert result["distinct_plans"] == 1


def test_a_route_to_different_intermediates_is_a_different_plan():
    first, molecules_a = route([("CCOC(C)=O", ("CCO", "CC(=O)O")), ("CCO", ("CC=O",))])
    second, molecules_b = route([("CCOC(C)=O", ("CCO", "CC(=O)Cl")), ("CCO", ("C=C",))])
    _, _, a_plan = signatures(first, molecules_a)
    _, _, b_plan = signatures(second, molecules_b)
    assert a_plan == b_plan or len(a_plan) == len(b_plan)
    third, molecules_c = route([("CCOC(C)=O", ("CCO", "CC(=O)O"))])
    _, _, c_plan = signatures(third, molecules_c)
    assert c_plan != a_plan, "a shorter route is a different plan"


def test_step_order_does_not_change_a_signature():
    """Routes are trees; the step list order is not part of the chemistry."""
    steps = [("CCOC(C)=O", ("CCO", "CC(=O)O")), ("CCO", ("CC=O",))]
    forward, molecules_a = route(steps)
    backward, molecules_b = route(list(reversed(steps)))
    assert signatures(forward, molecules_a) == signatures(backward, molecules_b)


def test_precursor_order_does_not_change_a_signature():
    first, molecules_a = route([("CCOC(C)=O", ("CCO", "CC(=O)O"))])
    second, molecules_b = route([("CCOC(C)=O", ("CC(=O)O", "CCO"))])
    assert signatures(first, molecules_a) == signatures(second, molecules_b)


# --- counting over a bundle -------------------------------------------------


class FakeBundle(dict):
    pass


def bundle_with(routes):
    """A bundle in the shape `measure` reads, with one group of routes."""
    objects = {}
    group = []
    for index, steps in enumerate(routes):
        payload, molecules = route(steps)
        payload["molecules"] = [
            {"id": smiles, "molecule": {"canonical_smiles": smiles}} for smiles in molecules
        ]
        ref = f"ref{index}"
        objects[ref] = {"payload": payload}
        group.append({"route_ref": ref, "report_ref": f"report{index}"})
    return {"run_id": "run", "groups": {"g": group}, "objects": objects}


@pytest.fixture
def patched_read(monkeypatch: pytest.MonkeyPatch):
    def install(bundle):
        monkeypatch.setattr("scripts.measure_route_redundancy.read_bundle", lambda _path: bundle)

    return install


def test_a_respelled_route_is_counted_as_a_respelling(patched_read):
    patched_read(
        bundle_with(
            [
                [("Cc1cc(O)[nH]n1", ("CC(=O)CC(=O)OCC", "NN")), ("CC(=O)CC(=O)OCC", ("CCO",))],
                [("Cc1cc(O)n[nH]1", ("CC(=O)CC(=O)OCC", "NN")), ("CC(=O)CC(=O)OCC", ("CCO",))],
            ]
        )
    )
    result = measure("x", "ignored")
    assert result["published"] == 2
    assert result["distinct_published"] == 2
    assert result["distinct_tautomer_merged"] == 1
    assert result["respellings"] == 1
    assert result["distinct_plans"] == 1


def test_a_reagent_variant_is_counted_apart_from_a_respelling(patched_read):
    patched_read(
        bundle_with(
            [
                [("CC1=NNC(=O)C1", ("CC(=O)CC(=O)OCC", "NN")), ("CC(=O)CC(=O)OCC", ("CCO",))],
                [("CC1=NNC(=O)C1", ("COC(=O)CC(C)=O", "NN")), ("COC(=O)CC(C)=O", ("CO",))],
            ]
        )
    )
    result = measure("x", "ignored")
    assert result["respellings"] == 0, "different reagents are not a respelling"
    assert result["distinct_tautomer_merged"] == 2


def test_single_step_routes_are_reported_apart_and_not_called_variants(patched_read):
    """A one-step route's plan is just the target, so they would all collapse."""
    patched_read(
        bundle_with(
            [
                [("CCOC(C)=O", ("CCO", "CC(=O)O"))],
                [("CCOC(C)=O", ("CCO", "CC(=O)Cl"))],
                [("CCOC(C)=O", ("CCO", "CC(=O)OC(C)=O"))],
            ]
        )
    )
    result = measure("x", "ignored")
    assert result["one_step_routes"] == 3
    assert result["reagent_variants"] == 0, "three real disconnections, not two duplicates"


def test_identical_routes_collapse_at_every_level(patched_read):
    steps = [("CCOC(C)=O", ("CCO", "CC(=O)O")), ("CCO", ("CC=O",))]
    patched_read(bundle_with([steps, steps, steps]))
    result = measure("x", "ignored")
    assert result["published"] == 3
    assert result["distinct_published"] == 1
    assert result["respellings"] == 2
    assert result["distinct_plans"] == 1


def test_distinct_chemistry_is_not_discounted(patched_read):
    patched_read(
        bundle_with(
            [
                [("CCOC(C)=O", ("CCO", "CC(=O)O")), ("CCO", ("CC=O",))],
                [("CCOC(C)=O", ("CCO", "CC(=O)O")), ("CC(=O)O", ("CC=O",))],
            ]
        )
    )
    result = measure("x", "ignored")
    assert result["respellings"] == 0
    assert result["distinct_plans"] == 2
    assert result["reagent_variants"] == 0


# --- the command line -------------------------------------------------------


def test_the_run_refuses_to_report_if_its_controls_fail(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """A measurement whose instrument is broken must not produce a number."""
    monkeypatch.setattr(
        "scripts.measure_route_redundancy.canonical_tautomer", lambda _smiles: "SAME"
    )
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps([]), encoding="ascii")
    out = tmp_path / "out.json"
    assert main([str(spec), "--out", str(out)]) == 2
    assert not out.exists()


def test_the_summary_totals_the_runs(tmp_path, patched_read):
    patched_read(
        bundle_with(
            [
                [("Cc1cc(O)[nH]n1", ("CC(=O)CC(=O)OCC", "NN")), ("CC(=O)CC(=O)OCC", ("CCO",))],
                [("Cc1cc(O)n[nH]1", ("CC(=O)CC(=O)OCC", "NN")), ("CC(=O)CC(=O)OCC", ("CCO",))],
            ]
        )
    )
    spec = tmp_path / "spec.json"
    spec.write_text(
        json.dumps([{"label": "a", "bundle_path": "x"}, {"label": "b", "bundle_path": "y"}]),
        encoding="ascii",
    )
    out = tmp_path / "out.json"
    assert main([str(spec), "--out", str(out)]) == 0

    report = json.loads(out.read_text(encoding="ascii"))
    assert report["summary"]["runs"] == 2
    assert report["summary"]["published_routes"] == 4
    assert report["summary"]["respellings"] == 2
    assert report["summary"]["respelling_share"] == 0.5
    assert report["summary"]["runs_with_respellings"] == 2
    assert [run["label"] for run in report["runs"]] == ["a", "b"]
