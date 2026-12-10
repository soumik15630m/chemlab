# Reported-precedent expansion

Search can consult the bound reaction library before it asks a model. For every
molecule the planner opens, availability is decided first, then recorded
preparations, then model proposals. A recorded preparation enters the route as a
step bound to its preserved source row rather than to a prediction.

This changes which candidates the planner sees. It does not establish that any
reaction works. A reported row is a patent claim; `chemical_feasibility` stays
`unresolved` exactly as in an exact lookup, and structural verification keeps its
previous meaning.

## Policies

`RunConfig.precedent_policy` selects the behaviour and requires `knowledge_ref`
to name registered knowledge whose configuration has a source library.

| Policy | Expansion of one molecule |
| --- | --- |
| `disabled` (default) | Model only. Byte-identical to earlier runs. |
| `corpus_first` | Recorded reactions when the library has any, otherwise the model. |
| `augment` | Recorded reactions and model proposals together. |

`corpus_first` spends no inference on a molecule the library answers. The model
is still called for every molecule the library does not cover, including
intermediates introduced by a reported step.

`corpus_first` will not fall back to the model for a molecule the library does
answer. A recorded preparation whose own inputs cannot be reached can therefore
leave a target unsolved where model-only search would have produced a route.
`augment` avoids that at the cost of an inference per expansion. Neither policy
is a claim that recorded routes are better; the choice is which candidates the
planner is allowed to see.

## Declared cost

Every reported step carries one flat cost, `PRECEDENT_STEP_COST`, below ordinary
model costs. The cost is deliberately flat. Duplicate patents and repeated rows
are not independent confirmations, so an attestation count must not become a
ranking; alternatives at one molecule stay ordered by canonical identity. The
retained row count is recorded as an observation, never as a score.

The band is a preference, not a guarantee. A model candidate whose transformed
cost falls below the band would still be selected first. Nothing about the band
asserts that a reported step is chemically sound.

## Step provenance

A `Step` carries exactly one provenance and the record rejects both or neither:

- model: `prediction_ref` and `candidate_index`, bound to an immutable adapter
  prediction, as before;
- reported: `library_ref`, `library_source` and `library_row`, naming a preserved
  row in a library identified by its manifest hash.

Absent provenance fields are dropped on serialization, so routes that predate
this feature keep their existing content addresses and recorded bundles stay
valid. A library manifest hash is not a store address and stays out of check
evidence.

## Verification of a reported step

The verifier re-reads the cited row from the bound library and re-parses it with
the pinned runtime. It requires that the preserved bytes still parse to the same
claim, that the recorded product equals the exported product, and that the
recorded precursors equal the exported dependencies. A step whose product is also
a listed precursor is rejected. A route that cites precedent with no library
bound is an error, never a pass.

Each reported step also records `reported_scope`, a non-mandatory `unknown`
stating that a reported patent claim is not experimental confirmation. Mapping
evidence comes from the row's own mapped reaction where the source supplied a
valid map, and remains unavailable otherwise. Template replay does not apply to a
reported row.

PDF reports and editable exports state the origin of every step and name the
cited row. A route assembled from recorded preparations must not read as a
model-verified route.

## Running it

Register the library once, then name it in the run configuration:

```sh
python -m chemlab --store var register-reaction-knowledge lowe-source-v1 knowledge.json
```

```json
{
  "backward_manifest": "generator-v1",
  "forward_manifest": "checker-v1",
  "stock_ref": "paroutes-n1-v2",
  "knowledge_ref": "lowe-source-v1",
  "precedent_policy": "corpus_first",
  "prediction_count": 10,
  "forward_k": 5,
  "logical_expansion_limit": 50,
  "route_limit": 10,
  "max_depth": 6,
  "seed": 0
}
```

```sh
python -m chemlab --store var run 'CCOC(C)=O' --config run.json
```

Aliases in those fields are resolved through the local registry. A browser
request supplies only a registered reference; library paths come from the stored
knowledge record, so a request cannot name a filesystem location.

Search statistics separate the two sources: `precedent_expansions`,
`precedent_reactions`, `model_expansions` and `actual_inferences`, with
`library_refs` recording every library consulted.

## Comparability

Every frozen report under `evaluation/reports/` was measured with model-only
search. Enabling a policy changes which candidates exist, so route counts,
forward-conflict rates and precedent coverage from those runs are not comparable
with runs that use this feature. A new evaluation needs its own frozen policy,
the same stock and the same budgets.
