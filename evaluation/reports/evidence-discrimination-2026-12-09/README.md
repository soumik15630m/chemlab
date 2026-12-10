# Evidence discrimination on the pinned labelled set, 2026-12-09

What every check in the engine is worth, measured rather than asserted. The
earlier report in `../evidence-discrimination-2026-12-08/` derived outcome-class
ratios from the frozen metrics file alone; this one scores the labelled
reactions directly.

## Provenance

The labelled set is `URSA-reaction-plausibility-bench-2026.csv` from the
Hugging Face dataset `insilicomedicine/URSA-benchmarking-sets` at revision
`42fd2f24df04e2b24836a3019342f396e06c1209`, verified byte-for-byte against the
pinning recorded before this work:

| Quantity | Pinned in | Value |
| --- | --- | --- |
| git blob | `configs/chemical-evaluation/protocol.json` | `0db2fcb2979fa00d5e633fd876e29978e5c60653` |
| byte count | same | 90374 |
| sha256 | `chemical-reference-2026-10-31/metrics.json` | `052ca46969e3a17927b9e6ba148e318d700d67dc7eacde64011187fa3e95e652` |

All three match, so this is the same file the frozen evaluation used. The
GitHub source named in the protocol no longer resolves; the Hugging Face
dataset does.

The reported-reaction and context libraries are the LFS archive
`artifacts/reaction-knowledge-v1.zip`, restored to `source_ref`
`781b4fcdcbd693a69ef38e0934b25483a6227c5ada4969f338d876bd74795250` and
`context_ref` `d2b7ea1845c3d71c281d42787f3d7f6d561a19764db9500dc7ccee7b086c2b62`
- the same refs the frozen knowledge snapshot names. 1,693,472 reported
reactions, 181,033 distinct contexts.

The archive was built under RDKit 2026.09.1 and the library refuses to open
under any other version, because identity-v1 is bound to its RDKit. These
measurements therefore run in a separate environment pinned to 2026.09.1; the
development environment has drifted to 2026.09.3.

## Scope

Development partition only: 408 expert-implausible and 406 expert-plausible
proposals, joined to `chemical-reference-2026-10-31/references.json` by
identity-v1 key. All 1,000 keys reproduce from the recorded product and
precursors, so the join is exact.

The 186 final-reference identities are excluded from precedent evidence, as the
protocol requires, and the frozen partition is neither scored nor mined here. No
rule in this work was designed against it.

Two limitations bound everything below:

- **No atom mapper.** The frozen run used an auxiliary RXNMapper worker that is
  not available here, so `context_precedent` cannot be consulted and the only
  positive evidence available is exact precedent.
- **Expert labels are judgements, not experiments.** A ratio here is
  discriminative power against a human label, never evidence of chemical truth.

## Correction, same day: two of these rows were a false refutation

> The numbers below this line are left as they were measured and are no longer
> current. `structural_isolability` was refuting fused rings. See
> `../valence-false-refutation-2026-12-09/` for the defect, the fix and the
> rerun.

The `structural_isolability` row below reads 2/408 on expert-implausible
proposals and 0/406 on plausible ones, which looked like free coverage. It was
not. Measuring the same Valence rule against 5,000 reported reactions showed it
firing on 50 of them, every one a **fused** ring junction rather than a bridged
one: its bridgehead test accepted any carbon in two rings with three ring
bonds, which a ring-fusion carbon also satisfies. Steroid enones were being
refuted.

All four species behind these two rows are fused junctions, 6-6 and 4-6. The
expert called those rows implausible, so the rule looked right; it was right by
accident and wrong in its stated reason, citing Bredt's rule on compounds with
no bridgehead.

After the fix, on the same pinned set with the same `library_ref`,
`context_ref` and 408/406 counts:

| Finding | This report | Corrected |
| --- | ---: | ---: |
| contradiction (any cause) | 64 / 408 | 62 / 408 |
| `structural_isolability` (Valence L2) | 2 / 408 | 0 / 408 |
| `element_sourcing` (Valence L1) | 19 / 408 | 19 / 408 |
| false refutation on plausible | 2 / 406 | 2 / 406 |

So the claim this report makes - that the new obligations raised contradiction
coverage from 62/408 to 64/408 at no measured cost - does not survive. The
coverage was 62/408 all along, and the two extra catches were refutations whose
stated claim was false. `element_sourcing` is unaffected and still carries the
whole of Valence's measured contribution here.

## What the checks are worth

| Finding | Expert-implausible | Expert-plausible | Likelihood ratio |
| --- | ---: | ---: | ---: |
| contradiction (any cause) | 64 / 408 | 2 / 406 | 31.8 |
| `element_sourcing` (Valence L1) | 19 / 408 | 0 / 406 | unbounded |
| `structural_isolability` (Valence L2) | 2 / 408 | 0 / 406 | unbounded |
| support | 0 / 408 | 1 / 406 | 0.0 |
| unresolved | 344 / 408 | 403 / 406 | 0.85 |

Three things follow.

**The new obligations paid, and cost nothing measurable.** Contradiction
coverage rises from the frozen run's 62/408 to 64/408 while false refutation
stays at 2/406. Both Valence rules fire on 0 of 406 plausible proposals, so
those two refutations come from the pre-existing atom-source check, not from
anything added here. Whether they are the same two rows as the frozen run was
not checked; only the count and the cause were.

**Zero false refutations is not a guarantee.** 0/406 bounds the rate at 0.0074
with 95% confidence, which does not clear the 0.004 ceiling the project set from
its own measured contradiction cost. Valence's promotion gate reads that bound,
so both rules stay advisory; 748 clean samples would be needed.

**Positive evidence is still almost absent.** Exactly one expert-plausible
proposal in 406 has exact reported precedent, which reproduces the frozen run's
`expert_1/exact_precedent_coverage: 1` independently. Without a mapper there is
no analogy evidence at all, and with one it was still analogy.

## Which obligation is missing

344 of the 408 expert-implausible proposals end `unresolved`: no check in the
engine is capable of objecting to them. `development-uncaught.json` lists every
one and groups them by transformation signature - the functional groups the step
consumes and installs, from the Valence L2 group delta.

The signature space is finer than the sample: 181 signatures over 344 rows, so
156 of them are seen once or twice and are listed unranked. Ranking a singleton
would be reading noise as a roadmap. Of the 25 signatures seen at least three
times, the strongest contrasts are:

| Signature | Uncaught implausible | Expert-plausible |
| --- | ---: | ---: |
| `carboxylic_acid -> ketone` | 9 | 0 |
| `acid_halide -> ketone` | 8 | 0 |
| `aryl_halide -> amine+aniline` | 4 | 0 |
| `carbonyl+ester -> alcohol` | 4 | 0 |
| `acid_halide+amine+aniline -> amide` | 3 | 0 |
| `alkyl_halide+boronic_acid -> none` | 3 | 0 |
| `none -> nitro` | 3 | 0 |
| `none -> none` | 20 | 10 |

Ordering uses an add-half smoothed rate ratio, recorded as `ranking_score`
beside the raw counts and the unsmoothed ratio. Without smoothing every
signature that misses the plausible rows is unbounded, and a single row outranks
one seen nine times.

**A signature is not a rule.** Each line above is a question for a chemist, not
an obligation: `none -> nitro` says a nitro group was installed with no nitro
source listed, which the conservation layer cannot refute because nitrogen and
oxygen are in the omittable set. Writing a rule that refuses these signatures
because they separate this sample would be fitting the development partition.
A rule needs a stated chemical obligation, a citation, an explicit scope, and a
false-refutation measurement on data it was not derived from. None was written
here.

## Should a required forward round trip be the default?

No. The measurement answers it outright.

`RunConfig.forward_profile = "round-trip-required"` makes the forward check
mandatory, so a step the project's own checker cannot reproduce is rejected.
That profile was built opt-in pending this number, and the number says it stays
opt-in. All 814 development rows were scored against the registered
ForwardChimera checkpoint at its own beam size of 10, on CPU in float32 with
inference seed 0: 813 fresh inference executions and 1 cache hit.

Inference ran in a disposable container pinned to torch 2.14.1+cpu,
pytorch-lightning 2.6.6, retrochimera 1.3.0 and RDKit 2026.09.1, against
checkpoint hash `bb6fe93587508e3b04f3053049ce649e11f875bbfb74b21750b91ed6508a0c98`
and tokenizer hash
`caa3ed8f24aacbba1ba2b708765143def893aa6f641c9e44f3334e4a1e2c0e74`.

| Status under a required round trip | Expert-implausible | Expert-plausible |
| --- | ---: | ---: |
| `pass` (product in top 10) | 116 / 408 | 368 / 406 |
| `fail` (`no_matching_product`) | 257 / 408 | 18 / 406 |
| `error` (`predictor_error`) | 27 / 408 | 15 / 406 |
| `unknown` (`stereo_ambiguity`) | 8 / 408 | 5 / 406 |

The check does discriminate - a likelihood ratio of 14.2 on `fail`, against
31.8 for deterministic contradiction - but it refuses expert-plausible
chemistry 18 times in 406. That is 0.0443, bounded at 0.0650 with 95%
confidence, against a ceiling of 0.004. The observed rate alone is eleven
times the ceiling; no sample size fixes that.

The cost is larger than the refusals. A mandatory check that cannot complete
leaves the route `unresolved`, not verified, so the 15 predictor errors and 5
stereo ambiguities count too: 38 of 406 expert-plausible proposals, 9.4%, would
fail to reach verified under this profile. Against that the check refutes only
257 of 408 implausible proposals, so it is both blunter and more expensive than
the deterministic layer it would sit beside.

`forward_profile` therefore stays `auxiliary`, and the required round trip
stays something a caller asks for in writing. This measurement was made under
`verification-v1.3`; the policy is now `verification-v1.5` for that profile,
because the step binding moved afterwards. Nothing in the numbers above depends
on that change: it only affects manifests that declare a spelling, and this one
does not.

Two limitations bound the reading. A refusal is evidence about this checkpoint,
not about the reaction: it means the product did not appear in the top 10 under
no stated conditions. And fresh inference is not promised bit-identical across
devices or software versions; the recorded predictions in the run store are what
replays.

## Does skeleton provenance separate the labels?

Valence's skeleton rule reports what a step builds: bonds the listed precursors
do not account for, rings closed here, product atoms no precursor can source.
It emits an estimate and refutes nothing, because bond formation is what a
reaction does. Whether a caller should rank on those numbers is a separate
question, and it was asked with one predicate declared before the run:
`atoms_unsourced > 0`, the qualitative statement that the product contains heavy
atoms no listed precursor accounts for at all. Zero is the only non-arbitrary
cut, so nothing here is tuned.

| Quantity | Expert-implausible | Expert-plausible |
| --- | ---: | ---: |
| `atoms_unsourced > 0` | 234 / 408 (57.4%) | 144 / 406 (35.5%) |
| mean `atoms_unsourced` | 1.78 | 1.01 |
| mean `formed_bonds` | 2.66 | 1.83 |
| mean `new_rings` | 0.26 | 0.14 |
| undecided rows | 0 | 0 |

The likelihood ratio is 1.62, against 31.8 for a deterministic contradiction.
The predicate leans the right way and leans weakly: more than a third of the
chemistry an expert calls plausible trips it, which is what unlisted reagents
look like from inside a rule that can only see what it was handed. So the
answer is no - these numbers do not belong in a ranking, and the rule stays an
estimate that a reader can look at. Every row decided within the pinned MCS
caps, so the measurement is not an artifact of search exhaustion.

Adding the rule also changed nothing it should not have. Re-running the check
ratios with the new ruleset reproduces every count exactly - contradiction
64 / 408 against 2 / 406, `element_sourcing` 19 / 408 against 0 / 406 - while
the evidence policy hash moves from `68d2fceed234` to `4acf4597388a` because
the obligation list gained two reported findings. A rule that reports and does
not refute must leave the refutation rates alone, and it does.

## Files

- `development-check-ratios.json` - per-check and per-outcome ratios, corpus
  bound, produced by `scripts/measure_evidence_discrimination.py checks`.
- `development-forward-round-trip.json` - the forward round-trip statuses,
  the refused expert-plausible proposals and the promotion gate, produced by
  `scripts/measure_forward_round_trip.py`.
- `development-uncaught.json` - the proposals no rule can object to, ranked by
  transformation signature, produced by
  `scripts/mine_uncaught_implausible.py`.
- `development-skeleton-provenance.json` - the skeleton distributions and the
  declared predicate, produced by
  `scripts/measure_skeleton_discrimination.py`.
- `development-check-ratios-skeleton.json` - the check ratios re-run under the
  ruleset that includes the skeleton rules, for comparison with
  `development-check-ratios.json`.
