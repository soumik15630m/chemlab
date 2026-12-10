"""Reported patent reactions offered as search steps, ahead of any model call.

A reaction here is a preserved claim in an immutable library, bound to its source
row. Offering it to the planner states that a preparation of this product was
reported, not that it works. Chemical feasibility stays unresolved, and the
verifier re-reads the original row rather than trusting this adapter.
"""

from __future__ import annotations

from typing import Any

from syntheseus import Bag
from syntheseus import Molecule as SMolecule

from chemlab.adapters.models import DeterministicReaction

# One declared cost for every reported step. Deliberately flat: duplicate patents
# are not independent confirmations, so an attestation count must not become a
# ranking. The band sits below ordinary model costs without claiming feasibility.
PRECEDENT_STEP_COST = 1e-3


class PrecedentExpander:
    """Looks a product up in the bound library and yields its reported reactions."""

    def __init__(
        self,
        library: Any,
        *,
        limit: int = 25,
        excluded: frozenset[str] = frozenset(),
    ):
        self.library = library
        self.limit = limit
        self.excluded = excluded
        self.expansions = 0
        self.reactions = 0
        self.library_refs: set[str] = set()

    def expand(self, product: str) -> list[DeterministicReaction]:
        result = self.library.reactions_for(product, excluded=self.excluded, limit=self.limit)
        self.library_refs.add(result["library_ref"])
        offered: list[DeterministicReaction] = []
        for reaction in result["reactions"]:
            if not reaction["rows"]:
                continue
            # The first retained row is the binding; the rest stay as further claims.
            row = reaction["rows"][0]
            offered.append(
                DeterministicReaction(
                    product=SMolecule(result["product"]),
                    reactants=Bag([SMolecule(s) for s in reaction["dependencies"]]),
                    metadata={
                        "chemlab_cost": PRECEDENT_STEP_COST,
                        "library_ref": result["library_ref"],
                        "library_source": row["source"],
                        "library_row": row["row"],
                        "reaction_key": reaction["reaction_key"],
                        "reported_rows": reaction["reported_rows"],
                        "reported_precursors": reaction["reported_precursors"],
                        "references": tuple(r["reference"] for r in reaction["rows"]),
                        "chemical_feasibility": "unresolved",
                    },
                )
            )
        if offered:
            self.expansions += 1
            self.reactions += len(offered)
        return offered
