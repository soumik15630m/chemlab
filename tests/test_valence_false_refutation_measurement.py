"""The promotion-gate instrument: Valence's refuting rules on reported reactions.

The number this produces decides whether a refuting rule may ever become
mandatory, so what matters is that it cannot flatter the rules: a crash is not
a pass, a corpus row the rule refutes is counted even when the row is the thing
at fault, and the sampled rows are the same rows on a rerun.

Expected refutation counts here are established from the chemistry, not from
the script: a bicyclo[2.2.1] bridgehead alkene cannot exist and a benzene ring
cannot supply fluorine, so those rows must be refuted; an esterification must
not be.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from valence.ruleset import MAX_FALSE_REFUTATION

from scripts.measure_valence_false_refutation import (
    MAX_EXAMPLES,
    RULES,
    describe,
    measure,
    sample,
)

# One row per case, so a stride of one examines all of them in order.
ROWS = [
    # Clean: an esterification. No rule may refute it.
    ("lowe", 1, "CCOC(C)=O", ["CCO", "CC(=O)O"], None),
    # Clean: an amide coupling.
    ("lowe", 2, "CC(=O)NCc1ccccc1", ["CC(=O)O", "NCc1ccccc1"], None),
    # L2 must refute: a bridgehead alkene in a six-atom cycle cannot exist.
    ("lowe", 3, "CCO", ["C1=C2CCC1CC2"], None),
    # L1 must refute: no listed precursor supplies fluorine.
    ("lowe", 4, "Fc1ccccc1", ["c1ccccc1"], None),
    # Carries an extraction error, so it is outside the clean set entirely.
    ("lowe", 5, "CCO", ["C1=C2CCC1CC2"], "unparseable"),
    # No precursors, so no transformation is claimed and the row is skipped.
    ("lowe", 6, "CCO", [], None),
]


@pytest.fixture
def library(tmp_path: Path) -> Path:
    path = tmp_path / "reactions.sqlite3"
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE records (source TEXT, row_number INTEGER, raw TEXT, "
        "reaction_key TEXT, product TEXT, precursors TEXT, payload TEXT, error TEXT)"
    )
    con.executemany(
        "INSERT INTO records (rowid, source, row_number, raw, reaction_key, product, "
        "precursors, payload, error) VALUES (?, ?, ?, '', '', ?, ?, '{}', ?)",
        [
            (index, source, row, product, json.dumps(precursors), error)
            for index, (source, row, product, precursors, error) in enumerate(ROWS, start=1)
        ],
    )
    con.commit()
    con.close()
    return path


def test_the_sample_skips_rows_carrying_an_extraction_error(library: Path):
    rows = list(sample(library, stride=1, limit=100))
    assert [row[1] for row in rows] == [1, 2, 3, 4, 6]


def test_the_sample_is_the_same_rows_on_a_rerun(library: Path):
    assert list(sample(library, stride=1, limit=100)) == list(sample(library, stride=1, limit=100))


def test_the_stride_selects_every_nth_row_deterministically(library: Path):
    assert [row[1] for row in sample(library, stride=2, limit=100)] == [2, 4, 6]
    assert [row[1] for row in sample(library, stride=3, limit=100)] == [3, 6]


def test_a_stride_below_one_is_refused(library: Path):
    with pytest.raises(ValueError):
        list(sample(library, stride=0, limit=10))


def test_the_limit_truncates_the_sample(library: Path):
    assert [row[1] for row in sample(library, stride=1, limit=2)] == [1, 2]


def test_a_row_claiming_no_transformation_is_not_examined(library: Path):
    # Five clean rows, one of which has no precursors.
    assert measure(library, stride=1, limit=100)["examined"] == 4


def test_each_rule_refutes_exactly_the_row_it_should(library: Path):
    report = measure(library, stride=1, limit=100)
    counts = {name: report["rules"][name]["refutations"] for name in RULES}
    assert counts == {"L1.balance.deficit": 1, "L2.structure.isolable": 1}
    assert [r["errors"] for r in report["rules"].values()] == [0, 0]


def test_the_refuted_rows_are_named_so_a_refutation_can_be_read(library: Path):
    report = measure(library, stride=1, limit=100)
    isolable = report["rules"]["L2.structure.isolable"]["examples"]
    assert [e["row"] for e in isolable] == [3]
    assert "C1=C2CCC1CC2" in isolable[0]["claim"]
    deficit = report["rules"]["L1.balance.deficit"]["examples"]
    assert [e["row"] for e in deficit] == [4]


def test_the_clean_rows_are_not_refuted(library: Path):
    report = measure(library, stride=1, limit=100)
    refuted = {e["row"] for r in report["rules"].values() for e in r["examples"] if "row" in e}
    assert refuted.isdisjoint({1, 2})


def test_a_refutation_raises_the_bound_above_the_ceiling_on_a_small_sample(library: Path):
    report = measure(library, stride=1, limit=100)
    for name, result in report["rules"].items():
        assert result["upper_bound_95"] > MAX_FALSE_REFUTATION, name
        assert result["clears_ceiling"] is False, name


def test_a_clean_sample_still_does_not_clear_the_ceiling_when_it_is_too_small(library: Path):
    # Rows 1 and 2 only: nothing is refuted, and four samples cannot bound a
    # rate at 0.004. A clean run on a small sample is not a guarantee.
    report = measure(library, stride=1, limit=2)
    for name, result in report["rules"].items():
        assert result["refutations"] == 0, name
        assert result["clears_ceiling"] is False, name
    assert report["clean_sample_needed"] == 748


def test_a_rule_that_crashes_is_counted_as_an_error_and_never_as_a_pass(
    library: Path, monkeypatch: pytest.MonkeyPatch
):
    def explode(product, precursors, **_):
        raise RuntimeError("no")

    monkeypatch.setitem(RULES, "L2.structure.isolable", explode)
    report = measure(library, stride=1, limit=100)
    result = report["rules"]["L2.structure.isolable"]
    assert result["errors"] == 4
    assert result["refutations"] == 0
    assert result["clears_ceiling"] is False
    assert all(e["kind"] == "error" for e in result["examples"])


def test_the_examples_are_capped_but_the_counts_are_not(library: Path, monkeypatch):
    many = ROWS[2:3] * (MAX_EXAMPLES + 5)
    monkeypatch.setattr(
        "scripts.measure_valence_false_refutation.sample",
        lambda *_args, **_kwargs: iter(
            [(s, i, p, tuple(pre)) for i, (s, _, p, pre, _) in enumerate(many, start=1)]
        ),
    )
    result = measure(library, stride=1, limit=100)["rules"]["L2.structure.isolable"]
    assert result["refutations"] == MAX_EXAMPLES + 5
    assert len(result["examples"]) == MAX_EXAMPLES


def test_the_report_records_the_ruleset_it_measured(library: Path):
    report = measure(library, stride=1, limit=100)
    assert report["ruleset_version"].startswith("valence-ruleset-")
    assert report["ceiling"] == MAX_FALSE_REFUTATION
    assert "lowe reported reactions" in report["reference_set"]


def test_the_summary_states_whether_the_ceiling_was_cleared(library: Path):
    lines = describe(measure(library, stride=1, limit=100))
    assert len(lines) == len(RULES)
    assert all("over the ceiling" in line for line in lines)
