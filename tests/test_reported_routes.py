"""Route-level reported evidence.

Software contract fixtures only. A reported row is a recorded claim, so none of
these tests assert that any reaction or route works.
"""

import pytest

from chemlab.evidence.reaction_library import (
    HEADER,
    ReactionLibrary,
    build_library,
    file_digest,
)
from chemlab.evidence.reaction_routes import (
    POLICY,
    RouteBudget,
    reported_routes,
    route_depth,
    route_terminals,
    step_count,
)
from chemlab.records import digest

ESTER_FROM_CHLORIDE = b"CCO.CC(=O)Cl>>CCOC(C)=O\tUS-fixture-A\t1\t2000\n"
CHLORIDE_FROM_ACID = b"CC(=O)O>>CC(=O)Cl\tUS-fixture-B\t2\t2001\n"
ESTER_FROM_ANHYDRIDE = b"CCO.CC(=O)OC(C)=O>>CCOC(C)=O\tUS-fixture-C\t3\t2002\n"
ANHYDRIDE_FROM_ACID = b"CC(=O)O>>CC(=O)OC(C)=O\tUS-fixture-D\t4\t2003\n"
TOLUENE_FROM_XYLENE = b"Cc1ccccc1C>>Cc1ccccc1\tUS-fixture-E\t5\t2004\n"
XYLENE_FROM_TOLUENE = b"Cc1ccccc1>>Cc1ccccc1C\tUS-fixture-F\t6\t2005\n"
TOLUENE_FROM_BENZENE = b"c1ccccc1>>Cc1ccccc1\tUS-fixture-G\t7\t2006\n"

# Two routes to one target that share a non-stock intermediate.
SHARED_INTERMEDIATE = [
    b"CCCCO>>CCCC=O\tUS-fixture-H\t8\t2007\n",
    b"CCCC=O>>CCCC(=O)O\tUS-fixture-I\t9\t2008\n",
    b"CCCC=O>>CCCC#N\tUS-fixture-J\t10\t2009\n",
    b"CCCC(=O)O>>CCCC(=O)OC\tUS-fixture-K\t11\t2010\n",
    b"CCCC#N>>CCCC(=O)OC\tUS-fixture-L\t12\t2011\n",
]

STOCK = frozenset({"CCO", "CC(=O)O"})
TARGET = "CCOC(C)=O"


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


def test_a_two_step_reported_route_is_found_and_bound_to_its_rows(tmp_path):
    index = library(tmp_path, [ESTER_FROM_CHLORIDE, CHLORIDE_FROM_ACID])
    result = reported_routes(index, TARGET, STOCK)
    assert result["status"] == "reported_routes"
    assert result["distinct_routes"] == 1
    entry = result["routes"][0]
    assert entry["steps"] == 2
    assert entry["depth"] == 2
    assert entry["terminals"] == ["CC(=O)O", "CCO"]
    assert result["chemical_feasibility"] == "unresolved"
    rows = entry["route"]["reaction"]["rows"]
    assert rows[0]["source"] == "software-contract-fixture"
    assert rows[0]["reference"].endswith("US-fixture-A")
    # Every step of the route carries its own binding, not just the first.
    inner = entry["route"]["precursors"]
    chloride = next(child for child in inner if not child.get("terminal"))
    assert chloride["reaction"]["rows"][0]["row"] == 2


def test_a_single_reported_step_is_not_required_to_reach_depth(tmp_path):
    index = library(tmp_path, [ESTER_FROM_CHLORIDE, CHLORIDE_FROM_ACID])
    stock = STOCK | {"CC(=O)Cl"}
    result = reported_routes(index, TARGET, stock)
    assert result["distinct_routes"] == 1
    assert result["routes"][0]["steps"] == 1
    assert result["routes"][0]["terminals"] == ["CC(=O)Cl", "CCO"]


def test_distinct_routes_are_counted_and_ordered_deterministically(tmp_path):
    index = library(
        tmp_path,
        [ESTER_FROM_CHLORIDE, CHLORIDE_FROM_ACID, ESTER_FROM_ANHYDRIDE, ANHYDRIDE_FROM_ACID],
    )
    first = reported_routes(index, TARGET, STOCK)
    assert first["distinct_routes"] == 2
    assert [entry["route_key"] for entry in first["routes"]] == sorted(
        entry["route_key"] for entry in first["routes"]
    )
    again = reported_routes(index, TARGET, STOCK)
    assert digest(again["routes"]) == digest(first["routes"])


def test_duplicate_source_rows_do_not_multiply_the_route(tmp_path):
    index = library(tmp_path, [ESTER_FROM_CHLORIDE, ESTER_FROM_CHLORIDE, CHLORIDE_FROM_ACID])
    result = reported_routes(index, TARGET, STOCK)
    assert result["distinct_routes"] == 1
    # Duplicate provenance is preserved as a count, not as a second route.
    assert result["routes"][0]["route"]["reaction"]["reported_rows"] == 2


def test_the_depth_limit_is_reported_rather_than_returning_a_partial_route(tmp_path):
    index = library(tmp_path, [ESTER_FROM_CHLORIDE, CHLORIDE_FROM_ACID])
    result = reported_routes(index, TARGET, STOCK, budget=RouteBudget(max_depth=1))
    assert result["status"] == "unknown"
    assert result["reason"] == "no_reported_route_within_budget"
    assert result["limits"]["depth_limit"] >= 1
    assert result["routes"] == []


def test_a_molecular_ancestor_may_not_recur_on_its_own_branch(tmp_path):
    index = library(tmp_path, [TOLUENE_FROM_XYLENE, XYLENE_FROM_TOLUENE])
    result = reported_routes(index, "Cc1ccccc1", STOCK)
    assert result["status"] == "unknown"
    assert result["limits"]["ancestor_recurrence"] >= 1


def _identities(route):
    if route.get("terminal"):
        return [route["molecule"]]
    return [route["molecule"]] + [
        identity for child in route["precursors"] for identity in _identities(child)
    ]


def test_a_reachable_cycle_does_not_produce_a_route_through_its_own_ancestor(tmp_path):
    index = library(tmp_path, [XYLENE_FROM_TOLUENE, TOLUENE_FROM_XYLENE, TOLUENE_FROM_BENZENE])
    result = reported_routes(index, "Cc1ccccc1C", frozenset({"c1ccccc1"}))
    assert result["status"] == "reported_routes"
    assert result["distinct_routes"] == 1
    entry = result["routes"][0]
    assert entry["steps"] == 2
    names = _identities(entry["route"])
    assert len(names) == len(set(names)), names
    assert result["limits"]["ancestor_recurrence"] >= 1


def test_an_unreachable_intermediate_yields_no_route(tmp_path):
    index = library(tmp_path, [ESTER_FROM_CHLORIDE])
    result = reported_routes(index, TARGET, STOCK)
    assert result["status"] == "unknown"
    assert result["limits"]["no_reported_reaction_for_this_product"] >= 1


def test_an_excluded_reaction_identity_cannot_reach_a_route(tmp_path):
    index = library(tmp_path, [ESTER_FROM_CHLORIDE, CHLORIDE_FROM_ACID])
    found = reported_routes(index, TARGET, STOCK)
    key = found["routes"][0]["route"]["reaction"]["reaction_key"]
    excluded = reported_routes(index, TARGET, STOCK, excluded=frozenset({key}))
    assert excluded["status"] == "unknown"
    assert excluded["routes"] == []


def test_an_in_stock_target_is_an_availability_result_not_a_route(tmp_path):
    index = library(tmp_path, [ESTER_FROM_CHLORIDE, CHLORIDE_FROM_ACID])
    result = reported_routes(index, "CCO", STOCK)
    assert result["status"] == "already_in_stock"
    assert result["distinct_routes"] == 0
    assert result["accounting"]["library_lookups"] == 0


def test_the_expansion_budget_is_the_primary_accounting(tmp_path):
    index = library(
        tmp_path,
        [ESTER_FROM_CHLORIDE, CHLORIDE_FROM_ACID, ESTER_FROM_ANHYDRIDE, ANHYDRIDE_FROM_ACID],
    )
    result = reported_routes(index, TARGET, STOCK)
    accounting = result["accounting"]
    assert accounting["logical_expansions"] == 3
    assert accounting["library_lookups"] == 3
    assert accounting["memo_hits"] == 0
    spent = reported_routes(index, TARGET, STOCK, budget=RouteBudget(max_expansions=1))
    assert spent["status"] == "unknown"
    assert spent["limits"]["expansion_budget_exhausted"] >= 1
    assert spent["accounting"]["library_lookups"] == 1


def test_a_repeated_intermediate_still_spends_the_logical_budget(tmp_path):
    # Both routes to the target pass through the same aldehyde, which is reached
    # twice. A memo hit saves the lookup but is still a logical expansion.
    index = library(tmp_path, SHARED_INTERMEDIATE)
    result = reported_routes(index, "CCCC(=O)OC", frozenset({"CCCCO"}))
    assert result["distinct_routes"] == 2
    assert result["accounting"] == {
        "logical_expansions": 5,
        "library_lookups": 4,
        "memo_hits": 1,
    }


def test_a_memo_hit_cannot_outlive_the_logical_budget(tmp_path):
    index = library(tmp_path, SHARED_INTERMEDIATE)
    result = reported_routes(
        index, "CCCC(=O)OC", frozenset({"CCCCO"}), budget=RouteBudget(max_expansions=4)
    )
    assert result["distinct_routes"] == 1
    assert result["limits"]["expansion_budget_exhausted"] >= 1


def test_the_route_identity_covers_the_whole_tree(tmp_path):
    index = library(tmp_path, [ESTER_FROM_CHLORIDE, CHLORIDE_FROM_ACID])
    entry = reported_routes(index, TARGET, STOCK)["routes"][0]
    assert entry["route_key"] == digest(entry["route"])
    assert len(entry["route_key"]) == 64


def test_route_shape_helpers_agree_with_the_returned_summary(tmp_path):
    index = library(
        tmp_path,
        [ESTER_FROM_CHLORIDE, CHLORIDE_FROM_ACID, ESTER_FROM_ANHYDRIDE, ANHYDRIDE_FROM_ACID],
    )
    for entry in reported_routes(index, TARGET, STOCK)["routes"]:
        assert step_count(entry["route"]) == entry["steps"]
        assert route_depth(entry["route"]) == entry["depth"]
        assert sorted(set(route_terminals(entry["route"]))) == entry["terminals"]


def test_a_noncanonical_stock_identity_is_refused(tmp_path):
    index = library(tmp_path, [ESTER_FROM_CHLORIDE, CHLORIDE_FROM_ACID])
    with pytest.raises(ValueError) as caught:
        reported_routes(index, TARGET, frozenset({"OCC"}))
    assert "identity-v1 canonical" in str(caught.value)


@pytest.mark.parametrize(
    "update",
    [
        {"max_depth": 0},
        {"max_depth": 13},
        {"max_routes": 0},
        {"max_expansions": 0},
        {"reactions_per_molecule": 0},
        {"rows_per_reaction": 101},
    ],
)
def test_an_undeclarable_budget_is_refused(update):
    with pytest.raises(ValueError):
        RouteBudget(**update)


def test_the_policy_states_what_a_reported_route_is_not():
    assert POLICY["version"] == "reported-route-evidence-v1"
    assert POLICY["identity"] == "identity-v1"
    assert "not experimental validation" in POLICY["evidence"]
    assert POLICY["feasibility"].startswith("Unresolved")


def test_the_cli_reports_routes_against_a_registered_library_and_stock(tmp_path):
    import json
    import subprocess
    import sys

    from chemlab.evidence.checks import import_stock
    from chemlab.evidence.chemical_service import KnowledgeConfig, register_knowledge
    from chemlab.registry import Registry
    from chemlab.store import Store

    index = library(tmp_path, [ESTER_FROM_CHLORIDE, CHLORIDE_FROM_ACID])
    store = Store(tmp_path / "cli-store")
    register_knowledge(
        store,
        "unit",
        KnowledgeConfig(
            name="Software boundary fixture",
            source_path=str(index.root),
            source_manifest=index.manifest_ref,
        ),
    )
    stock_ref = import_stock(store, sorted(STOCK), "Route fixture", "synthetic", "test")
    Registry(store).register("bench", "stock", stock_ref)
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "chemlab",
            "--store",
            str(store.root),
            "reported-routes",
            TARGET,
            "--knowledge",
            "unit",
            "--stock",
            "bench",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    assert result["status"] == "reported_routes"
    assert result["distinct_routes"] == 1
    assert result["routes"][0]["steps"] == 2
    assert result["chemical_feasibility"] == "unresolved"


def test_a_registered_library_that_no_longer_matches_its_snapshot_is_refused(tmp_path):
    from chemlab.evidence.chemical_service import (
        KnowledgeConfig,
        open_source_library,
        register_knowledge,
    )
    from chemlab.store import Store

    index = library(tmp_path, [ESTER_FROM_CHLORIDE])
    store = Store(tmp_path / "snapshot-store")
    ref = register_knowledge(
        store,
        "unit",
        KnowledgeConfig(
            name="Software boundary fixture",
            source_path=str(index.root),
            source_manifest=index.manifest_ref,
        ),
    )
    snapshot = store.get(ref, "reaction_knowledge")
    snapshot["source_manifest"] = {**snapshot["source_manifest"], "counts": {"input_rows": 99}}
    changed = store.put("reaction_knowledge", snapshot)
    with pytest.raises(ValueError) as caught:
        open_source_library(store, changed)
    assert "differs from the opened library" in str(caught.value)
