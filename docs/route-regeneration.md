# Regenerating a route for a target

End-to-end planning: give the engine a molecule, get back routes to stock that
the verifier rebuilt independently. Everything below runs in a disposable
container, because the checkpoints need torch and the reaction library is bound
to one RDKit version.

## Registering what a run needs

`setup-pretrained` registers the generator and the forward checker from
`models/`, hashing the checkpoint directory and the tokenizer into the
manifest. `import-stock` registers a stock snapshot; the PaRoutes n1 list in
`models/paroutes-n1-stock.txt` is 13,432 molecules.

```
python -m chemlab --store var/plan-store setup-pretrained --models models
python -m chemlab --store var/plan-store import-stock paroutes-n1 \
    models/paroutes-n1-stock.txt --source "PaRoutes n1 stock set" --license "MIT (PaRoutes)"
```

Both print the refs a `RunConfig` needs. The refs are content addresses: a
changed checkpoint, tokenizer or stock file is a different ref, so a run
recorded against one cannot be confused with a run against another.

## Running one target, and a batch

`run` takes a target and a `RunConfig` JSON naming the backward manifest, the
forward manifest, the stock ref and the budgets. `show` prints the bundle.

```
python -m chemlab --store var/plan-store run "C#CC(O)c1cccnc1" --config var/plan-config.json
```

One invocation loads both checkpoints, which dominates the cost of a single
target. `scripts/plan_batch.py` keeps one application open across a target list
and writes a report with the solve rate and the reason every unsolved target
did not solve.

A batch of any size will be interrupted, so each finished target is appended to
a `--journal` before the next one starts and a resumed run reuses what is
already there. The journal's header binds the labelled set, the stock snapshot,
both manifests and every budget, and a resumed run refuses a journal whose
header differs: a record produced under another checkpoint or budget is a
different measurement, and a solve rate mixed across two of them belongs to
neither. The header also carries a record-shape version, so a journal written
before a counter existed is refused rather than summed as zero.

One target the engine will not accept is one record, not a dead batch. A
molecule `prepare` refuses and a search that crashes both land as `error` rows
and stay in the denominator.

## What counts as regenerated

A target is solved when at least one route comes back with
`structural_status == "verified"`. That status is the verifier's, not the
planner's: it rebuilds the route from the exported record, confirms the root is
the requested molecule, walks every branch for completeness and molecular
ancestor recurrence, and matches every terminal against the pinned stock
snapshot. A planner flag, a supplied identity key or an approval annotation is
never accepted as proof.

Three things that look like success and are not:

- **A candidate route.** The planner's count of discovered routes includes
  routes the verifier then rejected. The two numbers are reported separately.
- **A stocked target.** A molecule already in the stock snapshot is an
  availability result. `plan_batch` excludes those before the run rather than
  counting them.
- **Budget exhaustion.** A target that ran out of expansions is not a molecule
  without a route. `termination_reason` says which happened.

## Molecules the checkpoint will not discuss

A checkpoint's vocabulary is finite, and RDKit's canonical spelling is not the
spelling every corpus used: the molecule a corpus writes `C[Mg]Br` is written
`[CH3][Mg][Br]` by identity-v1, and a tokenizer trained on the first has no
token for the second. Such a molecule is *declined*, which is a property of the
input under that checkpoint and not a failure of the model.

A decline ends the branch, not the run. The molecule yields no precursors, so
no route can reach a terminal through it, and `unsupported_expansions` plus
`unsupported_molecules` in the search record say how much coverage was lost.
A model that actually broke still stops the search with `execution_error`: the
two are separate exception types precisely so they cannot be confused.

The `bare_organic_spelling` preprocessing mode removes declines of this kind.
It drops brackets a species does not need, one atom at a time, keeping a
substitution only when the whole string still parses back to the identical
canonical form. It is a manifest option rather than the default, because the
effective model input is an inference-affecting setting and changing it for an
existing registration would make new runs incomparable with recorded ones.

Measured, it buys less than it looks like it should. On the targets that hit a
decline it removed every one of them and regenerated no additional target,
while spending more budget and returning fewer verified routes: the molecules
it un-declines are reagents the stock snapshot lacks, so the planner starts
trying to synthesise them instead of ending the branch. Prefer a stock snapshot that
contains the reagents. The numbers are in
`evaluation/reports/regeneration-2026-12-09/`.

Measuring it also exposed a defect in the verifier, since fixed. A respelled
molecule appearing as a step product could not bind to its prediction record,
because the `binding` check compared the candidate product against the recorded
effective input as strings. It now re-derives that input from the manifest's
declared setting and demands exact equality against it, so a step binds to what
the model was actually asked and to nothing else. Reports produced by that
verifier record `verification-v1.4`, or `verification-v1.5` under
`round-trip-required`.

## Limitations to state with any number from this path

The pretrained generator and checker are trained on Pistachio with overlap
against the evaluation sets unaudited, which is recorded in the manifest. A
solve rate measured on molecules drawn from a public benchmark is therefore a
capability measurement, not a generalisation claim.

A verified route is structurally sound and nothing more. It is not evidence
that the chemistry works: no conditions are proposed, reagents are not listed,
and the forward checker's agreement is evidence about a model. Those stay
separate in the bundle and in the report.
