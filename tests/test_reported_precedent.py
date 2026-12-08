"""Corpus-first expansion: recorded preparations are offered before any model call.

Software contract fixtures only. A reported row is a recorded claim; none of these
tests assert that a reaction works.
"""

import pytest

from chemlab.adapters.precedent import PRECEDENT_STEP_COST
from chemlab.application import Application
from chemlab.chemistry import require_molecule
from chemlab.evidence.checks import import_stock, load_stock
from chemlab.evidence.chemical_service import KnowledgeConfig, register_knowledge
from chemlab.evidence.reaction_library import (
    HEADER,
    ReactionLibrary,
    build_library,
    file_digest,
)
from chemlab.planning import search
from chemlab.records import Occurrence, Route, Step, digest
from chemlab.store import IntegrityError
from chemlab.verification import verify

# Represented transformations used as software fixtures, not chemical claims.
ACYL_CHLORIDE = b"CCO.CC(=O)Cl>>CCOC(C)=O\tUS-fixture-A\t1\t2000\n"
ANHYDRIDE = b"CCO.CC(=O)OC(C)=O>>CCOC(C)=O\tUS-fixture-B\t2\t2001\n"
SELF_LISTED = b"CCOC(C)=O.CCO>>CCOC(C)=O\tUS-fixture-C\t3\t2002\n"


def library(tmp_path, rows, name="library"):
    path = tmp_path / f"{name}.rsmi"
    path.write_bytes(HEADER.encode() + b"\n" + b"".join(rows))
    spec = {
        "id": "software-contract-fixture",
        "path": str(path),
        "sha256": file_digest(path),
        "kind": "reported_patent",
        "partition": "training",
        "license": "test-only",
    }
    root = tmp_path / name
    build_library([spec], root)
    return ReactionLibrary(root, file_digest(root / "manifest.json"))


@pytest.fixture
def reported(lab, tmp_path):
    """A library that prepares the fixture ester from a precursor the model never offers."""
    store, config, _, service, _ = lab
    index = library(tmp_path, [ACYL_CHLORIDE, ACYL_CHLORIDE])
    stock_ref = import_stock(
        store, ["CCO", "CC(=O)O", "CC(=O)Cl"], "Reported fixture", "synthetic", "test"
    )
    cfg = config.model_copy(
        update={
            "stock_ref": stock_ref,
            "knowledge_ref": "0" * 64,
            "precedent_policy": "corpus_first",
        }
    )
    return store, cfg, service, index


def test_product_lookup_groups_reported_reactions_by_precursor_set(tmp_path):
    index = library(tmp_path, [ACYL_CHLORIDE, ACYL_CHLORIDE, ANHYDRIDE])
    result = index.reactions_for("CCOC(C)=O")
    assert result["status"] == "reported_reactions"
    assert result["chemical_feasibility"] == "unresolved"
    assert len(result["reactions"]) == 2
    by_rows = {r["reported_rows"]: r for r in result["reactions"]}
    assert set(by_rows) == {1, 2}
    assert by_rows[2]["dependencies"] == ("CC(=O)Cl", "CCO")
    assert len(by_rows[2]["rows"]) == 2
    assert by_rows[2]["rows"][0]["reference"].endswith("US-fixture-A")
    assert index.reactions_for("CCO")["status"] == "unknown"


def test_product_lookup_skips_degenerate_and_excluded_reactions(tmp_path):
    index = library(tmp_path, [ACYL_CHLORIDE, SELF_LISTED])
    result = index.reactions_for("CCOC(C)=O")
    assert len(result["reactions"]) == 1
    assert result["skipped"] == {"product_is_also_a_listed_precursor": 1}
    key = result["reactions"][0]["reaction_key"]
    excluded = index.reactions_for("CCOC(C)=O", excluded=frozenset({key}))
    assert excluded["status"] == "unknown"
    assert excluded["skipped"]["final_reference_identity_excluded"] == 1
    limited = index.reactions_for("CCOC(C)=O", limit=1)
    assert len(limited["reactions"]) == 1


def test_reported_row_rereads_its_preserved_source(tmp_path):
    index = library(tmp_path, [ACYL_CHLORIDE])
    row = index.row("software-contract-fixture", 1)
    assert row["record"]["product"] == "CCOC(C)=O"
    assert row["record"]["precursors"] == ["CC(=O)Cl", "CCO"]
    assert row["raw_line"] == ACYL_CHLORIDE.decode()
    with pytest.raises(IntegrityError):
        index.row("software-contract-fixture", 99)
    with pytest.raises(IntegrityError):
        index.row("undeclared-source", 1)


def test_corpus_first_uses_reported_precursors_and_spends_no_inference(reported):
    store, cfg, service, index = reported
    result = search("CCOC(C)=O", cfg, service, load_stock(store, cfg.stock_ref), index)
    assert result.error is None
    assert result.actual_inferences == 0
    assert result.prediction_refs == ()
    assert result.precedent_expansions == 1
    assert result.model_expansions == 0
    assert result.precedent_policy == "corpus_first"
    assert result.library_refs == (index.manifest_ref,)
    # The recorded preparation replaces the model's own proposal entirely.
    assert result.candidate_routes_found == 1
    route = result.routes[0]
    assert sorted(m.molecule.canonical_smiles for m in route.molecules) == [
        "CC(=O)Cl",
        "CCO",
        "CCOC(C)=O",
    ]
    step = route.steps[0]
    assert step.prediction_ref is None and step.candidate_index is None
    assert (step.library_ref, step.library_source, step.library_row) == (
        index.manifest_ref,
        "software-contract-fixture",
        1,
    )
    assert route.search_cost == PRECEDENT_STEP_COST
    assert route.source.endswith("with reported precedent (corpus_first)")


def test_augment_keeps_model_candidates_below_reported_steps(reported):
    store, cfg, service, index = reported
    cfg = cfg.model_copy(update={"precedent_policy": "augment"})
    result = search("CCOC(C)=O", cfg, service, load_stock(store, cfg.stock_ref), index)
    assert result.error is None
    assert result.actual_inferences == 1
    assert result.model_expansions == 1
    assert result.precedent_expansions == 1
    sources = {
        "reported" if step.library_ref else "model"
        for route in result.routes
        for step in route.steps
    }
    assert sources == {"reported", "model"}
    cheapest = min(result.routes, key=lambda r: r.search_cost)
    assert cheapest.steps[0].library_ref == index.manifest_ref
    assert cheapest.search_cost < min(
        r.search_cost for r in result.routes if r.steps[0].prediction_ref
    )


def test_corpus_first_still_calls_the_model_for_an_uncovered_intermediate(lab, tmp_path):
    store, config, _, service, _ = lab
    # The anhydride preparation is recorded, but nothing records how to make it.
    index = library(tmp_path, [ANHYDRIDE])
    stock_ref = import_stock(store, ["CCO", "CC(=O)O"], "Partial", "synthetic", "test")
    cfg = config.model_copy(
        update={
            "stock_ref": stock_ref,
            "knowledge_ref": "0" * 64,
            "precedent_policy": "corpus_first",
        }
    )
    result = search("CCOC(C)=O", cfg, service, load_stock(store, stock_ref), index)
    assert result.error is None
    assert result.precedent_expansions == 1
    assert result.model_expansions == 1
    assert result.actual_inferences == 1
    # The reported step is taken, and the model is asked only about its uncovered input.
    assert store.prediction(result.prediction_refs[0])["effective_input"] == "CC(=O)OC(C)=O"
    assert result.candidate_routes_found == 0


def test_disabled_policy_ignores_a_bound_library(reported):
    store, cfg, service, index = reported
    cfg = cfg.model_copy(update={"precedent_policy": "disabled", "knowledge_ref": None})
    result = search("CCOC(C)=O", cfg, service, load_stock(store, cfg.stock_ref), index)
    assert result.actual_inferences == 1
    assert result.precedent_expansions == 0
    assert all(step.prediction_ref for route in result.routes for step in route.steps)


def reported_route(index, row=1):
    return Route(
        root_id="m0",
        molecules=tuple(
            Occurrence(id=f"m{i}", molecule=require_molecule(s))
            for i, s in enumerate(["CCOC(C)=O", "CCO", "CC(=O)Cl"])
        ),
        steps=(
            Step(
                id="s0",
                product_id="m0",
                precursor_ids=("m1", "m2"),
                library_ref=index.manifest_ref,
                library_source="software-contract-fixture",
                library_row=row,
            ),
        ),
        search_cost=PRECEDENT_STEP_COST,
        source="reported precedent fixture",
    )


def test_verification_binds_a_reported_step_to_its_source_row(reported):
    store, cfg, _, index = reported
    route = reported_route(index)
    report = verify(store, route.model_dump(mode="json"), "CCOC(C)=O", cfg, None, index)
    assert report.structural_status == "verified"
    binding = next(c for c in report.checks if c.name == "binding:s0")
    assert binding.status == "pass"
    assert binding.reason == "matches_preserved_reported_source_row"
    assert binding.inputs["patent"] == "US-fixture-A"
    assert binding.evidence == ()
    scope = next(c for c in report.checks if c.name == "reported_scope:s0")
    assert (scope.status, scope.mandatory) == ("unknown", False)
    assert next(c for c in report.checks if c.name == "search_cost").status == "pass"
    assert next(c for c in report.checks if c.name == "template:s0").status == "not_applicable"


def test_verification_rejects_a_reported_step_without_a_bound_library(reported):
    store, cfg, _, index = reported
    route = reported_route(index)
    report = verify(store, route.model_dump(mode="json"), "CCOC(C)=O", cfg)
    assert report.structural_status == "unresolved"
    binding = next(c for c in report.checks if c.name == "binding:s0")
    assert binding.status == "error"
    assert "without a bound reaction library" in binding.reason


def test_verification_rejects_a_reported_step_that_cites_another_row(lab, tmp_path):
    store, config, _, _, _ = lab
    index = library(tmp_path, [ACYL_CHLORIDE, ANHYDRIDE], name="mixed")
    stock_ref = import_stock(store, ["CCO", "CC(=O)Cl"], "Mixed", "synthetic", "test")
    cfg = config.model_copy(
        update={
            "stock_ref": stock_ref,
            "knowledge_ref": "0" * 64,
            "precedent_policy": "corpus_first",
        }
    )
    # Row 2 records the anhydride preparation, not the acyl chloride one exported here.
    route = reported_route(index, row=2)
    report = verify(store, route.model_dump(mode="json"), "CCOC(C)=O", cfg, None, index)
    assert report.structural_status == "rejected"
    binding = next(c for c in report.checks if c.name == "binding:s0")
    assert binding.status == "fail"
    assert binding.reason == "Export changed the reported precursor dependencies"


def test_verification_errors_when_the_cited_row_is_absent(reported):
    store, cfg, _, index = reported
    route = reported_route(index, row=9).model_dump(mode="json")
    report = verify(store, route, "CCOC(C)=O", cfg, None, index)
    assert report.structural_status == "unresolved"
    binding = next(c for c in report.checks if c.name == "binding:s0")
    assert binding.status == "error"
    assert "absent from the bound reaction library" in binding.reason


def test_registered_knowledge_drives_a_complete_run_and_its_bundle(lab, tmp_path):
    store, config, _, _, _ = lab
    index = library(tmp_path, [ACYL_CHLORIDE])
    stock_ref = import_stock(store, ["CCO", "CC(=O)Cl"], "Reported", "synthetic", "test")
    knowledge_ref = register_knowledge(
        store,
        "reported-fixture-v1",
        KnowledgeConfig(
            name="Reported fixture",
            source_path=str(index.root),
            source_manifest=index.manifest_ref,
        ),
    )
    cfg = config.model_copy(
        update={
            "stock_ref": stock_ref,
            "knowledge_ref": knowledge_ref,
            "precedent_policy": "corpus_first",
        }
    )
    app = Application(store)
    run_id = app.prepare("CCOC(C)=O", cfg)
    app.execute(run_id)
    row = app.run(run_id)
    assert row["state"] == "complete", row["error"]
    bundle = row["result"]
    assert bundle["groups"]["verified_consistent"] or bundle["groups"]["verified_other_evidence"]
    routes = [v["payload"] for v in bundle["objects"].values() if v["kind"] == "route"]
    assert len(routes) == 1
    step = routes[0]["steps"][0]
    assert "prediction_ref" not in step
    assert step["library_ref"] == index.manifest_ref
    # The registered knowledge snapshot travels with the bundle as provenance.
    assert any(v["kind"] == "reaction_knowledge" for v in bundle["objects"].values())
    search_payload = next(
        v["payload"]["search"] for v in bundle["objects"].values() if v["kind"] == "run_manifest"
    )
    assert search_payload["actual_inferences"] == 0
    assert search_payload["precedent_policy"] == "corpus_first"


def test_step_requires_exactly_one_provenance():
    common = {"id": "s0", "product_id": "m0", "precursor_ids": ("m1",)}
    with pytest.raises(ValueError, match="exactly one"):
        Step(**common)
    with pytest.raises(ValueError, match="exactly one"):
        Step(
            **common,
            prediction_ref="a" * 64,
            candidate_index=0,
            library_ref="b" * 64,
            library_source="s",
            library_row=1,
        )
    with pytest.raises(ValueError, match="candidate index"):
        Step(**common, prediction_ref="a" * 64)
    with pytest.raises(ValueError, match="source and row"):
        Step(**common, library_ref="b" * 64)


def test_model_step_encoding_is_unchanged_by_reported_provenance(ester_route):
    step = ester_route.steps[0]
    assert set(step.model_dump(mode="json")) == {
        "schema_version",
        "id",
        "product_id",
        "precursor_ids",
        "prediction_ref",
        "candidate_index",
    }
    # Content addresses of existing routes must not move.
    assert digest(ester_route.model_dump(mode="json")) == digest(
        {
            "schema_version": 1,
            "root_id": "m0",
            "molecules": [m.model_dump(mode="json") for m in ester_route.molecules],
            "steps": [step.model_dump(mode="json")],
            "search_cost": ester_route.search_cost,
            "source": ester_route.source,
        }
    )
