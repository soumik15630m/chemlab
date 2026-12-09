# Proposal: a standalone chemistry reasoning engine

Status: Part A is built in this checkout, with each item's status recorded in
its own section. Part B is built as far as phase 1: the `valence` package in
its own repository, consumed by ChemLab through one thin adapter. Working name
**Valence** (placeholder). Sections below that describe unbuilt work say so.

This document collects every enhancement proposed so far, in two parts. Part A is
the near-term work on ChemLab as it stands: cheap, high-yield, no new subsystem.
Part B is the full engine - a five-layer chemistry reasoner with a deterministic
refutation core and a calibrated learned layer on top.

Decisions this document is written against, as chosen:

| Question | Chosen |
| --- | --- |
| Architecture | Hybrid: learned judgement may reject, under conformal guarantees |
| Rule layers | All four: conservation, reactivity, mechanism, physical |
| Where it lives | Standalone product, research prototype internally, consumed by ChemLab |
| Grounding | All four: hand-encoded rules, Lowe corpus, HTE/ORD yields, computed QM |

---

## 0. The measurement that motivates all of it

From `evaluation/reports/chemical-reference-2026-10-31/metrics.json`, across both
splits of the 1,000-row expert benchmark:

| Verdict | expert-plausible | expert-implausible |
| --- | ---: | ---: |
| support | 265 / 500 | 69 / 500 |
| contradiction | 2 / 500 | 78 / 500 |
| unresolved | 233 / 500 | 353 / 500 |

Three readings drive the whole design.

**The engine has exactly one falsifier.** Only `listed_atom_sources` can return
`fail`. Everything else either finds positive evidence or returns a permanent
`unknown`.

**That one falsifier is the best signal in the system and it is barely used.**
Contradiction is ~31:1 enriched on implausible proposals (15.2% vs 0.5% on the
development split) yet fires on only 16% of them. Nothing in the repo records
that it is the strongest discriminator; it was never measured.

**Positive evidence is weak and almost entirely analogy.** Support is ~4:1
enriched. In the development split, exactly **1 of 216** supported plausible
proposals had exact precedent - the rest is template analogy, which
`docs/reaction-checking.md` already concedes is "a structural analogy" and not
validity.

Conclusion: accuracy is bounded by **falsifier coverage**, not by generation
quality or ranking. 71% of bad proposals end `unresolved` because there is no
rule capable of objecting. Every layer below is justified by which refutations
it makes available.

---

# Part A - near-term work on ChemLab

These need no new subsystem and should land first regardless of what happens
with Part B.

## A1. Atom accounting: what counting can and cannot refute

Status: **built**, but not in the form first proposed. That formulation was
wrong, and the correction is recorded here rather than erased.

`atom_inventory` compares element *presence*, not counts:
`missing = {symbols in product} - {symbols in precursors}`. The per-element
counts are computed and stored in the payload, then never used for the verdict.

The naive fix - demand equal counts - is wrong, and not only for the reason the
existing policy gives ("counts alone cannot reject when coefficients are
absent"). It is wrong because **carbon-bearing by-products are routinely
unlisted**. Checked against this repository's own reaction fixtures:

| Reported reaction | Element flow | Closed balance would | Deficit rule |
| --- | --- | --- | --- |
| Boc deprotection, C12 to C7 | carbon leaves as unlisted isobutylene and CO2 | refute a real reaction | silent |
| Suzuki coupling | boron leaves in an unlisted borate | refute a real reaction | silent |
| biphenyl to benzene, C12 to C6 | the second ring leaves as unlisted benzene | refute a real reaction | silent |
| benzene to toluene, C6 to C7 | carbon appears from nothing | refute correctly | silent |
| benzene to fluorobenzene | fluorine appears from nothing | refute correctly | refute correctly |

An earlier draft of this section claimed integer balance "refutes" the last
three rows at unchanged epistemic cost. Rows one to three show the price: the
same rule refutes three ordinary reported transformations. A refuter that fires
on Boc deprotection is not stronger evidence, it is a worse instrument.

What shipped instead, in Valence L1:

- `L1.balance.deficit` is the refutation. It fires only when a product element
  has **zero supply** among the represented inputs and that element is outside
  the omittable set (H, O, halide, alkali and common metal counter-ions, which
  arrive in unlisted reagents). This keeps the existing check's scope -
  represented inputs only - and adds isotope and multi-element coverage.
- `L1.balance.closure` is an **estimate**, not a refutation. It reports the
  per-element surplus and deficit so the asymmetry stays visible: precursor
  atoms vanishing is ordinary, because by-products are unlisted.
- Feasibility of positive coefficients is decided exactly, over `Fraction`, by
  Phase-I simplex with Bland's rule in `valence/linalg.py`, with bounded integer
  enumeration where an exhaustive answer is required. No floating-point
  tolerance decides a refutation.

The consequence is stated rather than hidden: **counting cannot refute
benzene-to-toluene.** The strong falsifier for an invented carbon is the atom
map (A3), not arithmetic.
`tests/test_valence_boundary.py::test_counting_alone_does_not_contradict_an_invented_carbon`
records that limitation so it cannot be quietly forgotten.

## A2. Promote the forward round-trip

Status: **built as an opt-in profile, and measured; promotion refused.**

`forward_check` in `chemlab/evidence/checks.py` returns `fail` /
`no_matching_product` but was unconditionally `mandatory=False`, so
`disposition()` ignored it: a step the project's own forward model refuses to
reproduce received a clean disposition.

`RunConfig.forward_profile` now follows the existing `mapping_profile`
precedent. Under `round-trip-required` the forward check is mandatory, a
contradicted step makes the route `rejected`, an unavailable forward model
leaves it `unresolved` rather than verified, and the report records
`verification-v1.3`. The default `auxiliary` is byte-identical to the previous
behaviour - the field is dropped from the encoding at its default, so no
existing report's content address moves.

It is **not** the default, and now that is a measured decision rather than a
pending one. `scripts/measure_forward_round_trip.py` ran the registered
ForwardChimera checkpoint over all 814 development rows - 813 fresh CPU
inferences at the checkpoint's own beam size of 10, seed 0, float32 - and the
gate reads:

| | Expert-implausible | Expert-plausible |
| --- | ---: | ---: |
| refuted (`no_matching_product`) | 257 / 408 | 18 / 406 |
| incomplete (`predictor_error`, `stereo_ambiguity`) | 35 / 408 | 20 / 406 |
| reproduced in top 10 | 116 / 408 | 368 / 406 |

The false-failure rate is 18/406 = 4.4%, bounded at 6.5% with 95% confidence,
against the 0.4% ceiling the project took from what contradiction costs. It
misses by an order of magnitude, so no larger sample rescues it. Worse, a
mandatory check that cannot complete leaves a route unresolved: counting the 35
errors and ambiguities, 38 of 406 expert-plausible proposals - 9.4% - would not
reach verified. The check is a real discriminator (likelihood ratio 14.2) and
still the wrong thing to make mandatory.

So `auxiliary` stays the default and `verification-v1.3` stays opt-in. What the
profile is for is a caller who has said in writing that they would rather lose
one route in ten than accept a step their own checker cannot reproduce. The
result is recorded in
`evaluation/reports/evidence-discrimination-2026-12-09/`.

## A3. Atom provenance under a complete map

Status: **built** as `L1.provenance.atom_map`, reported to ChemLab as
`mapped_product_provenance`.

When a mapping is valid *and* complete, every product heavy atom has a named
precursor origin, so demand it. Under a complete self-consistent map an
unsourced product atom is a refutation at the atom level rather than the element
level. This is the check that catches benzene-to-toluene, which A1 cannot.

It is reported but not yet contradicting: it is excluded from
`valence_boundary.CONTRADICTING` until its false-refutation rate on mapped
corpus rows is measured, because auxiliary mapping failure must stay visible
rather than become a verdict.

## A4. Mine the cases no rule can object to

Status: **built and run on the pinned labelled set**, with the question
generalised because the original framing turned out to be the wrong one.

The labelled set was recovered: the protocol pins it by git blob
(`0db2fcb2...`), byte count (90374) and sha256, and the Hugging Face dataset
`insilicomedicine/URSA-benchmarking-sets` at the pinned revision matches all
three, so it is byte-for-byte the file the frozen evaluation used. The GitHub
source named in the protocol no longer resolves.

The original framing - mine the 69 implausible proposals that got support - is
not reproducible here and would be thin anyway. Support in the frozen run came
almost entirely from context precedent, which needs the auxiliary RXNMapper
worker that is not available in this environment; with exact precedent alone,
support fires on 0 of 408 implausible proposals. The real coverage gap is
larger and needs no mapper: **344 of 408** expert-implausible proposals end
`unresolved`, which means no check in the engine is capable of objecting.

`scripts/mine_uncaught_implausible.py` lists all 344 and groups them by
transformation signature - the groups consumed and installed, from the Valence
L2 group delta. 181 signatures over 344 rows, so 156 are singletons and are
listed unranked; of the 25 seen three or more times the sharpest are
`carboxylic_acid -> ketone` (9 uncaught, 0 plausible), `acid_halide -> ketone`
(8, 0), `aryl_halide -> amine+aniline` (4, 0) and `none -> nitro` (3, 0).
`none -> nitro` is instructive: a nitro group installed with nothing to supply
it, which the conservation layer cannot refute because nitrogen and oxygen are
in the omittable set.

Development partition only. A signature is a question for a chemist, not an
obligation: writing a rule that refuses these signatures because they separate
this sample would be fitting the development partition, so none was written.
Full output in `evaluation/reports/evidence-discrimination-2026-12-09/`.

## A5. Route-level corpus precedent

Status: **built** as `chemlab/evidence/reaction_routes.py`, exposed as
`chemlab reported-routes`.

The product index added by the corpus-first work makes this cheap. Preserved
rows chain by intermediate identity into a reaction graph, and the search
returns **routes** whose every step is a reported claim and whose every terminal
is in the pinned stock snapshot. A target two steps from a documented
intermediate is far better evidenced than five model steps.

The contracts it carries, each with a seeded-defect test:

- molecular ancestor recurrence is rejected, so no route passes through its own
  ancestor even where the corpus contains the cycle;
- every terminal is checked against the pinned stock snapshot, and a terminal
  outside it is an error rather than a route;
- distinct route identities are counted and duplicate row provenance is kept as
  a count, never collapsed;
- logical expansions are the primary budget **including memo hits**, with actual
  library lookups recorded separately;
- an in-stock target is an availability result, explicitly not a route;
- budget or depth exhaustion is a recorded limit, never evidence that the target
  cannot be made.

## A6. Publish a likelihood ratio per check

Status: **measured, both ways.**

No check in the repo had a published discriminative power.
`evaluation/reports/evidence-discrimination-2026-12-08/` records the outcome
classes derived from the frozen metrics: contradiction is **39:1** pooled
(unbounded on the final-reference partition, where it fired on 16 of 92
implausible proposals and none of 94 plausible ones), support is **0.3:1** -
commoner on *plausible* proposals, but far too weak to carry a verdict - and
unresolved is 1.5:1. That report also records that the live policy hash no
longer matches the one those counts came from, so they are not silently reused
as current.

`evaluation/reports/evidence-discrimination-2026-12-09/` scores the labelled
reactions directly, on the development partition, against the restored 1.69M
row reported-reaction library:

| Finding | Expert-implausible | Expert-plausible | Likelihood ratio |
| --- | ---: | ---: | ---: |
| contradiction (any cause) | 64 / 408 | 2 / 406 | 31.8 |
| `element_sourcing` (Valence L1) | 19 / 408 | 0 / 406 | unbounded |
| `structural_isolability` (Valence L2) | 2 / 408 | 0 / 406 | unbounded |
| support | 0 / 408 | 1 / 406 | 0.0 |
| unresolved | 344 / 408 | 403 / 406 | 0.85 |

The new obligations raised contradiction coverage from the frozen run's 62/408
to 64/408 with 0 false refutations of their own on 406 plausible proposals. They
are still advisory, and section 10 says why: 0/406 bounds the rate at 0.0074 at
95% confidence, and the project's own ceiling is 0.004.

One limitation holds across both reports. The archive was built under RDKit
2026.09.1 and the library refuses to open under anything else, because
identity-v1 is bound to its RDKit; these measurements run in an environment
pinned to that version while the development environment has drifted to
2026.09.3.

---

# Part B - the Valence engine

## 1. What it is, and the one thing it refuses to do

Valence answers one question about a proposed transformation or route:

> Which of our chemical knowledge is *inconsistent* with this claim, and what
> remains unknown?

It never answers "will this work". That question requires an experiment. The
engine's product is a **verdict with a derivation**, not a score.

The design problem created by the chosen hybrid architecture is that a learned
rejector can be wrong silently and inexplicably. The resolution is section 6:
verdicts carry a *kind*, kinds have different logical force, and they are never
averaged into one number.

## 2. Layer stack

```
 L5  learned judgement      proposers, conformal feasibility, surrogates
 L4  physical               barriers, thermodynamics, descriptors (xTB / MLIP)
 L3  mechanism              elementary steps, arrow pushing, mechanism search
 L2  reactivity             groups, compatibility, protecting groups, selectivity
 L1  conservation           mass, charge, redox, valence, atom provenance
 L0  structure and species  identity, tautomers, resonance, protonation, stereo
 ---------------------------------------------------------------------------
 L6  adjudication           verdict algebra; the only public surface
```

Each layer may only consume layers below it. L4 is gated on L3: a barrier is
meaningless without an elementary step to put it on. L5 may *propose* into any
layer but may not *refute* except through L6's conformal path.

## 3. L0 - structure and species

The key distinction, and the thing identity-v1 is not built for:

- **`Identity`** - exact, canonical, citable. Preserves stereo, isotopes,
  charge, fragments. This is ChemLab's identity-v1 and it is correct for
  provenance.
- **`Species`** - an *ensemble* of states: tautomers, resonance contributors,
  protonation states with pH-dependent populations, conformers, radical and
  oxidation states.

Mechanistic reasoning needs the *reactive* state, not the canonical one. An enol
attacks; the canonical ketone tautomer does not. A rule suite that reasons over
canonical SMILES will mis-fire on a large fraction of carbonyl chemistry. Every
rule declares which notion it operates on.

Hazards to pin explicitly, because each silently changes which rules fire:

- aromaticity model (RDKit, Daylight and OpenEye disagree; pick one, version it);
- tautomer enumeration bounds and the canonical tautomer choice;
- explicit versus implicit hydrogen handling;
- atropisomers and other non-centre stereogenicity;
- radical and formal-charge conventions for organometallics.

## 4. The deterministic layers

### L1 - conservation (force: refutation)

Hard arithmetic. Cheap, complete, and the only layer that can refute without
qualification.

| Rule | Refutes |
| --- | --- |
| Integer atom balance (A1) | No positive integer coefficients exist |
| Charge balance | Net charge unaccounted by listed ions |
| Oxidation-state bookkeeping | Net electron change with no listed oxidant or reductant |
| Valence and octet | Impossible valence or unexplained hypervalency |
| Atom provenance | Product atom with no mapped source under a complete map |

Redox is the underrated one. Oxidation-state assignment for organics is
deterministic under a stated convention, so "this claim reduces the substrate by
two electrons and lists no reductant" is a refutation available today and
implemented nowhere.

### L2 - reactivity and compatibility (force: refutation and consistency)

Where route-level nonsense lives. ChemLab's docs already concede that per-step
support "does not prove experimental compatibility across the route"; this layer
is that concession, implemented.

- **Functional group ontology** - typed and hierarchical (carbonyl to ester to
  activated ester), SMARTS-backed with inheritance so a rule can target the
  right level of generality. Flat SMARTS lists do not compose.
- **Reactivity descriptors** - electrophilicity and nucleophilicity classes,
  pKa, steric bulk, arene directing and activating effects.
- **Compatibility matrix** - reagent class by functional group, to
  `survives` / `destroyed` / `competes`. A route whose step 2 requires a reagent
  that destroys a group step 5 depends on is refuted *as a route*, even though
  every step is individually fine. This is the single most common complaint
  chemists have about ML routes.
- **Protecting-group calculus** - install before, remove after, orthogonality
  sets. A route that silently ignores a reactive group is refuted.
- **Chemoselectivity obligation** - if two sites could react and the claim says
  only one did, that needs an explanation: differential reactivity, a directing
  group, or a protecting group. With no explanation it is `unknown` with a named
  reason; if the *less* reactive site reacted unexplained, it is a refutation.
  Almost nobody implements this, and it is where bad reactions hide.

### L3 - mechanism (force: consistency; never refutation)

Upgrades "template analogy" to "expressible as a sequence of known elementary
steps". Open research, and the most valuable layer if it works.

Elementary step library, four families:

- **polar** - nucleophilic addition and substitution, leaving-group departure,
  proton transfer, carbocation and anionic rearrangement;
- **radical** - hydrogen atom transfer, addition to pi systems, beta-scission,
  recombination, single-electron transfer;
- **pericyclic** - cycloaddition, electrocyclic, sigmatropic, with orbital
  symmetry constraints;
- **organometallic** - oxidative addition, transmetalation, migratory insertion,
  beta-hydride elimination, reductive elimination.

The fourth family is not optional. Most patent chemistry is Pd, Ni and Cu
catalysis, and the classical arrow-pushing taxonomies in the literature cover it
poorly. Omitting it means the mechanism layer returns `unknown` on the majority
of the corpus.

**Mechanism search** is itself a best-first search with a budget, a cost model
and a termination reason - structurally the same problem ChemLab already solved
for retrosynthesis, and the existing search machinery is the right model to
copy. Expect combinatorial explosion; budget it and report exhaustion honestly.

The critical epistemic rule: **failing to find a mechanism is `unknown`, never
refutation.** The step library is incomplete by construction. A system that
treats "I could not explain this" as "this is impossible" becomes a confident
liar, and that failure mode would discredit everything else in the stack.

### L4 - physical (force: estimate with declared error)

Gated behind L3, because a barrier needs an elementary step.

- geometry: ETKDG embedding, force-field refinement, GFN2-xTB optimisation;
- barriers: double-ended transition-state search (GSM or NEB) at semiempirical
  level, with ML barrier predictors as a triage filter;
- thermodynamics: free energy of the overall transformation - cheap, and it
  catches genuinely impossible claims without needing a mechanism;
- selectivity: Fukui indices and local descriptors give a predicted site of
  reaction; compare with the claimed site. This converts a permanent
  `selectivity: unresolved` into an occasional refutation;
- solvation and pKa shifts feeding back into L0 protonation states.

Two honesty constraints. Semiempirical barriers carry roughly 3-5 kcal/mol error
at best, which is about three orders of magnitude in rate - so a barrier may
refute only when it exceeds what the claimed conditions could supply by a margin
far wider than that error, and the verdict must say it is model-dependent.
Second, geometry optimisation is not bitwise reproducible across BLAS builds and
thread counts; either pin them or declare barriers as approximate with a
recorded tolerance. Do not pretend to determinism here.

## 5. L5 - learned judgement, and how it is allowed to reject

Three distinct roles, which must not be conflated:

**Proposers.** An ensemble - template-based, template-free, graph-edit. Ensemble
disagreement is a flag, never a score.

**Conformal feasibility.** The only legitimate route to learned rejection.
Instead of a confidence number, produce a prediction set with a coverage
guarantee: *under exchangeability with calibration set C, the true answer falls
outside this set with probability at most alpha.* That is a statistical claim
about the procedure, not a chemical claim, and it is falsifiable by
construction. Each such verdict names its calibration set hash and its alpha.

**Surrogates.** Learned stand-ins for expensive L4 quantities - barriers, pKa,
site reactivity - labelled as surrogates and carrying their own validation
error, never presented as computed values.

Three constraints on learned rejection:

1. A learned rejection may never be the sole cause of a refutation at full
   strength. It downranks, or it rejects at a caller-chosen alpha.
2. The route record states how many candidates learned judgement removed, at
   what alpha. "Show me what the net threw away" must always be answerable.
3. **A rejector trained only on the Lowe corpus is illegitimate.** The corpus
   records successes. A model that has never seen a failure cannot recognise
   one; it can only learn what is unusual, which is not the same thing. This is
   exactly why the HTE and ORD grounding matters: measured zero yields are the
   only data in the field that license saying something does not work. Train the
   rejector there, and treat the corpus as a source of positives only.

## 6. L6 - verdict algebra

The whole hybrid stands or falls here. Most systems cheat by averaging
heterogeneous signals into one plausibility number, which destroys the
distinction between proof and guess. Valence instead types its verdicts:

| Kind | Source | Force |
| --- | --- | --- |
| `refutation` | L1, L2 rule derivation | Inconsistent under declared scope |
| `consistency` | L2, L3, precedent | Not inconsistent. Never proof |
| `estimate` | L4 | Numeric with declared error |
| `conformal` | L5 | Procedure-level coverage claim at alpha |
| `unknown` | any | No rule applies. Terminal, first-class |

Combination rules:

- Any `refutation` decides the verdict, and the derivation is attached. No
  quantity of `consistency` overrides it.
- Every refutation prints its scope. "Inconsistent given the represented
  species" is not "impossible".
- `consistency` never upgrades to proof, however much accumulates.
- `conformal` rejection is reported separately and is reversible by raising
  alpha.
- `unknown` is never silently converted into anything else.

Every verdict carries: kind, derivation or model reference, scope statement,
ruleset version, and measured error rate where one exists.

## 7. Ranking: falsification survived, not plausibility

With typed verdicts and measured likelihood ratios (A6), routes can be ranked by
**how hard the engine tried and failed to break them** rather than by a
plausibility score. A route that survived forty independent discriminative
checks is better evidenced than one that survived three, and that statement is
defensible in a way "0.87 plausibility" is not.

Each route carries a falsification budget spent, which checks were applicable,
and the measured discriminative power of each. Routes rank by surviving checks
weighted by likelihood ratio. This fits ChemLab's existing evidence-obligation
vocabulary exactly and is genuinely unlike how other retrosynthesis tools rank.

A related second-order idea worth prototyping: rank by **expected cost to
discover failure**. A four-step route with three cheap robust steps and one risky
final step is operationally better than four medium-risk steps, because you
learn about the risk early and cheaply. Nobody does this.

## 8. Infrastructure

The deterministic properties worth engineering, mostly patterns this repository
already proves out:

- **Content-addressed verdicts.** A verdict is a pure function of inputs,
  ruleset version, model versions and policy, so it is cacheable and replayable.
- **Rule provenance.** Every rule carries an id, a literature citation, an
  explicit scope statement, and test cases. A rule with no test demonstrating it
  *fires* is dead code and does not ship.
- **Ruleset versioning with real semantics.** Adding a refutation rule is a
  breaking change: routes that passed may now fail. Rulesets need major
  versions, and a consumer pins one.
- **Worker isolation and deadlines** for mechanism search and xTB, following the
  existing Pebble pattern - timeouts stay errors and can never become positive
  evidence.
- **Coverage reporting.** The ruleset is permanently incomplete. Every report
  states what fraction of the claim it was able to examine. Hiding coverage is
  how a tool becomes trusted for the wrong reasons.

## 9. The boundary with ChemLab

The chosen position - research prototype internally, standalone product,
consumed by ChemLab - works, with one unavoidable exception that should be
stated plainly.

"No contracts" cannot hold at the boundary. If a Valence verdict is to appear in
a ChemLab evidence bundle, it must carry provenance, or ChemLab's content
addressing and replay guarantees break. The resolution is to make the stable
surface as thin as possible:

- **one** versioned module, `valence.verdict`, exporting the verdict envelope:
  payload, kind, scope, ruleset hash, model hashes, policy hash, replay token;
- everything behind that envelope is free to churn with no compatibility
  obligation;
- ChemLab pins a ruleset major version and treats a Valence verdict exactly as
  it treats a mapping provider's output today - an external artifact with
  recorded provenance, not an authority.

This gives research speed internally and consumability at the edge.

As built: `chemlab/adapters/valence_boundary.py` is that single seam. It imports
`valence` and `valence.verdict` and nothing else, pins both
`valence-verdict-v1` and ruleset major `0`, and refuses to interpret a verdict
outside them. Of the seven rules it reports, only two may contribute a
contradiction. Valence verdict kinds are translated into ChemLab check statuses,
and the scope string travels with every entry, because dropping it would turn a
scoped finding into a claim of impossibility.

One loose end, stated rather than papered over: `valence-chem` is installed into
the environment but is **not declared** in `pyproject.toml`, because the package
is not published anywhere a resolver can reach. Until it is pushed and pinned -
by commit, not by bare name, so a PyPI name cannot be substituted - a fresh
ChemLab install will not import `chemlab.evidence.chemical_checks`.

## 10. Validation - how we would know the ruleset is right

**False refutation is the catastrophic failure mode.** A rule that is 99% right
still destroys the tool if the 1% kills good chemistry, because a chemist who
sees one wrong rejection stops trusting every rejection. ChemLab's current false
contradiction rate is 2/500 on expert-plausible proposals. That number must not
rise.

The gate: no rule is promoted to mandatory until it is measured on the
expert-plausible set and shown not to raise the false refutation rate. Rules
ship advisory first and earn promotion.

As built, the gate reads a **one-sided Clopper-Pearson upper bound** rather than
the observed rate, and that distinction turned out to decide the outcome. The
two Valence rules that reach ChemLab caused 0 false refutations on 406
expert-plausible proposals. On the observed rate both would have been promoted
on an estimate of zero; on the bound, 0/406 gives 0.0074 at 95% confidence,
which does not clear the 0.004 ceiling. It takes 748 consecutive clean samples
to clear it, so both stay advisory and the benchmark is simply too small to
promote anything. `valence.ruleset.required_clean_sample` computes that figure
and `promote` refuses below it.

Four grounding tiers, matching the chosen data sources:

1. **Hand-encoded rules** - reviewable individually, each with a citation and
   tests. Mutation-test the ruleset, a technique already used in this repo.
2. **Lowe corpus (1.69M rows, already here)** - positives only. Use it to
   measure coverage and to catch rules that wrongly refute documented chemistry.
   Any rule that refutes a reported patent reaction is presumed wrong until
   shown otherwise; this is a powerful and cheap regression suite.
3. **HTE and ORD yield data** - measured failures. Trains the conformal
   rejector, and lets us ask the question nobody can currently answer: does a
   verdict correlate with measured yield?
4. **Computed QM** - a reference for L4 surrogates, and spot-validation of
   barrier claims against higher theory on a small set.

Then the thing that actually closes the loop: **prospective validation.** Freeze
the policy, predict N routes, have a chemist or an automated platform run them,
publish the hit rate. Until that exists, this engine - like every other
retrosynthesis tool - has zero measurement of whether its verdicts predict
anything experimental.

## 11. Phasing and honest effort

| Phase | Content | Effort | Ships |
| --- | --- | --- | --- |
| 0 | L0 + L1, verdict envelope, benchmark harness, false-refutation gate | weeks | ChemLab consumes conservation refutations |
| 1 | L2 reactivity, compatibility matrix, PG calculus, selectivity obligation | months | Route-level refutation |
| 2 | L5 conformal layer trained on HTE negatives, ensemble proposers | months | Calibrated rejection with stated alpha |
| 3 | L3 elementary steps and mechanism search | research, 6+ months | Mechanistic consistency |
| 4 | L4 physical, gated on L3 | research + compute | Barriers, computed selectivity |

Each phase must ship a measured delta on the 1,000-row benchmark: refutation
sensitivity up, false refutation rate flat.

Stated plainly: Phases 0 and 1 are a real product and are achievable. Phase 3 is
a PhD-scale problem and should be budgeted as research, not as a feature. Phase 4
needs compute infrastructure that does not exist in this project yet. The value
is heavily front-loaded - Phase 0 alone converts the demonstrated arithmetic gaps
from `unresolved` into refutations.

## 12. Risk register

| Risk | Severity | Mitigation |
| --- | --- | --- |
| False refutation kills correct chemistry | Fatal to trust | Advisory-first promotion gated on the plausible set; Lowe corpus as a no-refute regression suite |
| Learned rejector trained on success-only data | Invalidates L5 | Train rejection on HTE/ORD measured failures only |
| L3 combinatorial explosion | Phase 3 stalls | Budgeted search with honest exhaustion reporting, as ChemLab already does |
| Semiempirical barrier error 3-5 kcal/mol | Overclaiming in L4 | Refute only beyond a wide margin; always mark model-dependent |
| Non-reproducible geometry optimisation | Determinism claim is false | Pin threads and BLAS, or declare tolerances rather than claiming determinism |
| Aromaticity and tautomer model drift | Silent rule mis-firing | Pin one model, version it, test rules against both conventions |
| HTE data is narrow in reaction scope | L5 does not transfer | Report conformal coverage per reaction class, refuse to extrapolate |
| Ruleset permanently incomplete | Misplaced trust | Mandatory coverage reporting in every report |

## 13. Where this stands

Built in this checkout:

1. **A1** - deficit refutation and open-stoichiometry estimates, in Valence L1.
   The closed-balance version this document originally proposed was dropped
   after it refuted three reported transformations.
2. **A3** - mapped product provenance, reported but not yet contradicting.
3. **A5** - route-level reported precedent, with its budget accounting.
4. **A2** - the forward round trip as an opt-in mandatory profile, measured on
   the development partition, and left opt-in because it refuses 4.4% of
   expert-plausible proposals against a 0.4% ceiling.
5. **A6** - outcome likelihood ratios, measured and frozen.
6. **Phase 0 and 1 of Valence** - the package, the verdict algebra, the
   conformal layer with its calibration guards, L1, L2 and L3, and one thin
   ChemLab adapter.

7. **A4 and A6** - run on the pinned labelled set and the restored 1.69M row
   corpus, with the coverage gap quantified rather than estimated.
8. **L1 skeleton provenance** - formed bonds, closed rings and unsourced
   product atoms, measured against the expert labels and deliberately left as
   an estimate: likelihood ratio 1.62, against 31.8 for a deterministic
   contradiction, so it is reported and never ranked on.
9. **End-to-end regeneration** - 98 of 120 pinned targets returned a route the
   verifier reconstructed, with declined expansions counted separately so a
   missing route is not read as absent chemistry.

Still blocked, and each for a different reason:

- **Promoting any rule to mandatory** needs a larger labelled reference set.
  748 clean expert-plausible samples are required to bound the false-refutation
  rate under 0.004 at 95% confidence; the benchmark supplies 406 in the
  development partition, and spending the frozen 94 would not close the gap.
- **Promoting the forward round trip by default** is not blocked; it is
  refused. The measurement ran and the checkpoint refuses expert-plausible
  chemistry eleven times more often than the ceiling allows (A2). Nothing short
  of a better forward model changes that, and training one is out of scope.
- **Context precedent and atom provenance on real data** need the auxiliary
  RXNMapper worker the frozen run used, which is not available here. Without it
  support collapses to exact precedent, which fires once in 406.
- **Phase 2 (the learned layer)** has its machinery and its calibration guards
  but no calibrated model. The A4 output is the evidence for whether a scoring
  rejector could earn its place, and it says the signature space is too sparse
  to carry one: 181 signatures over 344 rows.

Next, in order: a chemist review of the top A4 signatures, a larger labelled set
so promotion becomes possible, and a mapper worker so the mapping-dependent
evidence can be measured at all. L4 stays dropped on the evidence in section 4.

## 14. Open questions

- **Naming.** "Valence" is a placeholder; the package name needs checking
  against PyPI before anything is published.
- **Licence for the HTE and ORD data**, per source, before ingestion. ChemLab is
  Apache-2.0 and its corpus is CC0; the HTE sets are not uniformly so.
- **Who reviews the rules.** Hand-encoded chemistry needs a chemist reviewer.
  Without one, the ruleset is my guesses with citations attached.
- **Which reaction classes to target first.** The corpus is dominated by amide
  couplings, Suzuki couplings, Buchwald aminations and deprotections. Rules
  covering those four classes would reach a large fraction of real queries;
  general coverage is a much longer road.
- **Nothing here has met real data.** The Lowe index in this checkout is still an
  unpulled Git LFS pointer, so every corpus-scale estimate in this document is
  from the recorded manifests, not from a run.
