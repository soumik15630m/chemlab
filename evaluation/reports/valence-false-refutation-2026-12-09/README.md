# Valence false refutation on reported reactions, 2026-12-09

This report exists because the expert benchmark cannot settle the question it
was being asked. Valence's promotion gate reads a one-sided Clopper-Pearson
upper bound and the ceiling is 0.004, which takes 748 consecutive clean
plausible samples to clear. The development partition holds 406. No amount of
rule work closes that gap, so the gate was unreachable rather than unmet.

So the same quantity was measured on a second, much larger named set: 5,000
reactions reported in patents, taken as every 331st clean row of the pinned
Lowe library. Documented chemistry is chemistry a refuting rule must not
contradict.

The two sets do not measure the same thing, and this one is the weaker
instrument. Expert-labelled plausibility is the quantity `MAX_FALSE_REFUTATION`
was derived from. A patent corpus carries publication bias and extraction
error, so a refutation found here has to be read before it is called false: the
rule may be right and the row wrong. The reported bound counts every refutation
regardless, including ones later read as corpus defects.

Instrument: `scripts/measure_valence_false_refutation.py`, tested in
`tests/test_valence_false_refutation_measurement.py`.

```
python scripts/measure_valence_false_refutation.py \
  var/knowledge-v1/libraries/lowe-identity-v1-2026-10-31/reactions.sqlite3 \
  --stride 331 --limit 5000 --out reported-reactions.json
```

## What the first run found

A defect, and the worst one Valence has shipped.

| Rule | Refutations | 95% upper bound | Clears 0.004 |
| --- | ---: | ---: | --- |
| `L1.balance.deficit` | 0 / 5,000 | 0.00060 | yes |
| `L2.structure.isolable` | **50 / 5,000** | 0.01264 | no |

All 25 recorded examples were the same mistake: `anti_bredt` firing on **fused**
rings. The rule's bridgehead test was "a carbon in two rings with three ring
bonds", which is equally true of a ring-fusion carbon. Among the refuted were
steroid enones, fused imides and dibenzoxepines - the C=C sits at a 6-6 ring
fusion and the compounds are sold by the kilogram. Bredt's rule says nothing
about them.

Reading the examples also exposed a second error that no example could have
shown, because its victims were never in the corpus sample: the ring-size guard
compared RDKit's *smallest* rings against the ceiling, so bicyclo[3.3.1]non-1-
ene and bicyclo[4.3.1]dec-1-ene were refuted although both are isolable.

## After the fix

Fixed in Valence `71c7c2253fee3dd9d794ca5d2184b7ee88c2182b`, ruleset
`valence-ruleset-0.6.0`. A bridged pair must share three or more atoms, which
is what separates a bridge from a fusion (two) or a spiro centre (one); and the
size that decides is Wiseman's, the largest cycle through the bridgehead.

| Rule | Refutations | 95% upper bound | Clears 0.004 |
| --- | ---: | ---: | --- |
| `L1.balance.deficit` | 0 / 5,000 | 0.00060 | yes |
| `L2.structure.isolable` | 1 / 5,000 | 0.00095 | yes |

The one remaining refutation is not a false one. The refuted precursor,
`C1=C2CCC(=C1)C2`, is C7H8 on a bicyclo[2.2.1] skeleton with a double bond at
**each** bridgehead: a mis-written norbornadiene, the right formula with the
bonds moved onto the bridgeheads. Real norbornadiene, `C1=CC2C=CC1C2`, produces
no finding. The rule is right and the corpus row is wrong. It is still counted.

## What the fix cost this engine

Two catches, and they were worth losing.

`scripts/measure_evidence_discrimination.py checks` was rerun on the same
pinned labelled set, same `library_ref`, same `context_ref`, same 408/406
partition counts. `live_policy_hash` moves, because the ruleset digest is part
of it.

| Finding | Before | After |
| --- | ---: | ---: |
| contradiction (any cause) | 64 / 408 | **62 / 408** |
| `element_sourcing` (Valence L1) | 19 / 408 | 19 / 408 |
| `structural_isolability` (Valence L2) | 2 / 408 | **0 / 408** |
| false refutation on plausible | 2 / 406 | 2 / 406 |

Contradiction coverage falls back to the frozen run's 62/408, and
`structural_isolability` now has no measured discriminative power on this set
at all.

That is the honest reading, and it is not a regression. The four species those
two rows were refuted for are all **fused** ring junctions:

| Species | Rings at the alkene carbon | Expert label |
| --- | --- | --- |
| `CC(C)(C)OC(=O)C[C@H]1CC=C2C=CNC[C@@H]2C1` | 6-6 fused | implausible |
| `CC(C)(C)OC(=O)C[C@H]1CC=C2C=C(Br)NC[C@@H]2C1` | 6-6 fused | implausible |
| `O=C(Cl)C1=NC2=C1CCCC2` | 4-6 fused | implausible |
| `CCOC(=O)C(C#N)C(=O)C1=NC2=C1CCCC2` | 4-6 fused | implausible |

The expert called every one of those rows implausible, so the rule looked
right. It was right by accident and wrong in its stated reason: it cited
Bredt's rule on compounds that have no bridgehead. A refutation whose claim is
false is not coverage, and a coverage number bought with one is not worth
keeping. Whatever makes those rows implausible, this engine no longer claims to
know it.

## Robustness of the new entry points

`assess_molecule`, `describe_molecule` and `assess_mixture` were built against
hand-written fixtures, and reported-reaction rows are where a toolkit call
raises instead of answering: charged species, isotopes, salts, radicals and the
occasional nonsense extraction.

Swept over 2,000 clean rows of the same library: **7,029 molecules and 1,868
mixtures, zero crashes**. `assess_molecule` returned `consistent` 7,028 times
and `refuted` once - the same mis-written norbornadiene. A crash would have
been recorded as an error rather than a pass, and there were none.

That is a robustness result, not a chemistry one. 7,028 consistent verdicts
mean the encoded rules found nothing to contradict, which is what the scope
text says it means and no more.

## Promotion

Both rules now clear the ceiling on this set. Neither is promoted.

Promotion is a separate recorded act and the owner's decision, and the case for
it is not as strong as the numbers look. Agreement with reported reactions is
not the quantity the 0.004 ceiling was derived from, and this very measurement
is what caught a rule refuting steroid enones - a rule that would have been
promoted on its earlier clean 0/406.

## Files

- `reported-reactions.json` - the measurement after the fix, with every
  refutation recorded.
- `development-check-ratios-after.json` - the labelled-set rerun behind the
  cost table above.
