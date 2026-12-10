"""Re-spell a molecule for a checkpoint whose vocabulary never saw brackets.

RDKit writes `[CH3][Mg][Br]` for the molecule a corpus spells `C[Mg]Br`. The
two strings denote the same species - same graph, same InChI - but a tokenizer
built on the second has no token for `[CH3]` or `[Br]`, so the model declines
an ordinary Grignard reagent.

The spelling is therefore adapted to the model, and never the molecule to the
spelling. Each substitution is applied on its own and kept only if the whole
string still parses back to the identical canonical form, so identity-v1
decides every step and a substitution that would change the species is
discarded rather than reasoned about.
"""

from __future__ import annotations

import re

from chemlab.chemistry import require_molecule

#: Elements SMILES can write without brackets, aromatic forms included.
BARE_WRITABLE: frozenset[str] = frozenset(
    {"B", "C", "N", "O", "P", "S", "F", "Cl", "Br", "I", "b", "c", "n", "o", "p", "s"}
)

#: A bracket atom: SMILES forbids nesting, so this cannot span two atoms.
_BRACKET = re.compile(r"\[[^\]]*\]")

#: isotope, element, chirality, hydrogens, charge, atom map - in SMILES order.
_ATOM = re.compile(
    r"^\[(?P<isotope>\d+)?(?P<element>[A-Za-z][a-z]?)"
    r"(?P<chirality>@{1,2}[A-Za-z0-9]*)?"
    r"(?P<hydrogens>H\d*)?"
    r"(?P<charge>[+-]\d*|[+-]+)?"
    r"(?P<map>:\d+)?\]$"
)


def _bare(token: str) -> str | None:
    """The unbracketed spelling of a bracket atom, when there is one.

    Anything the bracket is actually carrying - an isotope, a charge, stereo, a
    map number - has no bare form, so those tokens are left alone. A hydrogen
    count may be dropped only because the caller re-checks identity afterwards.
    """
    found = _ATOM.match(token)
    if found is None:
        return None
    if found.group("isotope") or found.group("charge") or found.group("map"):
        return None
    if found.group("chirality"):
        return None
    element = found.group("element")
    if element not in BARE_WRITABLE:
        return None
    return element


def bare_organic_spelling(canonical: str) -> str:
    """Drop brackets the species does not need, proving identity at every step.

    Returns `canonical` unchanged when nothing can be dropped. The result is
    always a string that parses to the same molecule as the input.
    """
    identity = require_molecule(canonical).canonical_smiles
    current = canonical
    position = 0
    while True:
        found = _BRACKET.search(current, position)
        if found is None:
            return current
        replacement = _bare(found.group(0))
        if replacement is None:
            position = found.end()
            continue
        candidate = current[: found.start()] + replacement + current[found.end() :]
        try:
            same = require_molecule(candidate).canonical_smiles == identity
        except Exception:
            # An unparseable candidate is simply not a spelling of this molecule.
            same = False
        if same:
            current = candidate
            position = found.start() + len(replacement)
        else:
            position = found.end()
