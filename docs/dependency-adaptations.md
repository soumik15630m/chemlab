# Dependency adaptations

No upstream source files are copied or edited. The following integration behavior
is isolated in project-owned adapters and must pass contract tests against the
pinned versions. Changes here are not automatically safe because upstream is
widely used.

## pebble 5.2.3 - spawn context accepted at runtime, not statically on Windows

Observed: `chemlab.evidence.bounded` must run dependency calls under a spawn
context, because a forked worker would inherit RDKit and torch state. pebble
accepts a context through a structural `Protocol` whose own docstring names
`SpawnContext` as intended-compatible. On Windows the static match still fails:
typeshed types `SpawnContext.Pipe` as returning `PipeConnection`, while the
Protocol asks for `Connection`.

Adaptation: a single `# type: ignore[arg-type]` on that one call, with the
reason beside it. No runtime behaviour is changed and no upstream patch is
carried; the start method stays spawn.

Validation: `tests/test_bounded_dependencies.py` asserts the runtime contract
the suppression stands on - the context reports `spawn`, exposes the three
members pebble uses, round-trips a message through its `Pipe`, and runs a task
through a `ProcessPool` built on it. If a future pebble or typeshed makes the
annotation match, mypy reports the ignore as unused and it can go.

## valence-chem - external chemistry engine, consumed through one boundary

Valence is a separate project, not published to an index. The required revision
is commit `fa7a14a` on its `main` branch, ruleset
`valence-ruleset-0.8.0`, boundary `valence-verdict-v1`. `valence-chem`
is declared as a dependency because `chemlab.evidence.chemical_checks` imports
it unconditionally; the revision is recorded here rather than as a resolvable
pin because there is no index entry to pin against.

Adaptation:

- `chemlab/adapters/valence_boundary.py` is the only module that imports it, and
  it imports only the `verdict` boundary plus `assess_reaction`. Nothing reaches
  into a layer module.
- Valence 0.7.0 added L4, a physical layer that shells out to a pinned `xtb`
  binary. ChemLab does not install xtb and does not want it: L4 is in Valence's
  `OPTIONAL_LAYERS`, so it runs only for a caller that names the layer, and
  `valence_boundary.assess` names none. Verified at this boundary rather than
  assumed, and now asserted by a test - the returned payload carries no L4
  verdict, no mention of xtb, and the call still takes about 17 ms. If a future
  ChemLab feature wants a reaction energy, it must ask for the layer and budget
  seconds per species. 0.8.0 also fixed an upstream entry point that was running
  L4 unasked; that one was `assess_mixture`, which ChemLab does not call.
- The adapter pins the interpreted ruleset major version and refuses to
  interpret a verdict from outside it, because an added refuting rule upstream
  can turn a previously consistent claim into a refuted one.
- Verdict kinds are translated into ChemLab check shapes with the scope text
  carried through. Only `element_sourcing` and `structural_isolability` may
  contribute a contradiction; every other finding is an observation.
- A crash inside the engine becomes an `error` status and can never become
  positive evidence.

Two notes on the 0.7.0 to 0.8.0 move, because one is a defect we consumed and
the other is a capability we are not yet using.

**An upstream defect reached our recorded provenance.** For four Valence commits
`assess_reaction` ran a mixture rule by the reaction convention; the TypeError
was recorded as an `error` verdict and `error` outranks `consistent`, so every
clean reaction came back `outcome: "error"`. Measured here against the pre-fix
revision, all nine reported reactions in the boundary fixtures recorded `error`;
all nine now record `consistent`.

It never reached a decision on this side, and that is checked rather than
assumed: `L3.mixture.reactive_pair` is not in `REPORTED`, so it produced no
ChemLab check; `assess` sets its own status from whether the call raised, not
from the engine's outcome; `contradictions` reads only `CONTRADICTING` check
names; and no module reads the recorded `outcome`. The existing
reported-chemistry tests passed throughout, which is consistent with that. So
no evidence outcome, contradiction or verification disposition was affected -
but any bundle recorded between the mixture entry point landing and this re-pin
carries a wrong `outcome` string in its `external_engine` provenance, and
nothing on this side noticed for four commits. `tests/test_valence_boundary.py`
now asserts the recorded outcome for reported chemistry, which is the assertion
whose absence allowed it.

**Two refuting rules are now `mandatory` upstream.** `L1.balance.deficit` and
`L2.structure.isolable`, promoted on 5,000 reported reactions. This is
deliberately inert here: ChemLab's verifier has its own notion of a mandatory
check in `chemlab/verification/verifier.py` and does not consult Valence's
promotion state, so the re-pin is behaviour-preserving and a test asserts that
the same findings contradict and nothing new does.

A promoted rule's refutation carries its measured false-refutation bound and
names its reference set, and the adapter now carries both into the check entry
as `false_refutation_bound` and `false_refutation_reference_set`. Renamed on the
way through because `error` is already a check status here and the two are
unrelated. They appear only where upstream measured something, which is the
point: their absence marks an advisory finding, so carrying one unconditionally
would destroy the distinction it exists to draw.

It qualifies a finding and decides nothing. No threshold reads it, no status
depends on it, the same findings contradict, and `POLICY` records in words that
it is a property of the rule and never a probability about the chemistry, so a
later reader cannot mistake it for a feasibility number. Tests assert each of
those, and that the carried number is the engine's rather than one of ours.

`POLICY["version"]` moves to `reaction-evidence-obligations-v4`. No obligation
changed - nothing new is required or accepted - but the policy's content did,
and a version that stays put while content moves is a provenance defect. The
replay gate compares `digest(POLICY)`, and that hash had already moved with the
re-pin because `POLICY["external_engine"]` embeds the ruleset version: a stored
chemical report from 0.7.0 already could not be replayed. So carrying the bound
adds no invalidation beyond what the re-pin itself did. Recorded reports keep
their own `policy_hash` and are left exactly as they were.

Validation: `tests/test_valence_boundary.py` holds the translation, the
contradiction set, the boundary refusal, the recorded outcome for reported
chemistry, the exclusion of the optional physical layer and the policy contents
against the installed revision.

## Syntheseus 0.9.0 - deterministic occurrence-tree integration

Observed in the installed implementation: graph expansion iterates over
`reaction.unique_reactants`, a set. Message propagation returns collections
that can have nondeterministic iteration order. Route extraction sums costs over
node sets. These details can affect ties or floating-point accumulation order.

Adaptation:

- `DeterministicReaction` preserves set semantics but orders reactant
  iteration by complete canonical identity.
- `BudgetedRetroStar` orders visited/updated nodes by their full ancestor path,
  molecule identity and reaction dependency signature before queue insertion.
- Route extraction receives exact rational representations of finite float costs.
  Its set sums therefore do not depend on addition order. Exported costs retain
  the declared baseline score representation.
- Unique planner nodes are disabled; ancestor-cycle prevention is enabled.
- Logical expansion accounting wraps the public model call, including cache hits.
- Route export reconstructs distinct occurrences and binds every step to its
  original adapter record. The verifier checks it independently.

Validation: search contract fixtures, repeated-intermediate tests, bounded graph
tests and fresh-process tests with different Python hash seeds. Validation status
and reports are recorded in `RESEARCH.md`; this adaptation is not an unbounded
proof of the upstream implementation.

## RetroChimera / RootAligned scoring - rank-derived probability, no adaptation

Observed in the installed provider at the pinned decoding settings (`beam_size`
10, `augmentation_size` 1, `probability_from_score_temperature` 3.0): the
candidate score ChemLab records and costs is a function of beam rank alone.
Upstream ranks a candidate by the earliest beam position it reached
(`best_pos`), with ties broken by how often it repeats across augmentations
(`total_rr`), and its own docstring states that the raw scores "cannot be
directly interpreted as a (log) probability". At one augmentation a candidate
occupies a single position, so `best_pos` is its rank and `total_rr` is
1 / (rank + 1), leaving nothing of the molecule in the number.

Measured over the 1,865 stored backward predictions in this tree: every score is
reproduced from its rank and candidate count to float32 precision, worst
absolute deviation 4.0e-08, and ranks 5 to 9 carry exactly one value each. The
search cost per rank for a full beam is 0.0307, 3.5428, 6.7135, 9.7989, 12.8501,
15.8842, 18.9086, 21.9269, 24.9411, 27.9525.

The provider does record a per-candidate confidence beside it, in
`position_prob_tuple`. At rank 0 that confidence spans 0.0000 to 0.9969 across
the same predictions while the cost stays 0.0307, so a top-beam guess and a
top-beam certainty are indistinguishable to the search.

Adaptation: none, deliberately. The manifest declares `score_semantics`
"probability" and `score_cost` takes `-log(score)`, which honours the declared
score direction and the pinned provider's documented output. Nothing is
rescaled or substituted, and the complete provider metadata is retained inside
the adapter prediction record, so the unused confidence remains available to
later analysis without being promoted into a cost.

Consequences are recorded rather than repaired here. Route cost is a sum of
per-rank constants, so two routes whose steps occupy the same multiset of ranks
have equal cost by construction rather than by coincidence; and a disconnection
the model offers at rank 2 carries a fixed 6.68 penalty against rank 0 however
good it is. Changing the cost transformation, the temperature, the beam or the
augmentation size would change frozen evaluation parameters.

Validation: `tests/test_model_score_semantics.py` calls the pinned upstream
scoring helper directly and holds the rank-determined values, the cost ordering
and the probability-to-cost transformation. It asserts that two candidate sets
at the same ranks score identically, which is the property that fails first if a
later provider starts returning a real likelihood.

## RDKit 2026.9.1 / RDChiral 1.1.0

Identity-v1 explicitly removes map numbers only for identity keys and preserves
isotopes, charge, fragments and specified stereo. Inputs outside the admitted
representation are rejected with reasons. RDChiral replay is bound to recorded
vocabulary and application settings; enantiomer-combining is disabled.

The packaged RDKit type stubs contain an upstream signature syntax error. Mypy
does not follow those external stubs; runtime chemistry contracts are tested
explicitly. Project source remains type-checked. No chemistry check is bypassed.
