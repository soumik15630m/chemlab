"""Whether skeleton provenance discriminates, and whether the report can lie.

The distributions are produced by RDKit; what is tested here is the accounting
around them. The failure this guards against is an undecided row being counted
as though the predicate were false, which would make a search that could not
finish look like evidence of sound chemistry.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.measure_skeleton_discrimination import (
    PARTITION,
    PREDICATE,
    measure,
    observations,
    summarize,
)


def test_the_predicate_and_partition_are_declared_before_the_run():
    assert PREDICATE == "atoms_unsourced > 0"
    assert PARTITION == "development"


def test_an_unpinned_labelled_set_cannot_be_measured(tmp_path):
    path = tmp_path / "labelled.csv"
    path.write_text("reaction_smiles,expert_score\nCCO>>CC=O,1\n")
    with pytest.raises(ValueError) as caught:
        measure(path)
    assert "not the pinned reference set" in str(caught.value)


def test_a_coupling_has_every_atom_sourced():
    found = observations("CCOC(=O)c1ccc(-c2ccccc2)cc1", ("CCOC(=O)c1ccc(Br)cc1", "OB(O)c1ccccc1"))
    assert found == {
        "decided": True,
        "formed_bonds": 1,
        "new_rings": 0,
        "atoms_unsourced": 0,
        "non_contributing": 0,
        "coverage_fraction": 1.0,
    }


def test_a_step_with_no_source_for_the_skeleton_trips_the_predicate():
    found = observations("c1ccc2[nH]ccc2c1", ("CCO",))
    assert found["atoms_unsourced"] == 9
    assert found["coverage_fraction"] == 0.0


DECIDED_CLEAN = {
    "decided": True,
    "formed_bonds": 1,
    "new_rings": 0,
    "atoms_unsourced": 0,
    "non_contributing": 0,
    "coverage_fraction": 1.0,
}
DECIDED_UNSOURCED = {**DECIDED_CLEAN, "atoms_unsourced": 3}
UNDECIDED = {"decided": False, "reason": "disjoint_assignment_search_space_exceeded"}


def test_an_undecided_row_is_never_counted_as_a_clean_one():
    """The failure that would turn an unfinished search into positive evidence."""
    report = summarize([("1", UNDECIDED), ("1", DECIDED_CLEAN), ("0", DECIDED_UNSOURCED)])
    assert report["decided"] == {"0": 1, "1": 1}
    assert report["undecided"]["1"] == {"disjoint_assignment_search_space_exceeded": 1}
    # The denominator for the predicate is decided rows only, and the undecided
    # row is absent from both the numerator and the distributions.
    assert report["predicate_counts"] == {"0": 1, "1": 0}
    assert report["distributions"]["1"]["atoms_unsourced"]["n"] == 1


def test_the_likelihood_ratio_uses_the_decided_denominators():
    report = summarize(
        [("0", DECIDED_UNSOURCED)] * 4 + [("0", DECIDED_CLEAN)] * 4 + [("1", DECIDED_CLEAN)] * 8
    )
    # 4/8 against 0/8: the implausible side fires, the plausible side does not.
    assert report["predicate_counts"] == {"0": 4, "1": 0}
    assert report["discrimination"]["implausible_rate"] == pytest.approx(0.5)
    assert report["discrimination"]["plausible_rate"] == pytest.approx(0.0)


def test_distributions_report_the_spread_not_just_a_mean():
    report = summarize([("1", {**DECIDED_CLEAN, "formed_bonds": n}) for n in (0, 1, 2, 9)])
    spread = report["distributions"]["1"]["formed_bonds"]
    assert spread == {"n": 4, "mean": 3.0, "median": 1.5, "min": 0, "max": 9}


def test_an_empty_label_has_no_distribution_rather_than_a_zero():
    report = summarize([("1", DECIDED_CLEAN)])
    assert report["distributions"]["0"]["formed_bonds"] == {"n": 0}
    assert "discrimination" not in report


def test_the_settings_travel_with_the_report():
    report = summarize([("1", DECIDED_CLEAN)])
    assert report["settings"]["bond_compare"] == "CompareOrderExact"


def test_the_script_states_that_it_proposes_no_rule():
    text = Path("scripts/measure_skeleton_discrimination.py").read_text(encoding="ascii")
    assert "measures; it proposes nothing" in text
    assert "fitted to it" in text
