"""The A4 mining step: which obligation is missing.

The ranked output is a design input, so the properties that matter are that it
is deterministic, that it cannot be produced from an unpinned set, and that it
never silently includes the frozen evaluation partition.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.mine_uncaught_implausible import (
    MIN_SUPPORT,
    PARTITION,
    UNCAUGHT,
    mine,
    rank_signatures,
    ranking_score,
    signature,
)


def test_only_the_development_partition_is_mined():
    assert PARTITION == "development"
    assert MIN_SUPPORT >= 3


def test_both_uncaught_outcomes_count_as_a_missing_obligation():
    assert UNCAUGHT == ("support", "unresolved")


def test_a_signature_names_the_groups_consumed_and_installed():
    # Parent groups travel with their children, so `alcohol` appears beside
    # `primary_alcohol`: the signature is the perceived set, not a minimal one.
    assert signature("CCOC(C)=O", ("CCO", "CC(=O)O")) == (
        "alcohol+carboxylic_acid+primary_alcohol -> ester"
    )
    # Deterministic under precursor order, because identity decides, not input order.
    assert signature("CCOC(C)=O", ("CC(=O)O", "CCO")) == signature("CCOC(C)=O", ("CCO", "CC(=O)O"))


def test_a_transformation_with_no_encoded_group_change_is_still_a_signature():
    mark = signature("c1ccccc1", ("c1ccccc1",))
    assert mark == "none -> none"


def test_an_unpinned_labelled_set_cannot_be_mined(tmp_path):
    path = tmp_path / "labelled.csv"
    path.write_text("reaction_smiles,expert_score\nCCO>>CC=O,0\n")
    with pytest.raises(ValueError) as caught:
        mine(path)
    assert "not the pinned reference set" in str(caught.value)


def test_a_missing_labelled_set_is_an_error_not_an_empty_report(tmp_path):
    with pytest.raises(OSError):
        mine(tmp_path / "absent.csv")


TOTALS = {"uncaught_implausible": 100, "plausible": 100, "implausible": 120}


def test_a_signature_absent_from_the_uncaught_rows_is_not_listed():
    ranked, tail = rank_signatures({"a -> b": {"uncaught_implausible": 0, "plausible": 40}}, TOTALS)
    assert (ranked, tail) == ([], [])


def test_a_signature_below_min_support_is_not_ranked():
    ranked, tail = rank_signatures(
        {
            "singleton": {"uncaught_implausible": 1, "plausible": 0},
            "supported": {"uncaught_implausible": 8, "plausible": 0},
        },
        TOTALS,
    )
    assert [e["signature"] for e in ranked] == ["supported"]
    assert [e["signature"] for e in tail] == ["singleton"]
    # The unranked entry keeps its counts; it is withheld from the roadmap only.
    assert tail[0]["fires_on_implausible"] == 1


def test_evidence_outranks_an_unbounded_single_row():
    """The failure this ranking exists to avoid: one row beating eight."""
    ranked, _ = rank_signatures(
        {
            "eight_times": {"uncaught_implausible": 8, "plausible": 0},
            "three_times_but_common": {"uncaught_implausible": 3, "plausible": 30},
        },
        TOTALS,
        min_support=3,
    )
    assert [e["signature"] for e in ranked] == ["eight_times", "three_times_but_common"]
    assert ranked[0]["likelihood_ratio"] is None
    assert "unbounded" in ranked[0]["likelihood_ratio_note"]
    assert ranked[0]["ranking_score"] > ranked[1]["ranking_score"]


def test_the_measured_ratio_is_never_replaced_by_the_ranking_score():
    ranked, _ = rank_signatures({"a -> b": {"uncaught_implausible": 50, "plausible": 10}}, TOTALS)
    entry = ranked[0]
    assert entry["likelihood_ratio"] == pytest.approx(5.0)
    assert entry["ranking_score"] != entry["likelihood_ratio"]


def test_the_ranking_score_rewards_support_at_equal_contrast():
    few = ranking_score(2, 100, 0, 100)
    many = ranking_score(20, 100, 0, 100)
    assert many > few
    with pytest.raises(ValueError):
        ranking_score(1, 0, 0, 10)


def test_ranking_is_deterministic_for_tied_scores():
    tied = {
        name: {"uncaught_implausible": 10, "plausible": 5}
        for name in ("zeta -> x", "alpha -> x", "mu -> x")
    }
    ranked, _ = rank_signatures(tied, TOTALS)
    assert [e["signature"] for e in ranked] == ["alpha -> x", "mu -> x", "zeta -> x"]
    again, _ = rank_signatures(dict(reversed(list(tied.items()))), TOTALS)
    assert [e["signature"] for e in again] == [e["signature"] for e in ranked]


def test_the_counts_stay_beside_the_ratio():
    ranked, _ = rank_signatures({"a -> b": {"uncaught_implausible": 3, "plausible": 1}}, TOTALS)
    entry = ranked[0]
    assert entry["fires_on_implausible"] == 3
    assert entry["implausible_total"] == 100
    assert entry["fires_on_plausible"] == 1
    assert entry["plausible_total"] == 100


def test_the_script_documents_that_a_signature_is_not_a_rule():
    text = Path("scripts/mine_uncaught_implausible.py").read_text(encoding="ascii")
    assert "never a rule and never a chemical claim" in text
    assert "tuning a rule on the frozen evaluation" in text
