# The re-pinned batch: 499 targets at depth 8, 10 routes, 2026-12-10

> **Superseded the same day.** `configs/evaluation.json` now pins
> `logical_expansion_limit: 100`, where this run used 50. The partition was
> re-run at the new budget in `budget-100-batch-2026-12-10`: 430 of 499 solved
> against this report's 406, with 1,575 distinct plans against 1,428. Every
> figure below remains a correct record of what the engine did at budget 50 and
> must not be quoted beside one taken at 100.

The pins changed in `d1297ec`: route limit 5 to 10, maximum depth 6 to 8. This
is the full development partition run under them. 499 targets, 7 hours 25
minutes, 406 solved.

The headline number is not the interesting one, and comparing it with the
earlier run's is a mistake this report is written to prevent.

## What is comparable, and what is not

| | baseline | re-pinned |
| --- | ---: | ---: |
| targets attempted | 120 | 499 |
| solve rate | 81.7% | 81.4% |
| max depth | 6 | 8 |
| route limit | 5 | 10 |

Those two solve rates are not a comparison. The earlier run covered 120 targets
and this one covers all 499, so the denominators are different sets. The 379
targets this run adds solve at **79.9%**, slightly below the original 120, which
is the whole of why the combined rate looks flat.

On the 120 targets both runs share:

| | baseline | re-pinned |
| --- | ---: | ---: |
| solved | 98 (81.7%) | **103 (85.8%)** |
| verified routes | 481 | 987 |

Six targets newly solve and one regresses. That is the real effect of the
re-pin: about four points of solve rate on the comparable set.

## The one regression, and why it was expected

`Brc1ccc2c(c1)CN[C@@H]2c1ncccn1` had one verified route at depth 6 and has none
at depth 8. Both runs ended `budget_exhausted` at 50 logical expansions.

Raising the depth cap cannot make a route unreachable, so a regression here is
not a contradiction. The expansion budget did not change. A search allowed to
go deeper spends some of its fixed 50 expansions on branches that depth 6 cut,
and can therefore fail to reach a route it used to find. Raising a depth limit
without raising the expansion budget is a reallocation, not an improvement, and
this target is the receipt.

87 unsolved targets still hit the depth-8 cap, 17,882 refusals across 227
targets in total. Depth is still binding for them, but the budget is the
constraint worth moving next: 134 of 499 runs ended on budget exhaustion.

## 3,826 verified routes are 1,428 distinct plans

The route count is the number most likely to be read as more than it is, so it
was measured rather than quoted. `scripts/measure_route_redundancy.py` over all
406 solved bundles:

| | count | share of published |
| --- | ---: | ---: |
| published verified routes | 3,826 | |
| distinct synthetic plans | **1,428** | 37.3% |
| reagent variants of a published plan | 2,283 | 59.7% |
| the same route respelled | 74 | 1.9% |
| single-step routes | 84 | |

A reagent variant is a different route to the same sequence of intermediates -
real diversity, and not the same thing as a second way to make the compound. A
respelling is the same reaction published twice under different tautomer
spellings, and that one is pure waste; it affects 35 of 406 runs.

Against the 5-route baseline, which published 481 routes carrying 226 distinct
plans:

| | route limit 5 | route limit 10 |
| --- | ---: | ---: |
| distinct-plan share | 47.0% | 37.3% |
| published routes per solved target | 4.91 | 9.42 |
| distinct plans per solved target | 2.31 | 3.52 |

Doubling the route limit nearly doubled the published count and raised distinct
plans per target by about half. The extra slots fill disproportionately with
variants of plans already listed, which is what a falling distinct-plan share
means. The gain is real and it is diminishing, and anyone quoting 3,826 should
quote 1,428 beside it.

## Cost

53.6 s per target against the baseline's 24.4 s, a factor of 2.2. Total 26,728
seconds of wall time. 12,521 logical expansions, 15,212 cache hits and 5,608
forward inferences; the cache hits are counted against the logical budget, as
the budget contract requires.

## Pins and limitations

Budget `{forward_k: 10, logical_expansion_limit: 50, max_depth: 8,
prediction_count: 10, route_limit: 10, seed: 0}`. Stock snapshot
`da881da1...`, 13,432 entries. Backward manifest `57d8e4af...`, forward
manifest `d06ac211...`. Verification policy `verification-v1.4`. Labelled set
blob `0db2fcb2...`.

81 targets hit at least one declined expansion, 122 in total; the declined
molecules are listed in the summary and are overwhelmingly organometallic
reagents outside identity-v1's scope.

The generator and checker are trained on Pistachio with unaudited overlap
against this labelled set, so this is a capability measurement and not a
generalisation claim. A verified route is structurally sound. It is not
evidence that the chemistry works.

## Files

- `development-plan-batch.json` - the run, every target.
- `route-redundancy.json` - the redundancy measurement, per solved target.
