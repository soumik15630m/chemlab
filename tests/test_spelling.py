"""Adapting the spelling to the checkpoint without adapting the molecule.

The point of the mode is that a Grignard reagent stops being undecidable. The
point of these tests is that nothing else changes: an isotope, a charge or a
stereocentre has no bare spelling, and a bracket that is carrying a hydrogen
count the bare form would not reproduce stays where it is.
"""

from __future__ import annotations

import pytest

from chemlab.adapters.models import ModelService, effective_input
from chemlab.adapters.sdk import UnsupportedInput, validate_tokenization
from chemlab.adapters.spelling import bare_organic_spelling
from chemlab.application import Application
from chemlab.chemistry import require_molecule

#: Input spelling to the spelling a bracket-free vocabulary can read.
RESPELLED = {
    "[CH3][Mg][Br]": "C[Mg]Br",
    "[Br][Mg][c]1ccccc1": "Br[Mg]c1ccccc1",
    "[Cl][Cu][Cl]": "Cl[Cu]Cl",
    "[CH3][Mg+]": "C[Mg+]",
    "[Li][CH3]": "[Li]C",
    "[CH3][Sn]([CH3])[CH3]": "C[Sn](C)C",
    "C=C[CH2][Sn]([CH2]CCC)([CH2]CCC)[CH2]CCC": "C=CC[Sn](CCCC)(CCCC)CCCC",
}

#: Nothing here has a bare spelling, so nothing here may change.
UNTOUCHED = (
    "CCO",
    "c1ccccc1",
    "c1cc[nH]c1",
    "[13CH4]",
    "[O-][N+](=O)c1ccccc1",
    "[NH4+]",
    "[CH3-]",
)


@pytest.mark.parametrize("source", sorted(RESPELLED))
def test_a_bracketed_organic_atom_loses_its_brackets(source):
    assert bare_organic_spelling(source) == RESPELLED[source]


@pytest.mark.parametrize("source", sorted(RESPELLED))
def test_respelling_never_changes_the_species(source):
    respelled = bare_organic_spelling(source)
    assert require_molecule(respelled).canonical_smiles == require_molecule(source).canonical_smiles


@pytest.mark.parametrize("source", UNTOUCHED)
def test_a_bracket_the_molecule_needs_is_left_alone(source):
    assert bare_organic_spelling(source) == source


def test_an_aromatic_nitrogen_hydrogen_keeps_its_bracket():
    """`n` is not `[nH]`: dropping the hydrogen would change the molecule.

    The substitution is attempted and then rejected by the identity check,
    which is the mechanism that makes the whole mode safe.
    """
    assert bare_organic_spelling("c1cc[nH]c1") == "c1cc[nH]c1"
    # Here the bare candidate is not even a molecule, which the identity check
    # treats the same way as one that is a different molecule: discarded.
    with pytest.raises(ValueError):
        require_molecule("c1ccnc1")


def test_a_stereocentre_is_not_respelled_but_its_neighbours_may_be():
    assert bare_organic_spelling("F[C@H]1CCOC[C@@H]1[Zn][Br]") == "F[C@H]1CCOC[C@@H]1[Zn]Br"


def test_respelling_is_idempotent():
    for source in (*RESPELLED, *UNTOUCHED):
        once = bare_organic_spelling(source)
        assert bare_organic_spelling(once) == once


def test_the_respelling_is_what_an_unbracketed_vocabulary_can_read():
    """The reason the mode exists, stated as a test.

    A vocabulary built on bare organic atoms has no token for `[CH3]` or
    `[Br]`. Before respelling the model declines the molecule; after it, the
    same molecule tokenizes cleanly.
    """

    class Tokenizer:
        vocab_dict = {"C": 0, "Br": 1, "[Mg]": 2}

        class regex:
            @staticmethod
            def findall(smiles: str) -> list[str]:
                import re

                return re.findall(r"\[[^\]]*\]|Br|Cl|[A-Za-z]", smiles)

    canonical = require_molecule("C[Mg]Br").canonical_smiles
    assert canonical == "[CH3][Mg][Br]"
    with pytest.raises(UnsupportedInput):
        validate_tokenization(Tokenizer(), canonical, 100)
    validate_tokenization(Tokenizer(), bare_organic_spelling(canonical), 100)


def test_the_mode_is_declared_on_the_manifest_and_changes_the_model_input(lab):
    store, _, manifest, _, _ = lab
    plain = manifest({"[CH3][Mg][Br]": []})
    respelling = manifest({"C[Mg]Br": []}, preprocessing="bare_organic_spelling")
    assert ModelService(store, plain).effective("C[Mg]Br") == "[CH3][Mg][Br]"
    assert ModelService(store, respelling).effective("C[Mg]Br") == "C[Mg]Br"


def test_the_baseline_accepts_respelling_but_still_refuses_stereo_removal(lab):
    store, config, manifest, _, _ = lab
    app = Application(store)
    for mode, allowed in (("bare_organic_spelling", True), ("remove_stereo", False)):
        ref = manifest({"CCOC(C)=O": []}, preprocessing=mode)
        altered = config.model_copy(update={"backward_manifest": ref})
        if allowed:
            assert app.prepare("CCOC(C)=O", altered)
        else:
            with pytest.raises(ValueError) as caught:
                app.prepare("CCOC(C)=O", altered)
            assert "Information-losing" in str(caught.value)


def test_respelling_does_not_move_an_existing_manifest_encoding(lab):
    """The default stays the default, so recorded content addresses do not move."""
    store, _, manifest, _, _ = lab
    ref = manifest({"CCO": []})
    record = store.get(ref, "model_manifest")
    assert record["preprocessing"] == "identity"


def _grignard_route(lab, mode):
    """A one-step route whose product is a molecule the respelling changes.

    The replay backend is keyed on the effective input, so the fixture data is
    keyed on whatever `mode` hands the model - which is the point: the step must
    bind to the input the declared setting produces.
    """
    from chemlab.evidence.checks import import_stock
    from chemlab.records import Occurrence, Route, Step

    store, config, manifest, _, _ = lab
    product = require_molecule("C[Mg]Br").canonical_smiles
    asked = bare_organic_spelling(product) if mode == "bare_organic_spelling" else product
    ref = manifest({asked: [{"precursors": ["CBr", "[Mg]"], "score": 0.9}]}, preprocessing=mode)
    stock = import_stock(store, ["CBr", "[Mg]"], "Grignard stock", "synthetic fixture", "test")
    prediction, _ = ModelService(store, ref).backward(product, 10)
    route = Route(
        root_id="m0",
        molecules=tuple(
            Occurrence(id=f"m{i}", molecule=require_molecule(s))
            for i, s in enumerate([product, "CBr", "[Mg]"])
        ),
        steps=(
            Step(
                id="s0",
                product_id="m0",
                precursor_ids=("m1", "m2"),
                prediction_ref=prediction,
                candidate_index=0,
            ),
        ),
        search_cost=0.10536051565782628,
        source="computational fixture",
    )
    bound = config.model_copy(update={"backward_manifest": ref, "stock_ref": stock})
    return route, bound, product


def test_a_respelled_step_product_binds_to_its_prediction(lab):
    """The molecule the mode exists for, appearing as a product rather than a leaf."""
    from chemlab.verification import verify

    store, *_ = lab
    route, config, product = _grignard_route(lab, "bare_organic_spelling")
    report = verify(store, route.model_dump(mode="json"), product, config)
    assert report.structural_status == "verified"
    binding = next(c for c in report.checks if c.name == "binding:s0")
    assert binding.status == "pass"


def test_the_effective_input_is_one_exact_string_per_manifest(lab):
    """What the binding check now trusts, tested on its own.

    The check re-derives the effective input from the manifest and demands
    exact equality, so it accepts respelling only because the manifest declares
    it - and no other spelling of the same molecule qualifies.
    """
    from chemlab.records import ModelManifest

    store, _, manifest, _, _ = lab
    product = require_molecule("C[Mg]Br").canonical_smiles
    for mode, expected in (("identity", product), ("bare_organic_spelling", "C[Mg]Br")):
        ref = manifest({expected: []}, preprocessing=mode)
        declared = ModelManifest.model_validate(store.get(ref, "model_manifest"))
        assert effective_input(declared, product) == expected
        for other in ("[CH3][Mg]Br", "C[Mg][Br]", "[CH3][Mg][Cl]"):
            assert effective_input(declared, product) != other


def test_a_tampered_effective_input_never_reaches_verified(lab):
    """Defence in depth, and honest about which guard fires.

    Rewriting the recorded input moves the prediction's content address, so the
    adapter-boundary check refuses it before the comparison is reached. The
    comparison matters for records that are genuinely adapter-produced, which
    is the respelled case above.
    """
    from chemlab.verification import verify

    store, *_ = lab
    route, config, product = _grignard_route(lab, "bare_organic_spelling")
    data = route.model_dump(mode="json")
    tampered = store.get(data["steps"][0]["prediction_ref"], "prediction")
    tampered["effective_input"] = "[CH3][Mg][Cl]"
    data["steps"][0]["prediction_ref"] = store.put("prediction", tampered)
    report = verify(store, data, product, config)
    assert report.structural_status != "verified"
    binding = next(c for c in report.checks if c.name == "binding:s0")
    assert binding.status == "error"
    assert "adapter boundary" in binding.reason


@pytest.mark.parametrize("forged", ["[CH3][Mg]Br", "C[Mg][Br]"])
def test_a_spelling_the_setting_would_never_emit_does_not_bind(lab, forged):
    """The same molecule, written a way this manifest does not produce.

    Provenance alone cannot catch this: the record is registered inside the
    adapter boundary, as one written by another build of the adapter would be.
    What refuses it is that the check re-derives the effective input from the
    declared setting instead of accepting any identity-equal string.
    """
    from chemlab.verification import verify

    store, *_ = lab
    route, config, product = _grignard_route(lab, "bare_organic_spelling")
    data = route.model_dump(mode="json")
    record = store.get(data["steps"][0]["prediction_ref"], "prediction")
    assert require_molecule(forged).canonical_smiles == product
    record["effective_input"] = forged
    ref = store.put("prediction", record)
    with store.connect() as conn:
        conn.execute("INSERT OR IGNORE INTO adapter_predictions VALUES (?)", (ref,))
    data["steps"][0]["prediction_ref"] = ref
    report = verify(store, data, product, config)
    assert report.structural_status == "rejected"
    binding = next(c for c in report.checks if c.name == "binding:s0")
    assert binding.status == "fail"


def test_the_binding_change_carries_its_own_policy_version(lab):
    """A report cannot claim a label whose meaning it no longer has.

    `verification-v1.2` rejected a respelled step product. This one accepts it,
    so it is v1.4, and the round-trip profile moves with it.
    """
    from chemlab.verification import verify

    store, *_ = lab
    route, config, product = _grignard_route(lab, "bare_organic_spelling")
    data = route.model_dump(mode="json")
    assert verify(store, data, product, config).policy == "verification-v1.4"
    strict = config.model_copy(update={"forward_profile": "round-trip-required"})
    assert verify(store, data, product, strict).policy == "verification-v1.5"


def test_every_report_path_carries_the_same_policy(lab):
    """Including the one taken before a route can even be hashed."""
    from chemlab.verification import verify

    store, config, *_ = lab
    unhashable = {"steps": [object()]}
    report = verify(store, unhashable, "CCOC(C)=O", config)
    assert report.structural_status == "rejected"
    assert report.policy == "verification-v1.4"
