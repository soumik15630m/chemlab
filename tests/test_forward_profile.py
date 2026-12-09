"""The forward round trip as a mandatory check.

Promotion is a policy change, so the default must stay exactly what it was:
these tests pin both the unchanged default encoding and the stronger profile's
effect on disposition.
"""

from __future__ import annotations

from copy import deepcopy

import pytest
from pydantic import ValidationError

from chemlab.adapters.models import ModelService
from chemlab.records import RunConfig, digest
from chemlab.verification import verify

REQUIRED = {"forward_profile": "round-trip-required"}


def _contradicting_forward(lab):
    """A forward model that predicts a different product for the same inputs."""
    _, _, manifest, _, _ = lab
    store = lab[0]
    ref = manifest({"CC(=O)O.CCO": [{"product": "CCOCC"}]}, "forward")
    return ref, ModelService(store, ref)


def test_the_default_profile_does_not_appear_in_the_encoding(lab, ester_route):
    store, config, _, _, forward = lab
    assert "forward_profile" not in config.model_dump(mode="json")
    report = verify(store, ester_route.model_dump(mode="json"), "CCOC(C)=O", config, forward)
    assert report.forward_profile == "auxiliary"
    assert "forward_profile" not in report.model_dump(mode="json")
    assert report.policy == "verification-v1.4"


def test_the_default_report_digest_is_unchanged_by_the_new_field(lab, ester_route):
    store, config, _, _, forward = lab
    report = verify(store, ester_route.model_dump(mode="json"), "CCOC(C)=O", config, forward)
    legacy = {
        key: value
        for key, value in report.model_dump(mode="json").items()
        if key != "forward_profile"
    }
    assert digest(report.model_dump(mode="json")) == digest(legacy)


def test_a_contradicted_round_trip_is_only_advisory_by_default(lab, ester_route):
    store, config, _, _, _ = lab
    ref, forward = _contradicting_forward(lab)
    bound = config.model_copy(update={"forward_manifest": ref})
    report = verify(store, ester_route.model_dump(mode="json"), "CCOC(C)=O", bound, forward)
    assert report.forward_status == "conflict"
    assert report.structural_status == "verified"


def test_a_contradicted_round_trip_rejects_under_the_required_profile(lab, ester_route):
    store, config, _, _, _ = lab
    ref, forward = _contradicting_forward(lab)
    bound = config.model_copy(update={"forward_manifest": ref, **REQUIRED})
    report = verify(store, ester_route.model_dump(mode="json"), "CCOC(C)=O", bound, forward)
    assert report.forward_status == "conflict"
    assert report.structural_status == "rejected"
    assert report.policy == "verification-v1.5"
    assert report.forward_profile == "round-trip-required"
    assert next(c for c in report.checks if c.name == "forward:s0").mandatory is True


def test_a_matching_round_trip_still_verifies_under_the_required_profile(lab, ester_route):
    store, config, _, _, forward = lab
    strict = config.model_copy(update=REQUIRED)
    report = verify(store, ester_route.model_dump(mode="json"), "CCOC(C)=O", strict, forward)
    assert report.structural_status == "verified"
    assert report.forward_status == "consistent"


def test_an_unavailable_forward_model_cannot_verify_under_the_required_profile(lab, ester_route):
    store, config, _, _, _ = lab
    strict = config.model_copy(update=REQUIRED)
    report = verify(store, ester_route.model_dump(mode="json"), "CCOC(C)=O", strict, None)
    # An incomplete mandatory check is unresolved, never a pass.
    assert report.structural_status == "unresolved"
    assert next(c for c in report.checks if c.name == "forward:s0").status == "not_checked"


def test_a_structural_failure_still_reports_rejected_under_the_required_profile(lab, ester_route):
    store, config, _, _, forward = lab
    strict = config.model_copy(update=REQUIRED)
    data = deepcopy(ester_route.model_dump(mode="json"))
    data["root_id"] = "m1"
    report = verify(store, data, "CCOC(C)=O", strict, forward)
    assert report.structural_status == "rejected"


def test_the_required_profile_needs_a_bound_forward_model():
    with pytest.raises(ValidationError) as caught:
        RunConfig(
            backward_manifest="a" * 64,
            forward_manifest=None,
            stock_ref="b" * 64,
            prediction_count=1,
            forward_k=1,
            logical_expansion_limit=1,
            route_limit=1,
            max_depth=1,
            seed=0,
            forward_profile="round-trip-required",
        )
    assert "needs a forward model" in str(caught.value)


def test_the_required_profile_changes_the_run_configuration_identity(lab):
    _, config, _, _, _ = lab
    strict = config.model_copy(update=REQUIRED)
    assert digest(strict.model_dump(mode="json")) != digest(config.model_dump(mode="json"))
    assert strict.model_dump(mode="json")["forward_profile"] == "round-trip-required"
