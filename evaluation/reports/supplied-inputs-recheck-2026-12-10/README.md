# The five supplied inputs, re-run: 2026-12-10

> **The planner figures here are superseded.** This run used
> `logical_expansion_limit: 50`, the pin at the time; `configs/evaluation.json`
> now pins 100. The sweep at the end of this file is what the decision was
> measured on, together with `budget-100-batch-2026-12-10`, which is where the
> re-pin is recorded. The evidence-layer findings are unaffected: they do not
> depend on the budget.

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
`verification-v1.4`. Budget `{forward_k: 10,
logical_expansion_limit: 50, max_depth: 8, prediction_count: 10,
route_limit: 10, seed: 0}`, which is what `configs/evaluation.json` pinned when
this run was made. **It now pins `logical_expansion_limit: 100`**, on the
decision recorded in `budget-100-batch-2026-12-10`, so every figure in this
report describes the budget-50 instrument and must not be quoted beside one
taken at 100.

Chemistry engine: `valence-chem` at `fa7a14a`, ruleset `valence-ruleset-0.8.0`,
boundary `valence-verdict-v1`, evidence policy
`reaction-evidence-obligations-v4`.

## Files

- `plans.json` - the five planner records
- `redundancy.json` and `redundancy-baseline.json` - the distinctness
  measurement for the re-pinned run and for the baseline bundles
- `assessment-now.json`, `assessment-then.json`, `assessment-0.7.0.json` - the
  six proposed reactions under ruleset 0.8.0, 0.3.0 and the defective 0.7.0
- `budget-sweep.json` - the five inputs at expansion budgets 100 and 200
- `budget-sweep-redundancy.json` - distinctness of the budget-100 bundles
- Bundles remain in `var/plan-store/bundles/`, run IDs in `plans.json` and
  `budget-sweep.json`

## The expansion budget, measured

The section above said the budget was the next parameter worth moving, so it
was measured rather than argued about. **This sweep changed no pin:** it
overrode the budget in memory and left every other pin alone. The pin did move
later the same day, to 100, but on the 499-target evidence in
`budget-100-batch-2026-12-10` and not on these five targets.

Budgets 50, 100 and 200 over the same five inputs:

| Input | verified routes | expansions used | termination at 50 -> 100 |
| --- | ---: | ---: | --- |
| 1 | 10, 10, 10 | 4, 4, 4 | route count, unchanged |
| 2 | 10, 10, 10 | 12, 12, 12 | route count, unchanged |
| 3 | 8, **10**, 10 | 50, **97**, 97 | budget exhausted -> route count |
| 4 | 10, 10, 10 | 6, 6, 6 | route count, unchanged |
| 5 | 8, **10**, 10 | 50, **60**, 60 | budget exhausted -> route count |

Inputs 1, 2 and 4 are untouched to the expansion, which is the control: they
stop on the route limit long before the budget binds, so a budget change cannot
reach them and does not.

**200 adds nothing over 100.** Every search-outcome field is identical: routes,
candidates, expansions, termination and depth-limited counts. The two runs do
differ in `cache_hits` and `forward_inferences` - the 200 run reports 0 forward
inferences for inputs 3 and 5 because it ran second and read the 100 run's
cached predictions. That is a warm-cache artifact of the sweep, not an effect of
the budget, and it means the 200 run is not an independent measurement of
inference cost.

### The extra budget converts to chemistry, which the extra route slots did not

| | published | distinct plans | share |
| --- | ---: | ---: | ---: |
| budget 50 | 46 | 16 | 34.8% |
| budget 100 | 50 | **19** | **38.0%** |

Four extra published routes carry three new distinct plans: input 3 gains 2
routes and 2 plans, input 5 gains 2 routes and 1 plan. Set beside the route-limit
change measured above, the contrast is the finding:

| change | extra published routes | extra distinct plans | conversion |
| --- | ---: | ---: | ---: |
| `route_limit` 5 -> 10 | 18 | 4 | 22% |
| `logical_expansion_limit` 50 -> 100 | 4 | 3 | **75%** |

The distinct-plan share *rises* with budget and *falls* with route limit. More
slots mostly get filled with reagent variants of plans already listed; more
budget lets the search reach disconnections it never got to. On this evidence
the expansion budget is the parameter that buys chemistry and the route limit is
the one that buys rows.

### Two reasons this is not yet a case for re-pinning

- **The requirement maxes at 97 on five targets.** A pin of 100 clears input 3
  by three expansions. That is thin margin from a sample of five, and the
  499-target batch had 134 of 499 runs end on budget exhaustion, so the
  distribution out there is wider than anything measured here.
- **Depth 8 is still binding, and more budget makes it bind harder.** Input 3's
  depth-limited expansions rise 152 -> 374 and input 5's 116 -> 258. The extra
  budget is partly being spent hitting the depth cap. Whatever is decided about
  the budget, depth is not finished as a constraint.

A budget change is frozen evaluation methodology. This section is the
measurement; the decision is the owner's.

## Still open

- ~~**Whether to re-pin `logical_expansion_limit`.**~~ **Settled: the pin is
  now 100.** Measured above: 100 solves all five on route count, 200 adds
  nothing, and the gain converts to distinct chemistry at 75% rather than the
  route limit's 22%. Five targets is not a basis for a pin; the 499-target
  development partition is.

  **That run was done the same day: `budget-100-batch-2026-12-10`.** It confirms
  the direction and corrects the magnitude. 24 more targets solve with no
  regressions, 406 to 430, and 147 more distinct plans - but the conversion rate
  is **41%, not the 75% measured here**. Five targets could not represent a
  499-target tail, and the figure in the table above should be read as the small
  sample it came from. The owner moved the pin on that run, not on this one.
- **Depth 8 is still binding for inputs 3 and 5**, and more expansion budget
  increases the depth refusals rather than removing them.
- **56% of the published routes are reagent variants of a plan already listed**
  at budget 100, down from 59% at 50. Narrowing that means changing
  deduplication or ranking, which is frozen methodology and not a change to
  make without a decision.
