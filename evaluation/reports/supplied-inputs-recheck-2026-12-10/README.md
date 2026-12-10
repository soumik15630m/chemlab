# The five supplied inputs, re-run: 2026-12-10

A re-run of the five supplied targets and their six proposed reactions against
the engine as it now stands, to answer one question: has anything improved since
`supplied-inputs-2026-12-09`?

Nothing was added to the stock, the corpus, the reaction library or any model.
No model was retrained. The inputs are byte-identical to those recorded in
`var/sriram-inputs.json`.

## The short answer

Two things changed, and they are unrelated to each other.

**The planner improved, because its budget was re-pinned.** 4 of 5 targets
solved before; 5 of 5 solve now. Input 3, which previously needed `max_depth`
raised by hand, now solves under the pinned configuration. Across the five the
chemist gains **7 distinct synthetic plans**, 9 to 16.

**The chemistry engine changed nothing for these inputs, and that is the
correct result.** Valence went from ruleset 0.3.0 to 0.8.0 - the anti-Bredt fix,
a physical layer, a descriptor report, two rules promoted to mandatory - and
every one of the six proposed reactions assesses exactly as it did before. None
of these species is a bridged alkene, so the rule that was fixed never fires on
them, and none of the six draws a refutation at all, so the measured bound now
carried with a refutation has nothing here to qualify.

Neither of those is a statement that the chemistry works. A verified route is
structurally sound; `chemical_feasibility` is `unresolved` for all five, before
and after.

## The planner, at the re-pinned budget

Baseline `route_limit` 5, `max_depth` 6. Now 10 and 8. The expansion budget is
**unchanged at 50**, which is the one number that matters for reading the rest
of this table.

| Input | solved | verified routes | logical expansions | termination |
| --- | --- | ---: | ---: | --- |
| 1 | True -> True | 5 -> 10 | 3 -> 4 | route count reached, both |
| 2 | True -> True | 5 -> 10 | 10 -> 12 | route count reached, both |
| 3 | **False -> True** | 0 -> 8 | 50 -> 50 | budget exhausted, both |
| 4 | True -> True | 5 -> 10 | 5 -> 6 | route count reached, both |
| 5 | True -> True | 5 -> 8 | 47 -> 50 | route count reached -> **budget exhausted** |

No regressions. Every candidate route the planner produced was verified in all
five runs: `candidate_routes == verified_routes` throughout, so nothing was
published that the verifier would not reconstruct.

Raising the depth cap cannot make a route unreachable, but the expansion budget
did not move, so a regression was possible and was the first thing checked.

Two rows deserve reading rather than skimming:

- **Input 3 solves, and still exhausts its budget.** It spends all 50 logical
  expansions and publishes 8 verified routes on the way. Depth 8 is *still*
  binding for it: 152 depth-limited expansions over 45 distinct molecules. So
  this is a target the engine now reaches, not one it has mastered.
- **Input 5 changed termination.** It used to fill its 5 slots with 3
  expansions to spare; asked for 10 it runs out of budget at 8. Depth is
  binding there too, 116 depth-limited expansions over 37 molecules. The slots
  went up and the headroom went away.

Input 3 declined one molecule, `[OH][K]`, as outside identity-v1's scope.

Cost: 270.4 s for the five against the baseline's 256.7 s, with 122 logical
expansions, 200 cache hits and 28 forward inferences. Cache hits count against
the logical budget, as the budget contract requires.

## 46 published routes are 16 distinct plans

The previous report's lesson was that a route count is the number most likely to
be read as more than it is, so it was measured here rather than quoted.
`scripts/measure_route_redundancy.py`, controls passing:

| Input | published | distinct plans |
| --- | ---: | ---: |
| 1 | 5 -> 10 | 2 -> 3 |
| 2 | 5 -> 10 | 3 -> 5 |
| 4 | 5 -> 10 | 2 -> 3 |
| 5 | 5 -> 8 | 2 -> 2 |
| the four comparable | 20 -> 38 | 9 -> 13 |
| 3, previously unsolved | 0 -> 8 | 0 -> 3 |
| **all five** | **46** | **16** |

So the published count rose 90% on the comparable four and the distinct-plan
count rose 44%. The distinct-plan share falls from 45.0% to 34.8%: the extra
slots fill disproportionately with reagent variants of plans already listed, 27
of the 46. This is the same pattern the 499-target batch measured, where the
share fell from 47.0% to 37.3%, and it is the honest way to read the doubling.

Input 5 is the clearest case: 5 routes to 8, and still 2 distinct plans. Three
extra published routes, no extra chemistry.

Two of input 1's ten routes are the same reaction respelled - the pyrazolone
tautomers `Cc1cc(O)n[nH]1` and `Cc1cc(O)[nH]n1`, one of which is in the stock
snapshot and one of which is not. identity-v1 does not merge tautomers by
design, so the engine treats them as separate availability facts. That was
already recorded on 2026-12-09 and is unchanged.

## The chemistry engine, before and after

The engine reaches Valence only through `chemlab/evidence/chemical_checks.py`.
Planning and route verification do not touch it, which is why the two halves of
this report are independent: the re-pinned budget cannot change an assessment,
and a new Valence rule cannot change a route.

All six proposed reactions, assessed under the Valence revision the original
report was written against and under today's, same ChemLab code, same container:

| | then, `cb3b8b4` / ruleset 0.3.0 | now, `fa7a14a` / ruleset 0.8.0 |
| --- | --- | --- |
| engine outcome, all six | `consistent` | `consistent` |
| evidence outcome, all six | `unresolved` | `unresolved` |
| contradictions | none | none |
| rules evaluated | 12 | 12 |
| refutations | none | none |
| mandatory rules in the ruleset | 0 | 2 |

Identical, row for row. What changed upstream and why none of it shows here:

- **The anti-Bredt fix** narrowed `L2.structure.isolable` so it no longer
  refutes fused and spiro alkenes. None of these six reactions contains a
  bridged bicyclic alkene, so the rule returned `consistency` before and
  returns `consistency` now.
- **Two rules are now mandatory**, and a refutation from one carries its
  measured false-refutation bound. These inputs draw no refutation, so no bound
  is carried on any of the 54 reported checks. The promotion changes what a
  refutation is worth, not how many there are.
- **L4, the physical layer**, is optional and the boundary names no layer, so it
  does not run. Verified: no L4 verdict and no mention of xtb in the returned
  payload.

### One real defect this re-run caught

Under the intermediate revision `3e5e52a` / ruleset 0.7.0 - which ChemLab was
pinned to for four commits - **all six inputs come back `engine_outcome:
error`**. That is the entry-point defect fixed in Valence `7925b8c`:
`assess_reaction` ran a mixture rule by the reaction convention, the resulting
`TypeError` was recorded as an `error` verdict, and `error` outranks
`consistent`.

`evidence_outcome` stayed `unresolved` through all three revisions, which
confirms on the real supplied data what was argued from reading the code: the
spurious error never reached a ChemLab decision. It was recorded in provenance
and nowhere else.

## What these results are not

- Not evidence that any of these reactions works. Structural verification and
  forward-model agreement are not experimental feasibility, and
  `chemical_feasibility` is `unresolved` for every one of the five.
- Not a new verdict on the proposed chemistry. The chemical conclusions in
  `supplied-inputs-2026-12-09` stand unchanged, because the assessment that
  produced them is unchanged.
- Not a generalisation claim. Five targets, and the generator and checker are
  trained on Pistachio with unaudited overlap against anything they are tested
  on.
- Not a route-count improvement of 130%. 46 against 20 is the published count;
  16 against 9 is the chemistry.

## Pins

Unchanged from `supplied-inputs-2026-12-09` except where noted: backward
manifest `57d8e4af...`, forward manifest `d06ac211...`, stock
`da881da1...` (13,432 entries), Lowe USPTO grants library, verification
`verification-v1.4`. Budget now `{forward_k: 10,
logical_expansion_limit: 50, max_depth: 8, prediction_count: 10,
route_limit: 10, seed: 0}` from `configs/evaluation.json`.

Chemistry engine: `valence-chem` at `fa7a14a`, ruleset `valence-ruleset-0.8.0`,
boundary `valence-verdict-v1`, evidence policy
`reaction-evidence-obligations-v4`.

## Files

- `plans.json` - the five planner records
- `redundancy.json` and `redundancy-baseline.json` - the distinctness
  measurement for the re-pinned run and for the baseline bundles
- `assessment-now.json`, `assessment-then.json`, `assessment-0.7.0.json` - the
  six proposed reactions under ruleset 0.8.0, 0.3.0 and the defective 0.7.0
- Bundles remain in `var/plan-store/bundles/`, run IDs in `plans.json`

## Still open

- **Depth 8 is still binding for inputs 3 and 5**, and the 50-expansion budget
  now binds for both. The next parameter worth moving is the expansion budget,
  not the depth cap - raising depth without raising expansions is a
  reallocation, which the 499-target batch already demonstrated with a
  regression.
- **59% of the published routes are reagent variants of a plan already listed.**
  Narrowing that means changing deduplication or ranking, which is frozen
  methodology and not a change to make without a decision.
