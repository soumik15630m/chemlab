"""Contract tests at the Valence boundary.

No dependency is exempt from contract tests because it is external. What is
checked here is the behaviour this repository relies on: which findings may
contradict, that scope text survives translation, and that real chemistry is
not newly contradicted.
"""

from __future__ import annotations

import pytest

from chemlab.adapters import valence_boundary
from chemlab.evidence.chemical_checks import POLICY, assess_reaction

# Reported chemistry. The new obligations may not contradict any of these.
REAL = {
    "esterification": ("CCOC(C)=O", ("CCO", "CC(=O)O")),
    "amide_coupling": ("CNC(C)=O", ("CC(=O)O", "CN")),
    "boc_deprotection": ("NCc1ccccc1", ("CC(C)(C)OC(=O)NCc1ccccc1",)),
    "suzuki_coupling": ("Cc1ccccc1-c1ccccc1", ("Cc1ccccc1Br", "OB(O)c1ccccc1")),
    "buchwald_amination": ("CNc1ccccc1", ("Brc1ccccc1", "CN")),
    "ketone_reduction": ("CC(O)c1ccccc1", ("CC(=O)c1ccccc1",)),
    "ester_hydrolysis": ("OC(=O)CCC(=O)O", ("CCOC(=O)CCC(=O)OCC",)),
    "nitrile_reduction": ("NCc1ccccc1", ("N#Cc1ccccc1",)),
    "williamson_ether": ("CCOc1ccccc1", ("Oc1ccccc1", "CCBr")),
}

NEWLY_CONTRADICTED = {
    "fluorine_from_nowhere": (("Fc1ccccc1", ("c1ccccc1",)), "element_sourcing"),
    "sulfur_from_nowhere": (("c1ccsc1", ("C=CC=C",)), "element_sourcing"),
    "cyclobutadiene_product": (("C1=CC=C1", ("C=CC=C",)), "structural_isolability"),
    "anti_bredt_product": (("C1=C2CCC1CC2", ("C1CC2CCC1CC2",)), "structural_isolability"),
    "cycloheptyne_product": (("C1CCC#CCC1", ("C1CCCCCC1",)), "structural_isolability"),
}


def test_the_pinned_boundary_matches_the_installed_engine():
    valence_boundary.verify_boundary()
    recorded = valence_boundary.provenance()
    assert recorded["boundary_version"] == valence_boundary.PINNED_BOUNDARY
    assert recorded["ruleset_version"].startswith("valence-ruleset-0.")


def test_a_boundary_mismatch_is_refused_rather_than_interpreted(monkeypatch):
    monkeypatch.setattr(valence_boundary, "PINNED_BOUNDARY", "valence-verdict-v999")
    with pytest.raises(valence_boundary.BoundaryError):
        valence_boundary.verify_boundary()


def test_a_major_ruleset_bump_is_refused(monkeypatch):
    monkeypatch.setattr(valence_boundary, "PINNED_RULESET_MAJOR", "1")
    with pytest.raises(valence_boundary.BoundaryError):
        valence_boundary.verify_boundary()


def test_only_two_findings_may_contradict():
    assert valence_boundary.CONTRADICTING == frozenset(
        {"element_sourcing", "structural_isolability"}
    )


def test_an_unfound_mechanism_can_never_contradict():
    result = valence_boundary.assess("Cc1ccccc1-c1ccccc1", ("Cc1ccccc1Br", "OB(O)c1ccccc1"))
    assert result["checks"]["elementary_mechanism"]["status"] == "unknown"
    assert valence_boundary.contradictions(result) == []


def test_an_open_stoichiometry_can_never_contradict():
    result = valence_boundary.assess("NCc1ccccc1", ("CC(C)(C)OC(=O)NCc1ccccc1",))
    assert result["checks"]["stoichiometric_closure"]["status"] == "observed"
    assert valence_boundary.contradictions(result) == []


def test_scope_text_survives_translation():
    result = valence_boundary.assess("Fc1ccccc1", ("c1ccccc1",))
    entry = result["checks"]["element_sourcing"]
    assert entry["status"] == "fail"
    assert "omittable set" in entry["scope"]
    assert entry["derivation"]


def test_the_assessment_is_content_addressed_and_feasibility_stays_unresolved():
    result = valence_boundary.assess("CCOC(C)=O", ("CCO", "CC(=O)O"))
    assert len(result["assessment_digest"]) == 64
    assert result["chemical_feasibility"] == "unresolved"
    assert result["coverage"]["rules_evaluated"] >= 7


def test_an_uninterpretable_input_is_an_error_not_a_contradiction():
    result = valence_boundary.assess("not_a_molecule", ("CCO",))
    assert result["status"] == "error"
    assert valence_boundary.contradictions(result) == []


@pytest.mark.parametrize("label", sorted(REAL))
def test_reported_chemistry_is_not_newly_contradicted(label):
    product, precursors = REAL[label]
    result = assess_reaction(product, precursors)
    assert result["external_contradictions"] == [], label
    assert result["evidence_outcome"] != "contradiction", label


@pytest.mark.parametrize("label", sorted(NEWLY_CONTRADICTED))
def test_impossible_claims_are_contradicted_with_a_named_cause(label):
    (product, precursors), cause = NEWLY_CONTRADICTED[label]
    result = assess_reaction(product, precursors)
    assert result["evidence_outcome"] == "contradiction", label
    assert cause in result["external_contradictions"], label
    assert result["checks"][cause]["derivation"]


def test_the_policy_records_the_external_engine_and_its_new_obligations():
    assert POLICY["version"] == "reaction-evidence-obligations-v4"
    assert POLICY["external_engine"]["boundary_version"] == "valence-verdict-v1"
    for key in (
        "structural_isolability",
        "stoichiometric_closure",
        "mapped_product_provenance",
        "elementary_mechanism",
        "skeleton_provenance",
        "precursor_roles",
    ):
        assert key in POLICY


def test_mapped_product_provenance_is_reported_when_a_map_is_available():
    mapped = "[cH:1]1[cH:2][cH:3][cH:4][cH:5][cH:6]1>>[CH3:7][c:1]1[cH:2][cH:3][cH:4][cH:5][cH:6]1"
    result = valence_boundary.assess("Cc1ccccc1", ("c1ccccc1",), mapped_reaction=mapped)
    entry = result["checks"]["mapped_product_provenance"]
    assert entry["status"] == "fail"
    assert entry["observations"]["unsourced_product_maps"] == [7]


def test_counting_alone_does_not_contradict_an_invented_carbon():
    """Documented limitation: a carbon-shedding by-product looks the same.

    Boc deprotection genuinely loses carbon to unlisted by-products, so a closed
    balance cannot be required. Catching toluene-from-benzene needs an atom map.
    """
    result = assess_reaction("Cc1ccccc1", ("c1ccccc1",))
    assert result["external_contradictions"] == []
    assert result["checks"]["stoichiometric_closure"]["status"] == "observed"


def test_skeleton_provenance_reaches_chemlab_with_its_formed_bonds():
    # A Suzuki coupling forms exactly the biaryl bond; both aryl fragments survive.
    result = valence_boundary.assess(
        "CCOC(=O)c1ccc(-c2ccccc2)cc1", ("CCOC(=O)c1ccc(Br)cc1", "OB(O)c1ccccc1")
    )
    entry = result["checks"]["skeleton_provenance"]
    assert entry["status"] == "observed"
    assert len(entry["observations"]["formed_bonds"]) == 1
    assert entry["observations"]["atoms_unsourced"] == []
    assert entry["observations"]["settings"]["bond_compare"] == "CompareOrderExact"


def test_a_listed_reagent_is_reported_as_contributing_nothing():
    result = valence_boundary.assess("CC(=O)Nc1ccccc1", ("CC(=O)Cl", "Nc1ccccc1", "CCN(CC)CC"))
    entry = result["checks"]["precursor_roles"]
    assert entry["status"] == "observed"
    assert entry["observations"]["non_contributing"] == ["CCN(CC)CC"]


def test_an_entirely_unsourced_skeleton_is_reported_but_never_contradicts():
    """Bond formation is what a reaction does, so this check cannot refute.

    The step is nonsense - an indole from ethanol - and the finding says so
    loudly, but the contradiction has to come from a rule that is sound without
    a condition model, not from counting formed bonds.
    """
    result = assess_reaction("c1ccc2[nH]ccc2c1", ("CCO",))
    entry = result["checks"]["skeleton_provenance"]
    assert entry["status"] == "observed"
    assert entry["observations"]["new_rings"] == 2
    assert "skeleton_provenance" not in valence_boundary.CONTRADICTING
    assert "precursor_roles" not in valence_boundary.CONTRADICTING
    assert "skeleton_provenance" not in result["external_contradictions"]


@pytest.mark.parametrize("label", sorted(REAL))
def test_the_recorded_engine_outcome_for_reported_chemistry_is_consistent(label):
    """The assertion whose absence let an upstream defect through.

    For four Valence commits `assess_reaction` ran a mixture rule by the
    reaction convention; the resulting TypeError was recorded as an `error`
    verdict and `error` outranks `consistent`, so every clean reaction came back
    `error`. It never reached a ChemLab gate - the rule is not in `REPORTED`,
    the adapter's own status does not depend on the engine outcome, and nothing
    here reads the recorded one - so no evidence outcome or disposition was
    wrong. But it was recorded in provenance, and nothing on this side noticed.
    """
    product, precursors = REAL[label]
    result = valence_boundary.assess(product, precursors)
    assert result["status"] == "observed", label
    assert result["outcome"] == "consistent", label
    errored = {name for name, e in result["checks"].items() if e["status"] == "error"}
    assert errored == set(), label


def test_no_translated_check_reports_a_rule_this_adapter_cannot_call():
    """Every reported rule must take the reaction convention the adapter uses."""
    import valence
    from valence.ruleset import RULES

    assert valence.RULESET_VERSION.startswith("valence-ruleset-0.")
    for rule_id in valence_boundary.REPORTED:
        assert RULES.rule(rule_id).subject in ("reaction", "species"), rule_id


def test_the_optional_physical_layer_stays_out_of_this_boundary():
    """Recorded in docs/dependency-adaptations.md; asserted rather than trusted.

    ChemLab does not install xtb and does not want it. L4 is optional upstream
    and `valence_boundary.assess` names no layer.
    """
    import json

    result = valence_boundary.assess("CCOC(C)=O", ("CCO", "CC(=O)O"))
    assert "L4" not in result["coverage"]["layers_run"]
    assert "xtb" not in json.dumps(result).lower()


def test_a_promoted_rule_upstream_changes_no_contradiction_here():
    """Valence promoted two refuting rules to mandatory on 2026-12-10.

    `mandatory` means a consumer may treat the refutation as decisive. ChemLab's
    verification has its own separate notion of a mandatory check and does not
    consult this one, so the re-pin must be behaviour-preserving: the same
    findings contradict, and nothing new does.
    """
    from valence.ruleset import RULES

    promoted = {r.id for r in RULES.ordered() if r.promotion == "mandatory"}
    assert promoted == {"L1.balance.deficit", "L2.structure.isolable"}
    assert {valence_boundary.REPORTED[r] for r in promoted} == valence_boundary.CONTRADICTING

    for label, (claim, cause) in NEWLY_CONTRADICTED.items():
        result = assess_reaction(*claim)
        assert result["external_contradictions"] == [cause], label


# --- the measured bound, carried with the finding ----------------------------


@pytest.mark.parametrize("label", sorted(NEWLY_CONTRADICTED))
def test_a_contradicting_finding_carries_the_bound_that_licensed_it(label):
    """Both contradicting checks come from rules Valence has measured."""
    (product, precursors), cause = NEWLY_CONTRADICTED[label]
    entry = valence_boundary.assess(product, precursors)["checks"][cause]
    assert entry["status"] == "fail", label
    bound = entry["false_refutation_bound"]
    assert 0.0 < bound <= 0.004, label
    assert "lowe" in entry["false_refutation_reference_set"], label


def test_the_bound_is_the_one_the_engine_measured_not_a_number_of_ours():
    from valence.ruleset import RULES

    entry = valence_boundary.assess("Fc1ccccc1", ("c1ccccc1",))["checks"]["element_sourcing"]
    upstream = RULES.rule("L1.balance.deficit")
    assert entry["false_refutation_bound"] == upstream.error_rate
    assert entry["false_refutation_reference_set"] == upstream.reference_set


@pytest.mark.parametrize("label", sorted(REAL))
def test_a_finding_that_is_not_a_refutation_carries_no_bound(label):
    """A false-refutation rate says nothing about a consistency or an observation."""
    product, precursors = REAL[label]
    for name, entry in valence_boundary.assess(product, precursors)["checks"].items():
        if entry["valence_kind"] == "refutation":
            continue
        assert "false_refutation_bound" not in entry, (label, name)
        assert "false_refutation_reference_set" not in entry, (label, name)


def test_an_unmeasured_rules_finding_carries_no_bound():
    """`mapped_product_provenance` can refute and has never been measured.

    Its absence here is the point: the bound marks the measured rules out from
    the rest, so carrying one unconditionally would destroy the distinction.
    """
    from valence.ruleset import RULES

    assert RULES.rule("L1.provenance.atom_map").promotion == "advisory"
    mapped = "[cH:1]1[cH:2][cH:3][cH:4][cH:5][cH:6]1>>[CH3:7][c:1]1[cH:2][cH:3][cH:4][cH:5][cH:6]1"
    result = valence_boundary.assess("Cc1ccccc1", ("c1ccccc1",), mapped_reaction=mapped)
    entry = result["checks"]["mapped_product_provenance"]
    assert "false_refutation_bound" not in entry


def test_the_bound_changes_no_status_and_no_contradiction():
    """It qualifies a finding. It does not decide one, and no threshold reads it."""
    for (product, precursors), cause in NEWLY_CONTRADICTED.values():
        result = assess_reaction(product, precursors)
        assert result["external_contradictions"] == [cause]
        assert result["evidence_outcome"] == "contradiction"
    for product, precursors in REAL.values():
        result = assess_reaction(product, precursors)
        assert result["external_contradictions"] == []
        assert result["evidence_outcome"] != "contradiction"


def test_the_policy_says_what_the_bound_is_and_is_not():
    """Recorded so a reader cannot take it for a feasibility probability."""
    text = POLICY["false_refutation_bound"]
    assert "never a probability about the chemistry" in text
    assert "not an acceptance input" in text


def test_the_bound_is_bound_into_the_policy_hash_through_the_engine_version():
    """A promotion upstream moves the ruleset version, which is in the policy.

    So a report carrying these bounds cannot be replayed under a policy that
    did not have them.
    """
    from chemlab.records import digest

    assert POLICY["external_engine"]["ruleset_version"] == "valence-ruleset-0.8.0"
    older = dict(
        POLICY,
        external_engine=dict(POLICY["external_engine"], ruleset_version="valence-ruleset-0.7.0"),
    )
    assert digest(POLICY) != digest(older)
