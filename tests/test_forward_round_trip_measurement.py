"""The A2 measurement: may a required forward round trip become mandatory?

The inference half of this script needs a multi-gigabyte checkpoint and runs in
a container, so what is tested here is everything that decides the answer
without the model: the pinning of the labelled set, the registration of the
checkpoint, and the arithmetic of the gate itself.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from valence.ruleset import MAX_FALSE_REFUTATION

from scripts.measure_forward_round_trip import (
    PARTITION,
    TOP_K,
    gate,
    measure,
    register_forward_model,
)


def test_the_declared_parameters_are_the_checkpoints_own():
    # Beam size 10 in the registered decoding settings; anything else would be
    # a top-k chosen after seeing the outcome.
    assert TOP_K == 10
    assert PARTITION == "development"


def test_an_unpinned_labelled_set_cannot_be_measured(tmp_path):
    path = tmp_path / "labelled.csv"
    path.write_text("reaction_smiles,expert_score\nCCO>>CC=O,1\n")
    with pytest.raises(ValueError) as caught:
        measure(path, store_root=tmp_path / "store", models=tmp_path / "models")
    assert "not the pinned reference set" in str(caught.value)


def test_a_changed_checkpoint_license_stops_the_run(tmp_path):
    models = tmp_path / "models"
    models.mkdir()
    (models / "checker-source.json").write_text(
        json.dumps({"title": "ForwardChimera", "license": {"name": "CC-BY-NC-4.0"}})
    )
    with pytest.raises(ValueError) as caught:
        register_forward_model(None, models)  # type: ignore[arg-type]
    assert "license changed" in str(caught.value)


def test_zero_failures_on_the_development_sample_does_not_clear_the_ceiling():
    """The result this measurement most plausibly produces, and must not over-read."""
    decision = gate(0, 406)
    assert decision["observed_rate"] == 0.0
    assert decision["upper_bound_95"] == pytest.approx(0.00735, abs=1e-5)
    assert decision["ceiling"] == MAX_FALSE_REFUTATION
    assert decision["clears_the_ceiling"] is False
    assert decision["required_clean_sample"] == 748


def test_the_sample_the_gate_asks_for_is_the_sample_that_clears_it():
    needed = gate(0, 406)["required_clean_sample"]
    assert gate(0, needed)["clears_the_ceiling"] is True
    assert gate(0, needed - 1)["clears_the_ceiling"] is False


def test_one_failure_undoes_a_sample_that_would_otherwise_pass():
    needed = gate(0, 406)["required_clean_sample"]
    decision = gate(1, needed)
    assert decision["observed_rate"] == pytest.approx(1 / needed, abs=1e-5)
    assert decision["upper_bound_95"] > MAX_FALSE_REFUTATION
    assert decision["clears_the_ceiling"] is False


def test_the_bound_is_reported_beside_the_rate_never_instead_of_it():
    decision = gate(2, 406)
    # 2/406 is 0.0049, already over the ceiling; the bound is far higher still.
    assert decision["observed_rate"] == pytest.approx(0.00493, abs=1e-5)
    assert decision["upper_bound_95"] > decision["observed_rate"]
    assert decision["fails_on_plausible"] == 2
    assert decision["sample"] == 406


def test_an_empty_sample_is_unresolved_not_a_pass():
    decision = gate(0, 0)
    assert decision["upper_bound_95"] is None
    assert decision["observed_rate"] is None
    assert decision["clears_the_ceiling"] is False


def test_the_script_keeps_the_model_claim_separate_from_the_chemical_one():
    text = Path("scripts/measure_forward_round_trip.py").read_text(encoding="ascii")
    assert "evidence about the model, not about the reaction" in text
    assert "under no stated conditions" in text
