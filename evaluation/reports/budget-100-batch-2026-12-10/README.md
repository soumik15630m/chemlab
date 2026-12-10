# The development partition at expansion budget 100, 2026-12-10

The five supplied inputs suggested that the logical expansion budget, not the
depth cap, was the parameter holding the planner back. Five targets is not a
basis for changing a frozen pin, so the same measurement was made on the whole
development partition: 499 targets, budget 100, every other pin identical to
the budget-50 batch in `repin-batch-2026-12-10`.

When this run was made the pin was still 50 and the run read
`var/evaluation-budget100.json`, a copy with that one field changed. **On the
owner's decision, taken on this evidence, `configs/evaluation.json` now pins
`logical_expansion_limit: 100`.** What that invalidates is recorded at the end
of this file.

## The short answer

Raising the budget from 50 to 100 solves **24 more targets with no regressions**,
and the extra routes convert to distinct chemistry at 41% rather than the 22%
the route-limit change managed. It does not dilute the published list: the
distinct-plan share holds at 37.6% against 37.3%.

The five-input sweep put that conversion at 75%. It was wrong, by nearly a
factor of two, because five targets cannot represent a 499-target tail. The
direction held; the magnitude did not.

| | budget 50 | budget 100 |
| --- | ---: | ---: |
| targets attempted | 499 | 499 |
| targets solved | 406 | **430** |
| solve rate | 81.4% | **86.2%** |
| regressions | - | **0** |
| published verified routes | 3,826 | 4,185 |
| distinct synthetic plans | 1,428 | **1,575** |
| distinct-plan share | 37.3% | 37.6% |
| plans per solved target | 3.52 | 3.66 |
| logical expansions | 12,521 | 17,819 |
| ended on budget exhaustion | 134 | 89 |
| ended on route count | 361 | 406 |

Every candidate route was verified in both runs: `candidate_routes ==
verified_routes` at 3,826 and 4,185, so nothing was published that the verifier
would not independently reconstruct.

## The cost figure in this report is understated, and should not be quoted

Wall time reads 26,728 s against 28,952 s, which looks like 42% more search for
8% more time. That comparison is not sound.

This run shared the store with the budget-50 batch and **reused its cached
predictions**. Cache hits rose 15,212 to 18,698 while forward inferences
*fell*, 5,608 to 5,483 - a run doing more search cannot genuinely need less
inference. So the wall time is a warm-cache figure and a cold budget-100 run
would be slower by an amount this measurement cannot bound.

**Logical expansions, 12,521 to 17,819, is the honest measure of the extra
search work: 42% more.** Cache hits count against the logical budget, as the
budget contract requires, so that figure is unaffected by the cache reuse.

Anyone wanting a defensible cost per target needs a cold run against a fresh
store. That was not done here, and the saving in not doing it is exactly why
the number above cannot be used.

## Where the budget actually binds

Expansions used by the 430 solved targets:

| quantile | expansions |
| --- | ---: |
| p50 | 14 |
| p75 | 34 |
| p90 | 69 |
| p95 | 100 |

Half the solved targets finish in 14 expansions. The budget is irrelevant to
them and always was. It matters for the tail: **68 of 430 solved targets used
more than 50**, so the old pin was clipping roughly one solve in six.

p95 sitting exactly at the cap says the tail is still clipped at 100. 89 targets
still end on budget exhaustion - 23 of them solved anyway, 66 unsolved. A
further rise would likely convert some of those 66, which this run does not
measure and should not be read as predicting.

## Depth is now the co-constraint, and it got worse

Depth refusals roughly doubled: 17,882 over 227 targets at budget 50, **36,998
over 234 targets** at budget 100. 66 unsolved targets are still hitting the
depth-8 cap, led by one at 560 refusals.

That is the expected shape. More budget means more branches explored, and more
branches means more of them reach the depth limit. The extra budget is partly
being spent discovering that depth 8 is not enough. Raising the budget again
without looking at depth would repeat, in the other direction, the mistake the
`max_depth` 6 to 8 re-pin made: moving one limit while the other binds is a
reallocation, not an improvement.

Declined expansions rose 122 to 152, all molecules outside identity-v1's scope -
overwhelmingly organometallic reagents, listed in the summary.

## The 24 newly solved targets

All 24 are verifier-confirmed. **18** of them now terminate on route count,
having filled all 10 slots, which means the budget was the only thing in their
way. The remaining **6** still end on budget exhaustion but publish 3 to 6
verified routes on the way, so they are targets the engine now reaches rather
than targets it has mastered. Every one of the 24 used more than 50 expansions,
between 52 and 100, which is what makes the attribution to the budget direct
rather than inferred.

Full list in `plan-batch.json`; the comparison that produced it is
`var/compare_repin.py`.

## What this does and does not support

It supports a pin at 100: 24 more solved targets, no regressions, 147 more
distinct plans, no dilution of the published list, on the full development
partition rather than a handful of targets.

It does not support:

- **A cost claim.** See above. The wall-clock number in this report is
  contaminated by cache reuse.
- **A claim about budgets above 100.** 89 targets still exhaust it. Nothing here
  measures 150 or 200 on this partition.
- **A generalisation claim.** The generator and checker are trained on Pistachio
  with unaudited overlap against this labelled set, so this is a capability
  measurement. A verified route is structurally sound; it is not evidence that
  the chemistry works.
- **Comparability with the existing artifacts.** If the pin moves to 100, every
  recorded figure taken at 50 - including `repin-batch-2026-12-10` and the
  five-input reports - describes a different instrument and must not be quoted
  beside new ones.

## The pin moved, and what that invalidates

`configs/evaluation.json` now reads `logical_expansion_limit: 100`. The
README's rule for this file is that changing it invalidates comparison with
every measurement taken under the previous values, and that what moved must be
recorded. So:

**Every solve rate, route count, expansion count, distinct-plan count and
timing recorded at budget 50 describes a different instrument.** That includes
`repin-batch-2026-12-10` (406 of 499, 3,826 routes, 1,428 plans), both
five-input reports from 2026-12-10, and anything quoting them. Those numbers
remain correct as records of what the engine did under the old pin. They must
not be set beside a figure taken at 100, and a trend line drawn through both is
not a trend.

**What did not move:** the backward and forward manifests, the stock snapshot,
the labelled set, `route_limit`, `max_depth`, `forward_k`, `prediction_count`,
the seed, the verification policy and the identity policy. The budget is the
only field that changed, which is what makes the 50-to-100 comparison in this
report a measurement of the budget rather than of several things at once.

**`configs/local.json` is unchanged at 30.** Its budget was never 50 and its
`forward_k` is 5 rather than 10, so it is a development profile and not part of
the frozen evaluation instrument. Nothing here says what it should be.

**Still clipped at the new pin.** 89 of 499 targets exhaust 100 expansions, 66
of them unsolved, and p95 of the solved targets sits exactly at the cap. The new
pin is not a ceiling the search has stopped reaching; it is a looser one.

## Pins

Budget `{forward_k: 10, logical_expansion_limit: 100, max_depth: 8,
prediction_count: 10, route_limit: 10, seed: 0}`. Backward manifest
`57d8e4af...`, forward manifest `d06ac211...`, stock `da881da1...` with 13,432
entries, labelled set blob `0db2fcb2...`, verification policy
`verification-v1.4`. Chemistry engine `valence-chem` at `fa7a14a`, ruleset
`valence-ruleset-0.8.0`.

Solved means: at least one route whose `structural_status` is `verified`, with
the requested root and every terminal matched against the pinned stock snapshot.

The run was journalled per target, with the journal header binding the budget,
manifests, stock and verification policy, so a resumed run cannot mix records
taken under different settings.

## Files

- `plan-batch.json` - all 499 target records
- `route-redundancy.json` - the distinctness measurement over the 430 solved
  bundles
- Bundles remain in `var/plan-store/bundles/`, run IDs in `plan-batch.json`
