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
is commit `cb3b8b4af96f0404251340f386de9904758af475` on its `main` branch,
ruleset `valence-ruleset-0.3.0`, boundary `valence-verdict-v1`. `valence-chem`
is declared as a dependency because `chemlab.evidence.chemical_checks` imports
it unconditionally; the revision is recorded here rather than as a resolvable
pin because there is no index entry to pin against.

Adaptation:

- `chemlab/adapters/valence_boundary.py` is the only module that imports it, and
  it imports only the `verdict` boundary plus `assess_reaction`. Nothing reaches
  into a layer module.
- The adapter pins the interpreted ruleset major version and refuses to
  interpret a verdict from outside it, because an added refuting rule upstream
  can turn a previously consistent claim into a refuted one.
- Verdict kinds are translated into ChemLab check shapes with the scope text
  carried through. Only `element_sourcing` and `structural_isolability` may
  contribute a contradiction; every other finding is an observation.
- A crash inside the engine becomes an `error` status and can never become
  positive evidence.

Validation: `tests/test_valence_boundary.py` holds the translation, the
contradiction set, the boundary refusal and the policy contents against the
installed revision.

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

## RDKit 2026.9.1 / RDChiral 1.1.0

Identity-v1 explicitly removes map numbers only for identity keys and preserves
isotopes, charge, fragments and specified stereo. Inputs outside the admitted
representation are rejected with reasons. RDChiral replay is bound to recorded
vocabulary and application settings; enantiomer-combining is disabled.

The packaged RDKit type stubs contain an upstream signature syntax error. Mypy
does not follow those external stubs; runtime chemistry contracts are tested
explicitly. Project source remains type-checked. No chemistry check is bypassed.
