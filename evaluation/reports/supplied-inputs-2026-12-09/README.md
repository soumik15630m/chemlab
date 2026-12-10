# Five supplied targets and their proposed reactions

> **The pins have moved twice since this run.** It used `route_limit` 5,
> `max_depth` 6 and `logical_expansion_limit` 50; `configs/evaluation.json` now
> pins 10, 8 and 100. "The pinned configuration" below means the pins as they
> stood on 2026-12-09. `supplied-inputs-recheck-2026-12-10` is the re-run.

Five target molecules were supplied with a proposed reaction for each. This
records what the engine does with them. Nothing here was added to the stock, the
corpus, the reaction library or any model: the inputs were run against the
already-pinned artifacts.

## The short answer

All five targets were reached, with five verified routes each. Four solved under
the pinned configuration; input 3 needed `max_depth` raised from 6 to 8 and then
solved inside the original expansion budget.

| Input | Verdict on the proposed reaction |
| --- | --- |
| 1 | **Correct, but incomplete as written.** The engine recovers the same reaction with the two missing components restored: ethyl acetoacetate + malononitrile + hydrazine + benzaldehyde. Staged through the pyrazolone it is forward-consistent and the three-component step is confirmed at rank 1; condensed into a single four-component step it is contradicted by the forward model. |
| 2 | **Your cyanoacetamide is right; it is one component short as written.** Pair it with the lactim ether of isoindolinone and the engine builds a three-step route from it with every step confirmed by the forward model. That route is absent from the pinned five only because the score that orders the search is derived from beam rank. |
| 3 | **Wrong precursor.** Malononitrile and the thiohydantoin are right; pyridoxal 5'-phosphate is not. The target carries its phosphate on the 3-O with the pyran oxygen bonded straight to the ring, so the phosphate must go on *after* the ring closes. One carbon too many, confirmed independently by the forward model. |
| 4 | **Correct at 2:2, as you suspected.** The engine recovers exactly that stoichiometry as Knoevenagel, then Michael addition of the second acetone, then cyclisation. The first two steps are confirmed at rank 1. |
| 5 | **Correct in substance.** The engine builds the fused triazaacenaphthylene from 2-aminobenzimidazole rather than taking it pre-formed, then condenses with the spiro-oxindole-pyran from ethyl cyanoacetate, malononitrile and isatin. Use positions 1 to 3; positions 4 and 5 route through an implausible fragmentation, which the forward checker flags. |

None of the five has an exact reported match in the Lowe patent corpus, which is
a statement about that corpus and not about the chemistry.

## What was run

| Pin | Value |
| --- | --- |
| backward model | `generator-v1`, `57d8e4affd2c0e49e329b5cb6869836ca8c4ecf12aa5694aafd913de52852eaf` |
| forward model | `checker-v1`, `d06ac2112d3b76473207824ecc8317b021028be99bd7b6447c1d643e762a2e53` |
| stock | PaRoutes n1 v2, `da881da157db588f50516eb986c678b592d584b59cf850838f50124c180633b8` |
| reaction library | Lowe USPTO grants 1976-Sep2016, CC0-1.0, DOI 10.6084/m9.figshare.5104873.v1 |
| library counts | 1,693,472 accepted rows, 646,284 unique reactions, identity-v1 |
| context library | rdchiral 1.1.0, 181,033 distinct templates |
| atom mapper | RXNMapper 0.4.2, MIT, bundled ALBERT checkpoint, all 5 pinned hashes verified |
| mapper runtime | torch 2.14.1+cpu, transformers 4.51.3, tokenizers 0.21.4, numpy 2.4.6 |
| mapper settings | seed 0, cpu, float32, deterministic algorithms, 2 threads |
| plan config | prediction_count 10, forward_k 10, expansions 50, routes 5, max_depth 6, seed 0 |
| since re-pinned to | routes 10, max_depth 8 - see the section near the end |
| verification | `verification-v1.4` |

The reaction library was already built on disk and is now registered as
`lowe-v1`. It is a general public patent corpus; none of the five inputs was
added to it.

The mapper runs in its own interpreter, built from the project's existing
`requirements-mapping.lock` so its older setuptools requirement cannot displace
the engine's, and registered together with the libraries as `lowe-mapped-v1`,
`db0b3bf3127831da33cfb14832c0c1d83621178cd260eb1ca1dba3cf82e7cd5f`. Before use
it passed `scripts/mapping_parity.py`: three reactions byte-identical to direct
pinned inference, specified stereo preserved, an over-long input refused rather
than truncated, and malformed provider output retained on the error path. That
artifact is `mapping-parity.json` beside this file.

## Nothing was added for these inputs

The stock snapshot is the pinned `paroutes-n1-v2`,
`da881da157db588f50516eb986c678b592d584b59cf850838f50124c180633b8`, 13,432
molecules, unchanged. Every starting material the recovered routes use was
already in it: benzaldehyde, malononitrile, ethyl and methyl acetoacetate,
hydrazine, acetone, isatin, ethyl cyanoacetate, o-phenylenediamine.

One detail worth keeping: `Cc1cc(O)n[nH]1` is in the snapshot and
`Cc1cc(O)[nH]n1` is not, though they are tautomers of the same pyrazolone with
one InChIKey skeleton. identity-v1 does not merge tautomers, by design, so the
engine treats them as separate availability facts. Two of input 1's five routes
differ only by that distinction.

No molecule, reaction, template or corpus record was added, and no model was
retrained or fine-tuned. The reaction library is the general Lowe patent corpus
as built on 2026-12-09, registered unchanged.

## Identity

All five targets and all six proposed reactions parse under identity-v1, and in
every case the proposed product is the *same molecule* as the stated target.
That includes input 3 and input 5, where the proposed product was written with
different ring numbering (`%10`, `%11`) than the target.

## Atom accounting on the proposed reactions

| Input | Product C/N | Listed C/N | Reading |
| --- | --- | --- | --- |
| 1 | 14 / 4 | 6 / 2 | short two components |
| 2 | 11 / 3 | 3 / 2 | short one component |
| 3 | 13 / 5 | 14 / 5 | one carbon too many |
| 4 (1:1) | 12 / 4 | 6 / 2 | short, as supplied |
| 4 (2:2) | 12 / 4 | 12 / 4 | balanced |
| 5 | 21 / 6 | 21 / 6 | balanced |

Inputs 1, 2 and 4-as-1:1 cannot be one-step transformations as written: the
product contains atoms no listed precursor supplies. Input 4 at the 2:2
stoichiometry, which the sender supplied as an alternative, is balanced.

## The forward checker

At the frozen `forward_k` of 10, the forward model reproduced the stated target
for **none** of the six proposed reactions. That result is about the proposed
reactions, not only about the model:

- **Input 1.** Ranks 1 and 4 are `Cc1cc(O)[nH]n1` and `Cc1cc(O)n[nH]1`, the two
  tautomers of 5-methyl-pyrazol-3-one. That is exactly the correct product of
  the two precursors that were actually listed. The model is right about the
  chemistry it was given; the target needs benzaldehyde and malononitrile, which
  the proposal omits.
- **Input 3.** Rank 7 is
  `Cc1ncc(COP(=O)(O)O)c2c1OC(N)=C(C#N)C2C1NC(=S)NC1=O` - the full
  three-component adduct of the listed precursors, C14H14N5O6PS. The stated
  target is C13H12N5O6PS. The model's answer differs from the target in exactly
  the way the atom count predicted: it keeps the 5'-CH2-O-phosphate, whereas the
  target has the phosphate on the 3-O and no CH2 at all.
- **Inputs 4 (2:2) and 5.** Predictions land in the right structural family -
  2-amino-3-cyano rings for 4, the spiro-oxindole linkage for 5 - but with a
  different ring heteroatom or a truncated scaffold.

Read together: this forward model predicts single condensation steps, not
one-pot multicomponent cascades. It is not evidence that the proposed chemistry
is wrong.

## The planner

Under the pinned config, four of the five targets were solved with five
verified routes each.

| Input | Solved | Verified routes | Expansions | Termination |
| --- | --- | --- | --- | --- |
| 1 | yes | 5 | 3 | route count reached |
| 2 | yes | 5 | 10 | route count reached |
| 3 | no | 0 | 50 | budget exhausted |
| 4 | yes | 5 | 5 | route count reached |
| 5 | yes | 5 | 47 | route count reached |

Input 3 was then re-run with `max_depth` raised from 6 to 8, leaving the
50-expansion budget untouched. It solved with five verified routes using **39
expansions** - fewer than the original budget. The depth cap, not the expansion
budget, was the only thing blocking it. The recorded termination reason
`budget_exhausted` was accurate but pointed at the wrong limit, because every
expansion was being spent on branches the depth cap had already cut.

### Which limit bound

That diagnosis had to be made by hand, because nothing in the record
distinguished "needs more budget" from "needs more depth". The search now counts
the otherwise expandable nodes the depth cap refused, and reports them as
`depth_limited_expansions` beside the existing counters. Re-running the same
five targets under the same pinned config:

| Input | Solved | Expansions | Depth refusals | Distinct molecules |
| --- | --- | --- | --- | --- |
| 1 | yes | 3 | 0 | 0 |
| 2 | yes | 10 | 0 | 0 |
| 3 | no | 50 | 340 | 88 |
| 4 | yes | 5 | 0 | 0 |
| 5 | yes | 47 | 418 | 116 |

Input 3's 340 refusals name the limit directly. The counter stays at zero for
the three targets that solved comfortably, so a non-zero value means something.

Input 5 is the result worth keeping: it **solved**, but only after 47 of its 50
expansions, with 418 refusals behind it. It was fighting the same depth cap and
nearly failed for the same reason - which the previous record, reporting only
`requested_route_count_reached`, gave no way to see.

The counter changes no search decision. It asks the same public predicate with
the cap lifted for one node and restores it immediately; routes, cost order,
termination reasons and budgets spent are unchanged. The field is dropped from
the serialized payload when it is zero, so existing search records keep their
content addresses.

## What the search is actually ranking

Input 2 raised a question the routes could not answer: when the engine does not
use a proposed precursor, is that because the model cannot produce the
disconnection, or because it was ranked out? Asking the adapter directly settled
it for input 2 - the disconnection is there, at rank 2 - and the answer turned
out to generalise further than that one input.

The score ChemLab records for a candidate, and turns into the search cost, is a
function of beam rank alone. It carries nothing about the molecule.

Upstream ranks a candidate by the earliest beam position it reached, breaking
ties by how often it repeats across augmentations. Its own docstring says the
raw scores "cannot be directly interpreted as a (log) probability". At the
pinned `augmentation_size` of 1 a candidate occupies exactly one position, so
that reduces to its rank:

| Rank | Score | Search cost |
| --- | --- | --- |
| 0 | 0.969795015 | 0.0307 |
| 1 | 0.028932311 | 3.5428 |
| 2 | 0.001214400 | 6.7135 |
| 3 | 0.000055515 | 9.7989 |
| 4 | 0.000002626 | 12.8501 |
| 5 | 0.000000126 | 15.8842 |

Measured, not inferred: across the 1,865 stored backward predictions in this
tree, every score is reproduced from its rank and candidate count to float32
precision, worst absolute deviation 4.0e-08. Ranks 5 through 9 carry exactly one
value each across all 1,865.

The model's own confidence does exist - the provider records it beside the score,
in `position_prob_tuple`, and ChemLab retains the full metadata in the
prediction record. It just takes no part in the cost. At rank 0 that recorded
confidence spans 0.0000 to 0.9969 across the same predictions while the cost
stays 0.0307. A top-beam guess and a top-beam certainty are the same number to
the search.

Two consequences matter for reading these results:

- Route cost is a sum of per-rank constants, so two routes whose steps sit at
  the same multiset of ranks have identical cost by construction. Ties in the
  route ordering are structural, not coincidence.
- A disconnection offered at rank 2 carries a fixed 6.68 penalty against rank 0
  however good it is. That is the whole explanation for input 2.

Nothing here was changed. The manifest declares the score as a probability and
the planner takes its negative log, which honours the declared direction and the
pinned provider's documented output; the cost transformation, temperature, beam
and augmentation size are all frozen evaluation parameters. The behaviour is now
recorded in `docs/dependency-adaptations.md` and held by
`tests/test_model_score_semantics.py`, which calls the pinned upstream helper
and fails if a later provider starts returning a real likelihood.

## The reactions recovered

Route numbers below are published positions in the bundle, and each carries its
own verification outcome. A route's report is joined to it through the
`report_ref` the bundle's group entry pairs with its `route_ref`; a report holds
no route reference of its own, so that pairing is the only correct join.

A published position is not a cost rank. The bundle groups routes by outcome -
`verified_consistent` before `verified_other_evidence` - so position 1 is the
first route in the first non-empty group, not the cheapest route found.

An earlier draft of this report numbered routes by iterating bundle objects and
named the wrong ones - for input 5 it sent the reader to positions 1 and 4 when
the implausible step is in 4 and 5. The aggregate forward table below never
depended on that ordering and is unchanged.

**Input 1** - the one-step form of the supplied reaction is position 5:

    CCOC(=O)CC(C)=O + N#CCC#N + NN + O=Cc1ccccc1
      ->  Cc1n[nH]c2c1C(c1ccccc1)C(C#N)=C(N)O2

Ethyl acetoacetate, malononitrile, hydrazine and benzaldehyde - the same ethyl
ester the sender wrote, plus the two components the proposal left out. It is
structurally verified, but it is the only one of the five the forward model
contradicts (`forward:s0` fails), and condensing four components in one step is
exactly what this forward model does not confirm.

Positions 1 to 4 stage it through the pyrazolone and are `verified_consistent`,
with no failing check. Position 1:

    CCOC(=O)CC(C)=O + NN                           ->  CC1=NNC(=O)C1
    CC1=NNC(=O)C1 + N#CCC#N + O=Cc1ccccc1          ->  target

Position 4 is the single-step three-component condensation from the pyrazolone
already in stock. So the sender's chemistry is confirmed in its three-component
form, staged; the all-in-one-step version is not.

**Input 4** - position 2 recovers the 2:2 stoichiometry the sender said the
one-line format could not express, as three steps:

    CC(C)=O + N#CCC#N                   ->  CC(C)=C(C#N)C#N
    CC(C)=C(C#N)C#N + CC(C)=O           ->  CC(=O)CC(C)(C)C(C#N)C#N
    CC(=O)CC(C)(C)C(C#N)C#N + N#CCC#N   ->  target

Knoevenagel, then Michael addition of the second acetone, then cyclisation with
the second malononitrile. Net: two acetone and two malononitrile. Its first two
steps are confirmed; only the final cyclisation is contradicted, and it is the
cleanest of the five - every other position fails two forward checks. All five
of input 4's routes are `verified_other_evidence`, none `verified_consistent`.

**Input 2** - all five routes converge on the same last step, an ester to amide
conversion, reaching the target from ethyl cyanoacetate and an isoindoline
rather than from cyanoacetamide directly:

    CCOC(=O)/C(C#N)=C1\NCc2ccccc21 + N  ->  target

The supplied single precursor, cyanoacetamide, does not appear as a terminal in
any recovered route. That is a fact about the five routes, not about the model:
asked for the target directly, the model does propose the sender's
disconnection, third in its beam.

    rank 0  score 0.96980  CCOC(=O)/C(C#N)=C1\NCc2ccccc21 . N
    rank 1  score 0.02893  CCOC(=O)C(C#N)=C1NCc2ccccc21 . N
    rank 2  score 0.00121  CCOC1=NCc2ccccc21 . N#CCC(N)=O      <- cyanoacetamide
    rank 3  score 0.00006  COC(=O)/C(C#N)=C1\NCc2ccccc21 . N

Cyanoacetamide condensing with the lactim ether of isoindolinone is the sender's
chemistry, and it is in the pinned beam. What keeps it out of the five routes is
the score, and the score is a function of rank alone - see the section above. Its
cost is fixed at 6.7135 against 0.0307 for rank 0, whatever the chemistry.
Asking for more candidates cannot change this: `beam_size` is pinned at 10, so
no requested count returns more.

So the search was asked for more routes instead. Raising `route_limit` from 5 to
25 with every other pin untouched - same checkpoints, stock, `prediction_count`
10, `forward_k` 10, 50 expansions, `max_depth` 6, seed 0 - solved in 23
expansions and returned 25 verified routes. **One of them is the sender's
reaction, and the forward model confirms every step of it:**

    O=C1NC(=O)c2ccccc21                  ->  O=C1NCc2ccccc21
    CC[O+](CC)CC + O=C1NCc2ccccc21       ->  CCOC1=NCc2ccccc21
    CCOC1=NCc2ccccc21 + N#CCC(N)=O       ->  target

Phthalimide to isoindolinone, the lactim ether with triethyloxonium, then
cyanoacetamide. It sits in `verified_consistent` with no failing check - the same
standing as the best of the pinned five, and reached from the precursor the
sender actually named. A second route at position 23 uses cyanoacetamide too,
via triethyl orthoformate and benzylamine, but that one has a forward conflict on
its first step.

This is a route-limit effect, not a depth or budget one: the route is reachable
at the pinned depth and well inside the pinned budget. It was simply ranked below
the fifth-cheapest by a cost that reflects beam position rather than chemistry.
So the honest verdict on input 2 is that the proposal was one component short as
written, and right about the component it did name.

**Input 5** - every route forms the spiro-oxindole-pyran from a cyanoacetate
ester, a malononitrile or cyanoacetamide and isatin, then condenses it with
2-aminobenzimidazole. The sender supplied the fused triazaacenaphthylene
pre-formed; the engine builds it instead. Positions 1, 2 and 3 make the
2-aminobenzimidazole from cyanogen bromide and o-phenylenediamine, which is
ordinary chemistry.

**Positions 4 and 5 contain a step that is not sensible as a forward
reaction** - a large drug-like amine fragmenting to 2-aminobenzimidazole:

    NCCN1CCC(Nc2nc3ccccc3n2Cc2ccc(F)cc2)CC1  ->  Nc1nc2ccccc2[nH]1

Disregard those two. Worth saying plainly: the forward checker caught it. Those
two positions are the only ones failing two forward checks rather than one, and
the extra failure is exactly that step, `forward:s1 fail no_matching_product`.
All five of input 5's routes are `verified_other_evidence` with
`forward_status` conflict, so none was presented as forward-consistent.

**Input 3** - position 2 is the eleven-step route; it builds the pyridoxal core,
closes the pyran ring with malononitrile, adds the supplied thiohydantoin, and
phosphorylates the phenol **last**:

    CC(=O)Oc1cnc(C)c(OC(C)=O)c1C(=O)Cl + N#CCC#N
      ->  Cc1ncc2oc(N)c(C#N)c(=O)c2c1O
    Cc1ncc2oc(N)c(C#N)c(=O)c2c1O + O=C1CNC(=S)N1
      ->  Cc1ncc2c(c1O)C(C1NC(=S)NC1=O)C(C#N)=C(N)O2
    COP(=O)(OC)OC + Cc1ncc2c(c1O)C(...)C(C#N)=C(N)O2  ->  target

Two of the three supplied precursors are right: malononitrile and the
thiohydantoin both appear. The pyridoxal 5'-phosphate is the wrong one. In the
target the phosphate sits on the 3-O and the pyran oxygen is bonded straight to
the ring, at the position where pyridoxal carries its CH2OH - so the target is
not reachable from pyridoxal 5'-phosphate, and the phosphate has to go on after
the ring is closed.

## What the forward model says about the recovered routes

The forward checker ran over every step of every exported route during
verification, at the pinned `forward_k` of 10. Those outcomes are recorded in
the bundles and are read here rather than re-run.

| Input | Steps confirmed | Steps not reproduced | Routes consistent |
| --- | --- | --- | --- |
| 1 | 7 | 1 | 4 of 5 |
| 2 | 14 | 5 | 2 of 5 |
| 3 (depth 8) | 46 | 10 | 0 of 5 |
| 4 | 6 | 9 | 0 of 5 |
| 5 | 8 | 7 | 0 of 5 |
| total | 81 | 32 | - |

Confirmed means the forward model reproduced that step's exact product identity
inside its top 10. The pattern is consistent and it is the useful result:

- **The three-component pyranopyrazole step is confirmed at rank 1.**
  `CC1=NNC(=O)C1 + N#CCC#N + O=Cc1ccccc1 -> target`, and the same step from
  either pyrazolone tautomer, all at rank 1. The only step the model failed for
  input 1 is the single-step four-component route.
- **Two of the three steps of input 4's 2:2 sequence are confirmed at rank 1**:
  the Knoevenagel `CC(C)=O + N#CCC#N -> CC(C)=C(C#N)C#N` and the Michael
  addition of the second acetone. The final cyclisation is not reproduced.
- **Input 3's key steps are confirmed**: the pyran closure with malononitrile at
  rank 1, thiohydantoin formation at rank 2, and the **final phosphorylation at
  rank 2**. That is independent support for the ordering the route proposes, and
  for the reading that the phosphate cannot be present before the ring closes.
- Input 2's final amidation and input 5's cyanogen bromide route to
  2-aminobenzimidazole are both confirmed at rank 1.

So the forward model, trained on general patent data and shown none of these
inputs, reproduces 81 of 113 recovered steps. Where it fails it fails in one
direction: steps that condense three or four components at once. Read with the
direct probe above, the model does this chemistry one bond-forming event at a
time; the engine's staged routes are inside its competence and the one-pot
version is not.

Per the engine's own contract, a `conflict` route is still structurally
verified: forward evidence is recorded separately and never pruned the search.
A failure to reproduce a step is not a finding that the step is wrong.

## Reported precedent

Twelve identity lookups were run against the Lowe corpus - each proposed
reaction and each engine-recovered key step. **All twelve returned
`no_exact_reported_match`.**

That number means something only because the same lookup was run as a positive
control over reactions drawn from the library's own stored rows: **60 of 60 were
found**, 1 to 8 matches each. The lookup works; the absences are real.

Lowe covers US patent *grants* to September 2016. These multicomponent
heterocycle condensations are largely journal chemistry, much of it later. No
exact reported match is not a failed reaction check and is not evidence against
the chemistry.

### Template-level precedent, with the mapper registered

`context_precedent` previously could not be evaluated at all. The isolated
mapping interpreter is now built from the project's own `requirements-mapping.lock`
and registered as `lowe-mapped-v1`, so it has an answer, and the answer is **no
complete context support for any of the twelve**.

| | Supplied and recovered | Controls from the library |
| --- | --- | --- |
| reactions | 12 | 60 |
| mapping passes | 9 | 57 |
| exact reported match | 0 | 60 |
| context replay match | 0 | 20 |

Three of the twelve report `validated_mapping_required` rather than a context
result: inputs 1, 2 and 4-at-1:1, the three proposals that are atom-short. Their
mapping cannot give every product atom a source, so mapping-dependent evidence
is withheld instead of being scored. That is the contract working, not a gap.
Three controls were withheld for the same reason.

**How much weight this null carries is the part worth stating.** The exact
lookup found 60 of 60 controls, so its null across the twelve is a strong claim
about the corpus. Context replay found only 20 of the 57 mappable controls, a
sensitivity near 35 per cent on reactions the corpus demonstrably contains. At
that rate, drawing nine nulls in a row happens about 2 per cent of the time, so
the absence is suggestive rather than decisive - and these nine are structurally
atypical multicomponent condensations, exactly the shape a template extracted
from a single reported step is least likely to cover. The remaining controls
divide into 36 `no_complete_context_support` and one
`no_extractable_source_template`.

Every one of the twelve carries `evidence_outcome: unresolved`. Nothing in this
section supports or contradicts the chemistry; it reports what the corpus holds.

## What these results are not

- **Verified means structurally reconstructed.** The verifier rebuilt each
  exported route independently, checked the requested root and every terminal
  against the pinned stock snapshot, and bound every step to its adapter
  prediction record. It says nothing about whether a reaction runs in a flask.
- No feasibility probability or confidence tier is implied or available.
- The verified route count per target is the configured `route_limit`, not a
  count of distinct chemistry. Measured over 527 published routes, half are the
  same plan with one reagent swapped and 1 per cent are tautomer respellings
  that identity-v1 deliberately does not merge; 527 routes carry 242 plans.
- The forward checker's misses are recorded separately from the structural
  results and did not prune the search.
- Input 3's result came from a changed `max_depth`. It is reported beside the
  pinned-config result, not in place of it.

## The re-pinned parameters

On the owner's decision, two frozen parameters changed. The frozen set now lives
in `configs/evaluation.json`, tracked, rather than in an untracked working file;
`configs/local.json` carries the same two values.

| Parameter | Was | Now | Evidence |
| --- | --- | --- | --- |
| `max_depth` | 6 | 8 | Input 3 unsolvable at 6, solved at 8 inside the original 50-expansion budget. Input 5 solved only at 47 of 50 expansions with 418 depth refusals behind it. |
| `route_limit` | 5 | 10 | Input 2's forward-confirmed cyanoacetamide route is cost rank 6. |

`route_limit` 10 rather than 25 because the cost distribution says so. Ranking
the 25 routes of the diagnostic run by `search_cost`:

    rank  1   0.1227     rank  6   6.7748   <- the cyanoacetamide route
    rank  2   3.6348     rank  7   6.8362
    rank  3   3.6348     rank  8   7.1469
    rank  4   3.6655     rank  9   7.1469
    rank  5   6.7748     rank 10   7.1776
                         rank 11  13.8298

Ranks 1 to 10 occupy a single band from 0.12 to 7.18; rank 11 nearly doubles it.
Ten takes the whole band and stops at the gap. Note also that rank 5 and rank 6
carry **identical** cost, 6.7748 - so the old limit of 5 cut the answer off
mid-tie, which is what a cost built from beam rank will keep doing.

Three things this does not do. It does not make the search exhaustive: 10 is
still a cap, and the regeneration run found 79 per cent of its targets bounded
by the old one. It does not address the cause - step cost still reflects beam
position rather than chemistry, and widening the output window only makes that
cheaper to work around. And it does not carry the previous measurements forward:
every figure in `evaluation/reports/regeneration-2026-12-09/` was taken at 5
routes and depth 6, so it describes a configuration that is no longer pinned.
That report now says so. **The 120-target batch has not been re-run, and until
it is there is no recovery figure for the current pins.**

## What the chemist who supplied the inputs said about the reports

The five report PDFs in `pdf/` were sent back to the chemist who supplied the
targets. Four drew comments. This is an informal read, not a scored assessment,
and it is recorded because it is the only external judgement available.

| input | comment | what the engine had published |
| --- | --- | --- |
| 1 | correct to route 5, odd from route 6 | routes 1-6 forward consistent, 7-10 forward conflict |
| 2 | all routes wrong | routes 1-2 forward consistent, 3-10 forward conflict |
| 3 | the target structure itself is wrong, his error | 8 routes, all forward conflict |
| 4 | starting materials right, the logic is a fallacy | 10 routes, none forward consistent |
| 5 | no comment | 8 routes, all forward conflict |

Three things follow, and they are not the same thing.

The structural contracts are untouched by this. No comment disputes that a
route reaches its target, that its terminals are in the pinned stock, or that
its steps bind to their prediction records. That is what the verifier certifies.

The forward checker agreed on input 4, where it declined to call any of ten
routes consistent, and was one position out on input 1. On input 2 it was
wrong: it published two routes as forward consistent that the chemist rejects
outright. `consistent` means the forward model re-predicts the product from
those precursors. Two models agreeing is not evidence that the chemistry is
right, and here it was not.

Input 3 is void as a test of the engine. The target was mis-drawn at source, so
the run planned a different molecule competently; it is not evidence either way.

Input 2 is the substantive failure: the intended chemistry did not appear
anywhere in ten published routes. The chemist offered the correct starting
materials. With those in hand the question becomes answerable rather than
rhetorical - whether the precursor is in the pinned stock, whether the
disconnection lies within `max_depth`, and whether it appears anywhere in the
beam - and that is worth doing before any conclusion about model quality.

## How much of the published list is distinct chemistry

Raising `route_limit` buys slots, not ideas. Measured over 527 published routes
- the five supplied inputs under the re-pinned config, plus all 98 solved runs
of the baseline 120-target batch:

| | routes | share |
| --- | --- | --- |
| published | 527 | |
| tautomer respellings | 6 | 1.1 per cent |
| same plan, one reagent swapped | 266 | 50.5 per cent |
| one-step routes, counted apart | 29 | |
| distinct plans | 242 | |

About 2.2 published routes per distinct plan. Of the 95 baseline runs that
filled all five slots, the number of distinct plans behind them is 1 in 19
runs, 2 in 39, 3 in 23, 4 in 13 and 5 in one - median two. Input 5 publishes
eight routes carrying two plans.

The measurement separates three levels and does not conflate them. Level 0 is
published identity, what the engine counts. Level 1 replaces every molecule with
its RDKit canonical tautomer; two routes that collapse here are one reaction
written twice. Level 2 compares only the step products, so routes that collapse
at level 2 but not level 1 are the same sequence of intermediates reached with a
different starting material - real diversity, thinner than the slot count
suggests, and reported apart from duplication rather than added to it.

One-step routes are excluded from the variant count. A one-step route's product
multiset is just the target, so every direct disconnection would otherwise
collapse into a single "plan"; those are genuinely different disconnections.
Including them put the variant figure at 279 instead of 266.

Controls run before the measurement and abort it on failure: the three
pyrazolone spellings the planner itself emitted must merge, and ethyl, methyl
and tert-butyl acetoacetate, benzaldehyde against malononitrile, and pyrazolone
against methylpyrazole must all stay distinct. No molecule failed
canonicalization, and a molecule that cannot be canonicalized is kept under its
published spelling rather than merged.

Per supplied input:

| input | published | tautomer-distinct | distinct plans |
| --- | --- | --- | --- |
| 1 | 10 | 8 | 3 |
| 2 | 10 | 10 | 5 |
| 3 | 8 | 8 | 3 |
| 4 | 10 | 10 | 3 |
| 5 | 8 | 8 | 2 |

**identity-v1 is unchanged.** Tautomer canonicalization is used here as a
measuring instrument only. Nothing in this section is a proposal to merge
tautomers in identity, search, stock or deduplication, which would be an
identity policy change and is not made here.

This also qualifies the external reading of input 1 recorded above: the first
few published routes are a small number of real ideas written several ways, and
the implausible ones begin where the planner runs out of good proposals and
still has slots to fill.

## Files

- `var/sriram-inputs.json` - the inputs as supplied
- `var/sriram-plans.json` - planner records, pinned config
- `var/sriram-plans-v2.json` - the same runs with the depth-refusal counter
- `var/input3-depth8.json` - input 3 at max_depth 8, original budget
- `var/input2-routes25.json` and `-dump.txt` - input 2 at route_limit 25, every
  other pin unchanged; the cyanoacetamide route is published position 4
- `var/precedent.log` - the twelve exact lookups
- `var/precedent-mapped-40.log` and `.json` - the same twelve with the mapper
  registered, plus the 60 library controls
- `mapping-parity.json` - the mapper parity gate, beside this file
- `pdf/` - one report PDF per supplied input, written by
  `chemlab.reporting.pdf.report_pdf` from bundles re-read through
  `read_bundle`; `pdf/README.md` records the provenance and the file checks
- `var/route-redundancy.json` and `var/redundancy-spec.json` - the distinctness
  measurement and the runs it covers
- Bundles: run IDs in the planner records, under `var/plan-store/bundles/`

The analysis scripts in `var/` are untracked working files, not deliverables.
`var/route_order.py` is the one to reuse: it joins each route to its own
verification report through the bundle group's `report_ref`, which is the only
correct pairing.

## Still open

- **Both parameters have been re-pinned on this evidence**, by the project
  owner's decision: `configs/evaluation.json` now pins `route_limit` 10 and
  `max_depth` 8, and `configs/local.json` matches. See the section below for
  what that invalidates.
- **Context replay is a low-sensitivity instrument.** The mapper is now
  registered and `context_precedent` has been evaluated, but it matched only 20
  of 57 mappable control reactions the corpus itself stores. A null from it is
  much weaker than a null from the exact lookup, and that asymmetry should be
  kept in mind wherever both are quoted together.
- **Mapping is auxiliary and its failures stay visible.** Three of the twelve
  reactions cannot be mapped with complete product-atom provenance because they
  are atom-short as written. Those three carry no context result at all rather
  than a negative one.
- **`max_depth` 6 was too shallow for this chemistry.** Two of five supplied
  targets were depth-bound at the pinned setting; it is now 8.
- **Half the published list is one reagent swap away from another entry.** 266
  of 527 routes; 242 distinct plans. Tautomer non-merging, flagged earlier as
  the cause, accounts for 6 routes across 103 runs - real, but an order of
  magnitude smaller than the reagent variance. Narrowing either one means
  changing deduplication or ranking, which is frozen methodology and the
  owner's decision, so nothing has been changed here.
- **The engine published two forward-consistent routes that the supplying
  chemist rejects outright** (input 2), and the intended chemistry appeared in
  none of ten. Forward agreement between the backward and forward models is not
  evidence of correct chemistry, and this is the first case where that gap is
  attested from outside the project rather than argued from the contract.
- The test suite passes in both places: 439 passed and 3 skipped on the Windows
  host, 442 passed and none skipped in a disposable Linux container mounting
  this tree and the Valence source. All three host skips are environment, not
  coverage: the mapper-interpreter symlink fixture needs a privilege Windows
  withholds, and the two score-semantics tests that call the pinned provider
  need torch, which ships in the pretrained extra. All three run and pass in the
  container, so each contract is covered rather than merely skipped.
