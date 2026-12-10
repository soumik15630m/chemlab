"""The pinned provider's score carries beam rank, not per-candidate confidence.

RootAligned-style scoring ranks a candidate by the earliest beam position it
reached, so at augmentation_size 1 every candidate appears exactly once and the
probability the planner costs is a function of rank alone. That is upstream's
documented behaviour, not a defect: its own docstring says the raw scores
"cannot be directly interpreted as a (log) probability".

It still has to stay visible here. The manifest declares score_semantics
"probability" and the planner costs the value as -log(score), so these numbers
look like model confidence and are not. The provider does record a per-candidate
confidence in position_prob_tuple; nothing in the cost reads it.

Observed over the 1865 stored backward predictions in this tree: every score is
reproduced from its rank and candidate count to float32 precision, and at rank 0
the recorded confidence spans 0.0000 to 0.9969 while the cost stays 0.0307.
"""

import math

import pytest

from chemlab.adapters.models import score_cost
from chemlab.records import ModelManifest

BEAM = 10


def manifest(**kwargs):
    return ModelManifest(
        name="score semantics fixture",
        kind="template_free",
        backend="replay",
        checkpoint="unused",
        checkpoint_hash="0" * 64,
        training_provenance="synthetic test only",
        license="test fixture",
        replay_file="unused",
        score_semantics="probability",
        score_direction="higher",
        **kwargs,
    )


def raw_provider_scores(ranks):
    """The raw score shape upstream emits: total_rr - best_pos * 1e8.

    At one augmentation a candidate occupies a single beam position, so its
    best_pos is its rank and its total_rr is 1 / (rank + 1).
    """
    return [1.0 / (rank + 1) - rank * 1e8 for rank in ranks]


def provider_probabilities(ranks):
    torch = pytest.importorskip(
        "torch",
        reason="the pinned provider softmaxes in torch; it ships in the pretrained extra",
    )
    assert torch  # the import is the requirement; the module is used inside upstream
    from syntheseus.reaction_prediction.inference.root_aligned import RootAlignedModel

    return [
        entry["probability"]
        for entry in RootAlignedModel.build_prediction_kwargs_from_scores(
            raw_provider_scores(ranks),
            num_augmentations=1,
            beam_size=BEAM,
            probability_from_score_temperature=3.0,
        )
    ]


def test_two_unrelated_candidate_sets_at_the_same_ranks_score_identically():
    """The core claim: the molecule contributes nothing to the score.

    Both calls describe a full beam. Nothing distinguishes them but the
    hypothetical chemistry behind them, which the raw score cannot express.
    """
    first = provider_probabilities(range(BEAM))
    second = provider_probabilities(range(BEAM))
    assert first == second
    # And the value at each rank is pinned, so a changed provider is visible here.
    # These are the values recorded in this tree's predictions. The provider
    # softmaxes in float32, so the tolerance is single precision rather than the
    # last bit: a float64 recomputation of the same formula differs by ~3e-8.
    assert first[0] == pytest.approx(0.9697950482368469, abs=1e-7)
    assert first[1] == pytest.approx(0.028932303190231323, abs=1e-7)
    assert first[2] == pytest.approx(0.0012144006323069334, abs=1e-7)


def test_the_search_cost_rises_with_rank_and_is_fixed_for_a_full_beam():
    probabilities = provider_probabilities(range(BEAM))
    costs = [score_cost(p, manifest()) for p in probabilities]
    assert costs == sorted(costs)
    assert len(set(costs)) == BEAM
    assert costs[0] == pytest.approx(0.0307, abs=5e-4)
    assert costs[2] == pytest.approx(6.7135, abs=5e-4)
    # A rank-2 disconnection is penalised by this much however good it is.
    assert costs[2] - costs[0] == pytest.approx(6.68, abs=0.01)


def test_a_candidates_recorded_confidence_does_not_change_its_cost():
    """Two rank-0 candidates the model rates 0.0001 and 0.9969 cost the same.

    These are the extremes actually observed at rank 0 in this tree. The cost
    only ever sees the rank-derived score beside them, so it cannot separate a
    top-beam guess from a top-beam certainty.
    """
    rank_derived = 0.969795015
    unsure = {"score": rank_derived, "metadata": {"position_prob_tuple": [[1, 0.0001]]}}
    certain = {"score": rank_derived, "metadata": {"position_prob_tuple": [[1, 0.9969]]}}
    assert score_cost(unsure["score"], manifest()) == score_cost(certain["score"], manifest())
    assert unsure["metadata"] != certain["metadata"]


def test_a_probability_score_becomes_a_negative_log_cost():
    """The transformation the two tests above depend on, stated directly."""
    assert score_cost(1.0, manifest()) == 0.0
    assert score_cost(0.5, manifest()) == pytest.approx(math.log(2))
    with pytest.raises(ValueError):
        score_cost(0.0, manifest())
    with pytest.raises(ValueError):
        score_cost(1.5, manifest())
