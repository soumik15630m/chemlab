"""The regeneration batch: what counts as a solved target, and what does not.

The planner itself is tested elsewhere. What matters here is that the report
cannot flatter the result: the denominator is every attempted target, a crashed
run is never silently dropped, a stocked molecule is never counted as a route,
and only a verifier-reconstructed route counts at all.
"""

from __future__ import annotations

import pytest

from scripts.plan_batch import SOLVED, summarize, targets

PINNED_MESSAGE = "not the pinned reference set"


def test_only_a_verifier_reconstructed_route_counts():
    assert SOLVED == "verified"


def test_the_denominator_is_every_attempted_target():
    records = [
        {"state": "complete", "solved": True, "verified_routes": 2, "candidate_routes": 3},
        {"state": "complete", "solved": False, "verified_routes": 0, "candidate_routes": 5},
        {"state": "error", "solved": False, "error": "boom"},
    ]
    found = summarize(records)
    assert found["targets_attempted"] == 3
    assert found["targets_solved"] == 1
    # One in three, not one in two: a crashed run stays in the denominator.
    assert found["solve_rate"] == pytest.approx(0.3333, abs=1e-4)


def test_a_crashed_run_stays_visible_as_its_own_state():
    found = summarize(
        [
            {"state": "complete", "solved": True},
            {"state": "error", "solved": False},
            {"state": "error", "solved": False},
        ]
    )
    assert found["run_states"] == {"complete": 1, "error": 2}


def test_candidate_routes_are_never_reported_as_verified_routes():
    records = [{"state": "complete", "solved": False, "candidate_routes": 9, "verified_routes": 0}]
    found = summarize(records)
    assert found["candidate_routes_total"] == 9
    assert found["verified_routes_total"] == 0
    assert found["targets_solved"] == 0


def test_missing_counters_do_not_crash_the_summary():
    """A run that failed before any budget was spent still has to summarise."""
    found = summarize([{"state": "error", "solved": False}])
    assert found["logical_expansions_total"] == 0
    assert found["forward_inferences_total"] == 0
    assert found["seconds_total"] == 0.0


def test_an_empty_batch_has_no_solve_rate_rather_than_a_zero():
    found = summarize([])
    assert found["targets_attempted"] == 0
    assert found["solve_rate"] is None


def test_termination_reasons_are_counted_without_inventing_one():
    found = summarize(
        [
            {"state": "complete", "solved": True, "termination_reason": "budget_exhausted"},
            {"state": "error", "solved": False},
        ]
    )
    assert found["termination_reasons"] == {"budget_exhausted": 1, "none": 1}


def test_an_unpinned_target_source_is_refused(tmp_path):
    path = tmp_path / "labelled.csv"
    path.write_text("reaction_smiles,expert_score\nCCO>>CC=O,1\n")
    with pytest.raises(ValueError) as caught:
        targets(path, frozenset())
    assert PINNED_MESSAGE in str(caught.value)


def test_a_stocked_target_is_excluded_rather_than_counted(tmp_path):
    path = tmp_path / "labelled.csv"
    path.write_text(
        "reaction_smiles,expert_score\n"
        "CCO>>CCOC(C)=O,1\n"
        "CCO>>CC(=O)O,1\n"
        "CCO>>CCCCO,0\n"
    )
    # Availability is not synthesis: a target already in stock is not a target.
    chosen = targets(path, frozenset({"CC(=O)O"}), allow_unpinned=True)
    assert chosen == ["CCOC(C)=O"]


def test_targets_are_canonical_and_deduplicated(tmp_path):
    path = tmp_path / "labelled.csv"
    path.write_text(
        "reaction_smiles,expert_score\n"
        "X>>C(C)(C)O,1\n"
        "Y>>CC(C)O,1\n"
        "Z>>c1ccccc1,1\n"
    )
    chosen = targets(path, frozenset(), allow_unpinned=True)
    # The two spellings of propan-2-ol are one target, and order is determined.
    assert chosen == ["CC(C)O", "c1ccccc1"]
