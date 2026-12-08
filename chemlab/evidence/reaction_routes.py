"""Route-level evidence from reported reactions alone.

Step-level precedent answers whether one transformation was reported. It cannot
say whether a whole preparation is documented. This module chains preserved
library rows by intermediate identity and searches for routes whose every step
is a reported claim and whose every terminal is in the pinned stock snapshot.

A route found here is a chain of reported claims, nothing more. The rows are
bound so a verifier can re-read each original source row; this module is not an
authority on any of them, and chemical feasibility stays unresolved.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import product
from typing import Any

from chemlab.evidence.reaction_library import ReactionLibrary, stable_identity
from chemlab.records import digest

POLICY: dict[str, Any] = {
    "version": "reported-route-evidence-v1",
    "identity": "identity-v1",
    "terminals": "Every terminal identity must be present in the pinned stock snapshot",
    "recurrence": "A molecular ancestor may not recur on its own branch",
    "duplicates": "Distinct route identities are counted; every returned row stays bound",
    "budget": "Logical molecule expansions are the primary budget, memo hits included",
    "evidence": "Reported patent claims chained by identity; not experimental validation",
    "feasibility": "Unresolved; a reported row is a claim, never a demonstrated preparation",
}


@dataclass(frozen=True)
class RouteBudget:
    """Declared limits. Exhaustion is a budget outcome, never unsynthesizability."""

    max_depth: int = 4
    max_expansions: int = 200
    max_routes: int = 10
    reactions_per_molecule: int = 25
    rows_per_reaction: int = 3

    def __post_init__(self) -> None:
        for name, value, ceiling in (
            ("max_depth", self.max_depth, 12),
            ("max_expansions", self.max_expansions, 100000),
            ("max_routes", self.max_routes, 1000),
            ("reactions_per_molecule", self.reactions_per_molecule, 1000),
            ("rows_per_reaction", self.rows_per_reaction, 100),
        ):
            if not 1 <= value <= ceiling:
                raise ValueError(f"{name} must be between 1 and {ceiling}")

    def payload(self) -> dict[str, int]:
        return {
            "max_depth": self.max_depth,
            "max_expansions": self.max_expansions,
            "max_routes": self.max_routes,
            "reactions_per_molecule": self.reactions_per_molecule,
            "rows_per_reaction": self.rows_per_reaction,
        }


def step_count(route: dict[str, Any]) -> int:
    if route.get("terminal"):
        return 0
    return 1 + sum(step_count(child) for child in route["precursors"])


def route_terminals(route: dict[str, Any]) -> list[str]:
    if route.get("terminal"):
        return [route["molecule"]]
    return [identity for child in route["precursors"] for identity in route_terminals(child)]


def route_depth(route: dict[str, Any]) -> int:
    if route.get("terminal"):
        return 0
    return 1 + max(route_depth(child) for child in route["precursors"])


class _Search:
    def __init__(
        self,
        library: ReactionLibrary,
        stock: frozenset[str],
        budget: RouteBudget,
        excluded: frozenset[str],
    ):
        self.library = library
        self.stock = stock
        self.budget = budget
        self.excluded = excluded
        self.logical_expansions = 0
        self.library_lookups = 0
        self.memo_hits = 0
        self.limits: Counter[str] = Counter()
        self.library_refs: set[str] = set()
        self._memo: dict[str, dict[str, Any]] = {}

    def expand(self, identity: str) -> dict[str, Any] | None:
        """Reported reactions making this molecule, or None once the budget is spent."""
        self.logical_expansions += 1
        if self.logical_expansions > self.budget.max_expansions:
            self.limits["expansion_budget_exhausted"] += 1
            return None
        cached = self._memo.get(identity)
        if cached is not None:
            self.memo_hits += 1
            return cached
        result = self.library.reactions_for(
            identity,
            excluded=self.excluded,
            limit=self.budget.reactions_per_molecule,
            rows_per_reaction=self.budget.rows_per_reaction,
        )
        self.library_lookups += 1
        self.library_refs.add(result["library_ref"])
        self._memo[identity] = result
        return result

    def routes(self, identity: str, depth: int, ancestors: frozenset[str]) -> list[dict[str, Any]]:
        if identity in self.stock:
            return [{"molecule": identity, "terminal": True}]
        if identity in ancestors:
            # Molecular ancestor recurrence, not merely repeated occurrence IDs.
            self.limits["ancestor_recurrence"] += 1
            return []
        if depth <= 0:
            self.limits["depth_limit"] += 1
            return []
        result = self.expand(identity)
        if result is None:
            return []
        if not result["reactions"]:
            self.limits["no_reported_reaction_for_this_product"] += 1
            return []
        found: list[dict[str, Any]] = []
        for reaction in result["reactions"]:
            if len(found) >= self.budget.max_routes:
                self.limits["requested_route_count_reached"] += 1
                break
            if not reaction["rows"]:
                self.limits["reaction_without_retained_row"] += 1
                continue
            options: list[list[dict[str, Any]]] = []
            for dependency in reaction["dependencies"]:
                branch = self.routes(dependency, depth - 1, ancestors | {identity})
                if not branch:
                    options = []
                    break
                options.append(branch[: self.budget.max_routes])
            if not options:
                continue
            step = {
                "reaction_key": reaction["reaction_key"],
                "reported_precursors": list(reaction["reported_precursors"]),
                "reported_rows": reaction["reported_rows"],
                "library_ref": result["library_ref"],
                "rows": [
                    {
                        "source": row["source"],
                        "row": row["row"],
                        "raw_sha256": row["raw_sha256"],
                        "reference": row["reference"],
                    }
                    for row in reaction["rows"]
                ],
            }
            for combination in product(*options):
                if len(found) >= self.budget.max_routes:
                    self.limits["requested_route_count_reached"] += 1
                    break
                found.append(
                    {
                        "molecule": identity,
                        "reaction": step,
                        "precursors": list(combination),
                    }
                )
        return found


def reported_routes(
    library: ReactionLibrary,
    target: str,
    stock: frozenset[str],
    *,
    budget: RouteBudget | None = None,
    excluded: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Search the bound library for documented routes to one target.

    An in-stock target is an availability result and is reported as such: it is
    not a route, and counting it as one would overstate the evidence.
    """
    budget = budget or RouteBudget()
    identity = stable_identity(target)
    for listed in stock:
        if stable_identity(listed) != listed:
            raise ValueError("Stock identities must already be identity-v1 canonical")
    search = _Search(library, stock, budget, excluded)
    if identity in stock:
        return {
            "status": "already_in_stock",
            "reason": "target_is_a_stock_identity",
            "target": identity,
            "library_ref": library.manifest_ref,
            "library_refs": [],
            "policy": POLICY,
            "policy_hash": digest(POLICY),
            "budget": budget.payload(),
            "routes": [],
            "distinct_routes": 0,
            "limits": {},
            "accounting": {"logical_expansions": 0, "library_lookups": 0, "memo_hits": 0},
            "interpretation": (
                "The target is a stock identity. Availability is not a synthesis route."
            ),
            "chemical_feasibility": "unresolved",
        }
    with library.session() as snapshot:
        search.library = snapshot
        found = search.routes(identity, budget.max_depth, frozenset())
    unique: dict[str, dict[str, Any]] = {}
    for route in found:
        key = digest(route)
        existing = unique.get(key)
        if existing is None:
            unique[key] = {
                "route_key": key,
                "route": route,
                "steps": step_count(route),
                "depth": route_depth(route),
                "terminals": sorted(set(route_terminals(route))),
                "occurrences": 1,
            }
        else:
            # Duplicate provenance is kept rather than collapsed silently.
            existing["occurrences"] += 1
    ordered = sorted(unique.values(), key=lambda entry: (entry["depth"], entry["route_key"]))
    for entry in ordered:
        if set(entry["terminals"]) - stock:
            raise ValueError("A reported route terminal is outside the pinned stock snapshot")
    return {
        "status": "reported_routes" if ordered else "unknown",
        "reason": "every_step_reported_and_every_terminal_in_stock"
        if ordered
        else "no_reported_route_within_budget",
        "target": identity,
        "library_ref": library.manifest_ref,
        "library_refs": sorted(search.library_refs),
        "policy": POLICY,
        "policy_hash": digest(POLICY),
        "budget": budget.payload(),
        "routes": ordered,
        "distinct_routes": len(ordered),
        "limits": dict(search.limits),
        "accounting": {
            "logical_expansions": search.logical_expansions,
            "library_lookups": search.library_lookups,
            "memo_hits": search.memo_hits,
        },
        "interpretation": (
            "Every step of a returned route is a reported patent claim and every "
            "terminal is a pinned stock identity. Reported is not demonstrated, and "
            "no reported route within the budget is a budget outcome, not evidence "
            "that the target cannot be made."
        ),
        "chemical_feasibility": "unresolved",
    }
