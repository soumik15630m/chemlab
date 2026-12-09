"""The regeneration batch: what counts as a solved target, and what does not.

The planner itself is tested elsewhere. What matters here is that the report
cannot flatter the result: the denominator is every attempted target, a crashed
run is never silently dropped, a stocked molecule is never counted as a route,
and only a verifier-reconstructed route counts at all.
"""

from __future__ import annotations

import pytest

from scripts.plan_batch import (
    JOURNAL_KIND,
    JOURNAL_VERSION,
    SOLVED,
    _record,
    restrict,
    resume,
    summarize,
    targets,
)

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
        "reaction_smiles,expert_score\nCCO>>CCOC(C)=O,1\nCCO>>CC(=O)O,1\nCCO>>CCCCO,0\n"
    )
    # Availability is not synthesis: a target already in stock is not a target.
    chosen = targets(path, frozenset({"CC(=O)O"}), allow_unpinned=True)
    assert chosen == ["CCOC(C)=O"]


def test_targets_are_canonical_and_deduplicated(tmp_path):
    path = tmp_path / "labelled.csv"
    path.write_text("reaction_smiles,expert_score\nX>>C(C)(C)O,1\nY>>CC(C)O,1\nZ>>c1ccccc1,1\n")
    chosen = targets(path, frozenset(), allow_unpinned=True)
    # The two spellings of propan-2-ol are one target, and order is determined.
    assert chosen == ["CC(C)O", "c1ccccc1"]


def _journal(tmp_path, binding, *rows):
    import json

    path = tmp_path / "journal.jsonl"
    header = {"kind": JOURNAL_KIND, "version": JOURNAL_VERSION, "binding": binding}
    lines = [json.dumps(header, sort_keys=True)]
    lines += [json.dumps(row, sort_keys=True) for row in rows]
    path.write_text("\n".join(lines) + "\n")
    return path


BOUND = {"stock_ref": "a", "budget": {"seed": 0, "route_limit": 5}}


def test_an_absent_journal_resumes_nothing(tmp_path):
    assert resume(tmp_path / "missing.jsonl", BOUND) == {}


def test_a_journalled_target_is_returned_by_target(tmp_path):
    path = _journal(tmp_path, BOUND, {"target": "CCO", "state": "complete", "solved": True})
    found = resume(path, BOUND)
    assert found["CCO"]["solved"] is True


def test_a_journal_for_another_budget_is_refused(tmp_path):
    """The whole point of the header: a record belongs to one configuration."""
    path = _journal(tmp_path, BOUND, {"target": "CCO", "solved": True})
    other = {"stock_ref": "a", "budget": {"seed": 0, "route_limit": 50}}
    with pytest.raises(ValueError) as caught:
        resume(path, other)
    assert "different configuration" in str(caught.value)


def test_a_journal_for_another_stock_snapshot_is_refused(tmp_path):
    path = _journal(tmp_path, BOUND, {"target": "CCO", "solved": True})
    with pytest.raises(ValueError):
        resume(path, {"stock_ref": "b", "budget": {"seed": 0, "route_limit": 5}})


def test_a_file_without_the_header_is_not_a_journal(tmp_path):
    import json

    path = tmp_path / "journal.jsonl"
    path.write_text(json.dumps({"target": "CCO", "solved": True}) + "\n")
    with pytest.raises(ValueError) as caught:
        resume(path, BOUND)
    assert JOURNAL_KIND in str(caught.value)


def test_an_empty_journal_file_is_not_a_journal(tmp_path):
    path = tmp_path / "journal.jsonl"
    path.write_text("")
    with pytest.raises(ValueError):
        resume(path, BOUND)


def test_a_journal_of_an_older_record_shape_is_refused(tmp_path):
    """A counter half the rows never carried must not be summed in silence."""
    import json

    path = tmp_path / "journal.jsonl"
    header = {"kind": JOURNAL_KIND, "version": JOURNAL_VERSION - 1, "binding": BOUND}
    lines = [
        json.dumps(header, sort_keys=True),
        json.dumps({"target": "CCO", "solved": True}),
    ]
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(ValueError) as caught:
        resume(path, BOUND)
    assert "record shape changed" in str(caught.value)


def test_declined_expansions_are_reported_and_not_confused_with_coverage():
    """A missing route beside a decline is not a statement about chemistry."""
    found = summarize(
        [
            {
                "state": "complete",
                "solved": False,
                "unsupported_expansions": 3,
                "unsupported_molecules": ["[CH3][Mg][Br]", "[Li][CH3]"],
            },
            {
                "state": "complete",
                "solved": True,
                "unsupported_expansions": 1,
                "unsupported_molecules": ["[CH3][Mg][Br]"],
            },
            {"state": "complete", "solved": True},
        ]
    )
    assert found["unsupported_expansions_total"] == 4
    assert found["targets_with_a_declined_expansion"] == 2
    assert found["declined_molecules"] == ["[CH3][Mg][Br]", "[Li][CH3]"]


def test_a_target_the_engine_will_not_accept_does_not_end_the_batch():
    """`prepare` refuses some inputs outright; that is one record, not a halt."""

    class Refusing:
        def prepare(self, target, config):
            raise ValueError("not a molecule")

    entry = _record(Refusing(), "not-a-smiles", None)
    assert entry["state"] == "error"
    assert entry["run_id"] is None
    assert entry["solved"] is False
    assert "not a molecule" in entry["error"]


def test_a_restriction_keeps_the_pinned_order_and_nothing_else():
    chosen = ["CCO", "CCN", "c1ccccc1"]
    assert restrict(chosen, frozenset({"c1ccccc1", "CCO"})) == ["CCO", "c1ccccc1"]


def test_a_restriction_asking_for_an_absent_target_is_refused():
    """Silently dropping a name would shrink the denominator without saying so."""
    with pytest.raises(ValueError) as caught:
        restrict(["CCO"], frozenset({"CCO", "CCCCCC"}))
    assert "CCCCCC" in str(caught.value)


def test_an_empty_restriction_selects_nothing_rather_than_everything():
    assert restrict(["CCO", "CCN"], frozenset()) == []


def test_a_journal_from_another_verification_policy_is_refused(tmp_path):
    """ "Verified" is only comparable within one meaning of the word."""
    bound = dict(BOUND, verification_policy="verification-v1.4")
    path = _journal(tmp_path, bound, {"target": "CCO", "solved": True})
    assert resume(path, bound)["CCO"]["solved"] is True
    with pytest.raises(ValueError) as caught:
        resume(path, dict(BOUND, verification_policy="verification-v1.2"))
    assert "different configuration" in str(caught.value)
