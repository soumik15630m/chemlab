"""The depth cap is recorded separately from the expansion budget.

A search can spend its whole expansion budget on branches the depth cap has
already cut and terminate as budget_exhausted. That reason is accurate and still
points at the wrong limit, so the refusals the cap made are counted on their own.
"""

from chemlab.adapters.models import ModelService
from chemlab.evidence.checks import load_stock
from chemlab.planning import search
from chemlab.records import SearchResult

# CCCCCO needs two steps to reach stock, by either of two intermediates the
# fixture stock does not carry. Two siblings sit at the blocked depth on
# purpose: with only one, the search ends in the iteration that refused it, and
# a cap left raised by the probe would never be observed.
CHAIN = {
    "CCCCCO": [
        {"precursors": ["CCCCO"], "score": 0.9},
        {"precursors": ["CCCC=O"], "score": 0.8},
    ],
    "CCCCO": [{"precursors": ["CCO"], "score": 0.9}],
    "CCCC=O": [{"precursors": ["CCO"], "score": 0.9}],
}


def _chain(lab):
    store, config, manifest, _, _ = lab
    ref = manifest(CHAIN)
    return (
        store,
        config.model_copy(update={"backward_manifest": ref}),
        ModelService(store, ref),
        load_stock(store, config.stock_ref),
    )


def test_the_depth_cap_records_the_expansions_it_refused(lab):
    store, config, service, stock = _chain(lab)
    result = search("CCCCCO", config.model_copy(update={"max_depth": 1}), service, stock)
    assert result.candidate_routes_found == 0
    assert result.depth_limited_expansions > 0
    assert "CCCCO" in result.depth_limited_molecules


def test_a_search_the_depth_cap_never_touched_reports_none(lab):
    store, config, service, stock = _chain(lab)
    result = search("CCCCCO", config.model_copy(update={"max_depth": 3}), service, stock)
    assert result.candidate_routes_found == 2
    assert all(len(route.steps) == 2 for route in result.routes)
    # A counter that always fires says nothing about which limit bound.
    assert result.depth_limited_expansions == 0
    assert result.depth_limited_molecules == ()


def test_counting_refusals_does_not_change_what_the_search_finds(lab):
    """The route, its cost order and the budget spent are untouched."""
    store, config, service, stock = _chain(lab)
    deep = config.model_copy(update={"max_depth": 3})
    first = search("CCCCCO", deep, service, stock)
    second = search("CCCCCO", deep, service, stock)
    assert first.termination_reason == second.termination_reason
    assert first.logical_expansions == second.logical_expansions
    assert [s.product_id for s in first.routes[0].steps] == [
        s.product_id for s in second.routes[0].steps
    ]


def test_a_search_with_no_refusal_keeps_its_existing_payload(lab):
    store, config, service, stock = _chain(lab)
    result = search("CCCCCO", config.model_copy(update={"max_depth": 3}), service, stock)
    payload = result.model_dump(mode="json")
    assert result.depth_limited_expansions == 0
    # Dropped at the default so existing search payloads keep their addresses.
    assert "depth_limited_expansions" not in payload
    assert "depth_limited_molecules" not in payload


def test_a_refusal_is_carried_in_the_payload_when_it_happens():
    record = SearchResult(
        routes=(),
        termination_reason="budget_exhausted",
        candidate_routes_found=0,
        duplicate_discoveries=0,
        logical_expansions=50,
        actual_inferences=50,
        cache_hits=0,
        depth_limited_expansions=7,
        depth_limited_molecules=("CCCCO", "CCCCCO"),
    )
    payload = record.model_dump(mode="json")
    assert payload["depth_limited_expansions"] == 7
    assert payload["depth_limited_molecules"] == ["CCCCO", "CCCCCO"]
