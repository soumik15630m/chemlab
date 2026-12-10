"""A molecule the model declines ends a branch, not the run.

The checkpoint's vocabulary is finite, so a search over real chemistry meets
intermediates it cannot be asked about. Before this behaviour existed, the
first such molecule aborted the whole search and discarded every expansion
already paid for. A decline must therefore be distinguishable from a model
that actually broke, and that distinction is what these tests hold.
"""

from __future__ import annotations

import pytest

from chemlab.adapters.models import ModelService
from chemlab.adapters.sdk import UnsupportedInput
from chemlab.chemistry import require_molecule
from chemlab.evidence.checks import import_stock, load_stock
from chemlab.planning import search
from chemlab.records import RunConfig, SearchResult

#: The target reaches stock one way and a declined molecule the other way.
BRANCHED = {
    "CCOC(C)=O": [
        {"precursors": ["CCO", "CC(=O)O"], "score": 0.9},
        {"precursors": ["CCCCO"], "score": 0.5},
    ],
    "CCCCO": [{"precursors": ["CCO"], "score": 0.8}],
}

DECLINED = "CCCCO"


def _branched(lab):
    store, _, manifest, _, _ = lab
    backward_ref = manifest(BRANCHED)
    stock_ref = import_stock(store, ["CCO", "CC(=O)O"], "Branch stock", "fixture", "test")
    config = RunConfig(
        backward_manifest=backward_ref,
        forward_manifest=None,
        stock_ref=stock_ref,
        prediction_count=10,
        forward_k=5,
        logical_expansion_limit=20,
        route_limit=10,
        max_depth=6,
        seed=0,
    )
    return store, config, ModelService(store, backward_ref), load_stock(store, stock_ref)


def _decline(monkeypatch, store, smiles: str, error: type[Exception] = UnsupportedInput):
    original = ModelService.backward

    def patched(self, mol: str, count: int):
        if require_molecule(mol).canonical_smiles == smiles:
            raise error(f"unsupported_input: {smiles} is outside the fixture vocabulary")
        return original(self, mol, count)

    monkeypatch.setattr(ModelService, "backward", patched)


def test_backward_reraises_a_declined_input_instead_of_storing_a_prediction(lab, monkeypatch):
    store, config, _, service, _ = lab

    def raise_declined(self, effective: str, count: int):
        raise UnsupportedInput("unsupported_input: fixture declines everything")

    monkeypatch.setattr(ModelService, "_raw", raise_declined)
    with pytest.raises(UnsupportedInput):
        service.backward("CCOC(C)=O", 5)
    with store.connect() as conn:
        stored = conn.execute("SELECT count(*) FROM artifacts WHERE kind='prediction'").fetchone()
    # Nothing was predicted, so nothing is recorded as a prediction.
    assert stored[0] == 0


def test_a_broken_model_is_still_recorded_as_an_error_prediction(lab, monkeypatch):
    _, _, _, service, _ = lab

    def explode(self, effective: str, count: int):
        raise RuntimeError("seeded model failure")

    monkeypatch.setattr(ModelService, "_raw", explode)
    _, prediction = service.backward("CCOC(C)=O", 5)
    assert prediction.status == "error"
    assert "seeded model failure" in prediction.error


def test_search_keeps_going_when_one_molecule_is_declined(lab, monkeypatch):
    store, config, service, stock = _branched(lab)
    _decline(monkeypatch, store, DECLINED)
    result = search("CCOC(C)=O", config, service, stock)
    # The stocked branch still produces a route; the declined branch produces none.
    assert result.termination_reason != "execution_error"
    assert result.error is None
    assert result.candidate_routes_found >= 1


def test_the_declined_molecule_is_named_in_the_search_result(lab, monkeypatch):
    store, config, service, stock = _branched(lab)
    _decline(monkeypatch, store, DECLINED)
    result = search("CCOC(C)=O", config, service, stock)
    assert result.unsupported_expansions >= 1
    assert DECLINED in result.unsupported_molecules


def test_no_route_reaches_a_terminal_through_a_declined_molecule(lab, monkeypatch):
    store, config, service, stock = _branched(lab)
    _decline(monkeypatch, store, DECLINED)
    result = search("CCOC(C)=O", config, service, stock)
    stocked = set(stock.identities)
    for route in result.routes:
        terminals = {
            occurrence.molecule.canonical_smiles
            for occurrence in route.molecules
            if not any(step.product_id == occurrence.id for step in route.steps)
        }
        assert DECLINED not in terminals, "a declined molecule cannot be a terminal"
        assert terminals <= stocked


def test_a_broken_model_still_stops_the_search(lab, monkeypatch):
    """The distinction this change exists to preserve."""
    store, config, service, stock = _branched(lab)
    _decline(monkeypatch, store, DECLINED, error=RuntimeError)
    result = search("CCOC(C)=O", config, service, stock)
    assert result.termination_reason == "execution_error"
    assert result.unsupported_expansions == 0


def test_a_search_with_no_decline_keeps_its_existing_payload(lab):
    store, config, service, stock = _branched(lab)
    result = search("CCOC(C)=O", config, service, stock)
    payload = result.model_dump(mode="json")
    assert result.unsupported_expansions == 0
    # Dropped at the default so existing search payloads keep their addresses.
    assert "unsupported_expansions" not in payload
    assert "unsupported_molecules" not in payload


def test_a_decline_is_carried_in_the_payload_when_it_happens():
    record = SearchResult(
        routes=(),
        termination_reason="candidate_space_exhausted",
        candidate_routes_found=0,
        duplicate_discoveries=0,
        logical_expansions=3,
        actual_inferences=3,
        cache_hits=0,
        unsupported_expansions=2,
        unsupported_molecules=("CCCCO", "CCCCCO"),
    )
    payload = record.model_dump(mode="json")
    assert payload["unsupported_expansions"] == 2
    assert payload["unsupported_molecules"] == ["CCCCO", "CCCCCO"]
