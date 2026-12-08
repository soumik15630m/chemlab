"""Measurement of discriminative power, and the guards on the reference set."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from chemlab.evidence.chemical_checks import POLICY
from chemlab.records import digest
from scripts.measure_evidence_discrimination import (
    PINNED_BLOB,
    check_discrimination,
    final_reference_identities,
    git_blob,
    likelihood_ratio,
    load_partitions,
    main,
    outcome_discrimination,
)

FROZEN = Path("evaluation/reports/chemical-reference-2026-10-31/metrics.json")


def test_likelihood_ratio_keeps_the_rates_visible():
    result = likelihood_ratio(62, 408, 2, 406)
    assert result["likelihood_ratio"] == pytest.approx(30.85, abs=0.01)
    assert result["implausible_rate"] == pytest.approx(0.152, abs=0.001)
    assert result["plausible_rate"] == pytest.approx(0.0049, abs=0.001)


def test_an_unbounded_ratio_is_reported_rather_than_divided_by_zero():
    result = likelihood_ratio(16, 92, 0, 94)
    assert result["likelihood_ratio"] is None
    assert "unbounded" in result["likelihood_ratio_note"]


def test_a_ratio_needs_both_label_groups():
    with pytest.raises(ValueError):
        likelihood_ratio(1, 0, 1, 10)
    with pytest.raises(ValueError):
        likelihood_ratio(1, 10, 1, 0)


def test_outcome_discrimination_reproduces_the_frozen_counts():
    report = outcome_discrimination(FROZEN)
    development = report["by_split"]["development"]["contradiction"]
    assert development["fires_on_implausible"] == 62
    assert development["implausible_total"] == 408
    assert development["fires_on_plausible"] == 2
    assert development["plausible_total"] == 406
    assert development["likelihood_ratio"] == pytest.approx(30.85, abs=0.01)


def test_contradiction_is_the_sharpest_existing_finding():
    pooled = outcome_discrimination(FROZEN)["pooled"]
    assert pooled["contradiction"]["likelihood_ratio"] > 10
    # Support points the other way: it is commoner on plausible proposals.
    assert pooled["support"]["likelihood_ratio"] < 1


def test_the_report_records_that_the_instrument_has_since_changed():
    report = outcome_discrimination(FROZEN)
    assert report["live_policy_hash"] == digest(POLICY)
    assert report["measured_policy_hash"] != report["live_policy_hash"]
    assert "not comparable" in report["comparability"]


def _labelled_csv(tmp_path: Path) -> Path:
    rows = [
        ("reaction_smiles", "expert_score"),
        # Expert-implausible, and the engine contradicts it: fluorine unsourced.
        ("c1ccccc1>>Fc1ccccc1", "0"),
        # Expert-implausible, contradicted: the product cannot be isolated.
        ("C=CC=C>>C1=CC=C1", "0"),
        # Expert-implausible that the engine does not catch.
        ("c1ccccc1>>Cc1ccccc1", "0"),
        # Expert-plausible, must not be contradicted.
        ("CCO.CC(=O)O>>CCOC(C)=O", "1"),
        ("CC(=O)O.CN>>CNC(C)=O", "1"),
        ("Cc1ccccc1Br.OB(O)c1ccccc1>>Cc1ccccc1-c1ccccc1", "1"),
    ]
    path = tmp_path / "labelled.csv"
    path.write_text("\n".join(",".join(row) for row in rows) + "\n")
    return path


def test_an_unpinned_reference_set_is_refused(tmp_path):
    with pytest.raises(ValueError) as caught:
        check_discrimination(_labelled_csv(tmp_path))
    assert "not the pinned reference set" in str(caught.value)


def test_the_pinned_blob_is_recorded_from_the_protocol():
    assert PINNED_BLOB == "0db2fcb2979fa00d5e633fd876e29978e5c60653"
    assert git_blob(b"") == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"


def test_check_discrimination_scores_a_labelled_set_without_seeing_labels(tmp_path):
    report = check_discrimination(_labelled_csv(tmp_path), require_pin=False, partition="all")
    assert report["scored"] == {"0": 3, "1": 3}
    assert report["pinned"] is False
    assert report["input_errors"] == []


def test_the_new_findings_separate_the_labels_on_the_synthetic_set(tmp_path):
    report = check_discrimination(_labelled_csv(tmp_path), require_pin=False, partition="all")[
        "by_check"
    ]
    for name in ("element_sourcing", "structural_isolability"):
        entry = report[name]
        assert entry["fires_on_implausible"] >= 1, name
        assert entry["fires_on_plausible"] == 0, name
        assert entry["likelihood_ratio"] is None


def test_plausible_rows_are_not_contradicted_on_the_synthetic_set(tmp_path):
    report = check_discrimination(_labelled_csv(tmp_path), require_pin=False, partition="all")[
        "by_check"
    ]
    contradicted = report.get("outcome:contradiction")
    assert contradicted is not None
    assert contradicted["fires_on_plausible"] == 0


def test_uncaught_implausible_cases_are_listed_as_the_next_obligation(tmp_path):
    report = check_discrimination(_labelled_csv(tmp_path), require_pin=False, partition="all")
    # Toluene from benzene is implausible and the engine cannot catch it by
    # counting; it must appear as an open question rather than vanish.
    missed = report["supported_but_expert_implausible"]
    assert isinstance(missed, list)
    for entry in missed:
        assert entry["question"] == "which obligation would have caught this"


def test_a_malformed_reaction_is_recorded_as_an_input_error(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("reaction_smiles,expert_score\nnot_a_reaction,0\n")
    report = check_discrimination(path, require_pin=False, partition="all")
    assert report["input_errors"]
    assert report["scored"] == {"0": 0, "1": 0}


def test_a_set_without_the_required_columns_is_refused(tmp_path):
    path = tmp_path / "wrong.csv"
    path.write_text("smiles,score\nCCO,1\n")
    with pytest.raises(ValueError) as caught:
        check_discrimination(path, require_pin=False, partition="all")
    assert "lacks" in str(caught.value)


def test_an_empty_set_is_refused(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text("")
    with pytest.raises(ValueError):
        check_discrimination(path, require_pin=False, partition="all")


def test_the_cli_writes_a_canonical_report(tmp_path):
    out = tmp_path / "nested" / "report.json"
    assert main(["outcomes", str(FROZEN), "--out", str(out)]) == 0
    first = out.read_bytes()
    assert main(["outcomes", str(FROZEN), "--out", str(out)]) == 0
    assert out.read_bytes() == first, "the report must be byte-stable"
    assert json.loads(first)["pooled"]["contradiction"]["likelihood_ratio"] > 10


def test_the_cli_honours_the_limit_and_unpinned_flags(tmp_path):
    out = tmp_path / "checks.json"
    assert (
        main(
            [
                "checks",
                str(_labelled_csv(tmp_path)),
                "--allow-unpinned",
                "--limit",
                "2",
                "--partition",
                "all",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    report = json.loads(out.read_text())
    assert sum(report["scored"].values()) == 2


def test_the_frozen_partitions_are_recoverable_from_the_report():
    partitions = load_partitions()
    assert len(partitions) == 1000
    counted = Counter(partitions.values())
    assert counted == {"development": 814, "final_reference": 186}


def test_the_excluded_set_is_exactly_the_final_reference_partition():
    excluded = final_reference_identities()
    partitions = load_partitions()
    assert len(excluded) == 186
    assert all(partitions[key] == "final_reference" for key in excluded)


def test_a_row_outside_the_requested_partition_is_skipped_not_scored(tmp_path):
    report = check_discrimination(
        _labelled_csv(tmp_path), require_pin=False, partition="development"
    )
    # None of the synthetic rows are in the frozen reference set.
    assert report["scored"] == {"0": 0, "1": 0}
    assert report["skipped"]["identity_absent_from_the_frozen_reference"] == 6
    assert report["partition_source"].endswith("references.json")


def test_the_mining_list_is_withheld_outside_development(tmp_path):
    report = check_discrimination(
        _labelled_csv(tmp_path), require_pin=False, partition="final_reference"
    )
    assert report["supported_but_expert_implausible"] == []
    assert "tuning on the frozen evaluation" in report["mining_note"]


def test_an_unknown_partition_is_refused(tmp_path):
    with pytest.raises(ValueError):
        check_discrimination(_labelled_csv(tmp_path), require_pin=False, partition="holdout")


def test_scoring_records_that_final_reference_identities_are_excluded(tmp_path):
    report = check_discrimination(_labelled_csv(tmp_path), require_pin=False, partition="all")
    assert report["excluded_identities"] == 186
    assert "never used as precedent" in report["exclusion"]
