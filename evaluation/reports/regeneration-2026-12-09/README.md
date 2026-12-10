# Route regeneration on the pinned labelled set, 2026-12-09

The question is how often the engine, handed a molecule, comes back with a
route to stock that its own verifier can rebuild. 120 targets were run end to
end. 98 came back regenerated: a solve rate of 0.817.

A target counts as regenerated only when at least one returned route carries
`structural_status == "verified"`. That status is the verifier's. It rebuilds
the route from the exported record, confirms the root is the molecule that was
requested, walks every branch for completeness and molecular ancestor
recurrence, and matches every terminal against the pinned stock snapshot. A
planner flag, a supplied identity key and an approval annotation are none of
them accepted as proof.

## What was run

Targets are the expert-plausible products of the pinned labelled set that are
not already in the stock snapshot, in canonical order, first 120. A molecule
already in stock is an availability result and is excluded before the run
rather than counted as a route built.

| Pin | Value |
| --- | --- |
| labelled set git blob | `0db2fcb2979fa00d5e633fd876e29978e5c60653` |
| stock snapshot | `da881da157db588f50516eb986c678b592d584b59cf850838f50124c180633b8`, 13,432 molecules (PaRoutes n1) |
| generator | RetroChimeraDeNovo, checkpoint `8f1e56f34e84af97`, tokenizer `96f751c4cafa8724` |
| checker | ForwardChimeraDeNovo, checkpoint `bb6fe93587508e3b`, tokenizer `caa3ed8f24aacbba` |
| budget | 10 predictions per expansion, forward k 10, 50 logical expansions, 5 routes requested, max depth 6, seed 0 |
| superseded by | `configs/evaluation.json`, which now pins 10 routes, max depth 8 and 100 logical expansions |
| spelling | `identity`: the model is asked for the canonical identity-v1 string, unmodified |

Both checkpoints ran on CPU in float32 at beam size 10 in a disposable
container pinned to torch 2.14.1+cpu, pytorch-lightning 2.6.6,
retrochimera 1.3.0 and RDKit 2026.09.1, which is the version identity-v1 and
the reaction library are bound to.

## Result

| Quantity | Value |
| --- | ---: |
| targets attempted | 120 |
| targets regenerated | 98 (81.7%) |
| runs that completed | 120 |
| runs that errored | 0 |
| candidate routes found | 481 |
| routes the verifier reconstructed | 481 |
| logical expansions | 2,405 |
| forward inferences / forward cache hits | 356 / 1,755 |
| median seconds per target | 21.1 |
| slowest target | 61.5 s |

| Termination reason | Regenerated | Not regenerated |
| --- | ---: | ---: |
| `requested_route_count_reached` | 95 | 0 |
| `budget_exhausted` | 3 | 22 |

The verifier rejected none of the 481 candidates in this batch. That is a fact
about these candidates and not a demonstration that it accepts everything: what
shows it rejects is the contract fixture set, which feeds it corrupt exports,
molecular recurrence, missing AND precursors, stereo conflicts and broken
source bindings and requires a rejection for each. 481 is also not a discovery
count. 95 targets stopped because the configured 5 routes had been found, so
the figure is bounded by `route_limit` rather than by what exists.

**Every number in this report was measured at 5 routes and max depth 6, and
those are no longer the pinned values.** `configs/evaluation.json` now pins 10
routes and max depth 8, on the evidence recorded in
`evaluation/reports/supplied-inputs-2026-12-09/`. Nothing here is retracted - it
remains an accurate record of that configuration - but it is not comparable to
any run under the new pins, and the 120-target batch has not been re-run. The
route-limit observation above is the clearest reason to expect it to move:
79 per cent of targets were already bounded by the limit that has changed.

## One route, in full

A rate says nothing about what comes out. This is the first verified route for
`CC(C)(O)c1nc(N)c2ccccn12`, read off its bundle, every terminal in the stock
snapshot:

| Step | Product | From |
| ---: | --- | --- |
| 1 | `CC(=O)C(=O)NCc1ccccn1` | `CCOC(=O)C(C)=O` + `NCc1ccccn1` |
| 2 | `CC(=O)c1ncc2ccccn12` | step 1 |
| 3 | `CC(C)(O)c1ncc2ccccn12` | step 2 + `[CH3][Mg][Br]` |
| 4 | `CC(C)(O)c1nc(Br)c2ccccn12` | step 3 + `O=C1CCC(=O)N1Br` |
| 5 | `CC(C)(O)c1nc(N=C(c2ccccc2)c2ccccc2)c2ccccn12` | step 4 + `N=C(c1ccccc1)c1ccccc1` |
| 6 | `CC(C)(O)c1nc(N)c2ccccn12` | step 5 |

Read as chemistry: ethyl pyruvate condensed with 2-picolylamine, cyclised to
the acetyl imidazo[1,2-a]pyridine, methyl Grignard onto the ketone to give the
tertiary alcohol, NBS bromination, Buchwald amination with benzophenone imine,
then imine hydrolysis to the free amine. Six steps, each a named
transformation, with the protecting-group strategy a chemist would choose for
that amine.

Which is worth stating carefully. The route is recognisable, and recognisable
is not feasible: no conditions, equivalents, temperatures or workups appear
anywhere in it, and nothing here says the sequence runs. Note also that
`[CH3][Mg][Br]` is a terminal in step 3 - it is in the stock snapshot, so it
was never expanded and never declined. The declines below are organometallics
that are not.

## The 22 targets that did not come back

All 22 exhausted the 50-expansion budget with zero candidate routes. None of
them produced a route the verifier then rejected, and none of them crashed. So
the whole of the shortfall is search reach under this budget, and none of it is
a structural failure downstream of search.

Budget exhaustion is not a statement about the molecule. A target that ran out
of expansions has not been shown to be unsynthesizable; it has been shown that
50 expansions of this generator at beam 10 did not reach stock. The three
targets that solved under `budget_exhausted` make the point from the other
side: they found 1, 1 and 4 routes and were still searching when the budget
ended.

## Declined expansions

A checkpoint's vocabulary is finite, and a molecule it has no tokens for is
declined: the branch ends, the molecule yields no precursors, and the count is
recorded so a missing route is never read as absent chemistry. 17 expansions
were declined across 11 targets. 8 of those 11 targets were regenerated
anyway, so a decline costs a branch and not usually a target.

The 11 distinct declined molecules fall into two kinds:

- **Organometallic reagents**, where identity-v1's canonical spelling is not
  the corpus spelling: `C=C(C)[CH2][Mg][Br]`, `[Br][Mg][CH]1CCCC1`,
  `[Br][Zn][CH]1CCCC1`, `C#[C][Mg][Cl]`, `N#Cc1cc(Br)cc[c]1[Zn][Br]`.
- **Bulk inorganic reagents** absent from the stock snapshot: `[OH][Na]`,
  `[OH][K]`, `[K][Br]`. These are not intermediates anyone would synthesise.
  They are expanded at all only because they are not in PaRoutes n1, so the
  planner asks for a synthesis of sodium hydroxide and the branch dies there.

One declined entry, `NN(N)[N](N)[Hg]([NH2])[N]([Na])[O][Na]`, is a generator
artifact rather than a reagent - it is not a sensible species - and a decline is
the right outcome for it.

The next section measures what the `bare_organic_spelling` mode does about
these, which is not what the split above would suggest.

## What the respelling mode recovers

`bare_organic_spelling` drops brackets a species does not need, one atom at a
time, keeping a substitution only when the whole string still parses back to
the identical canonical form. It exists because a tokenizer trained on
`C[Mg]Br` has no token for identity-v1's `[CH3][Mg][Br]`. The question is what
it is worth, so the 11 targets that hit a decline were re-run under a second
manifest identical to the first except for that one setting - same checkpoint
hash, same tokenizer, same beam, same stock, same budgets, same forward
checker, manifest ref `33d9744d1124f2a3`.

At the vocabulary level it works completely. All 11 declined molecules become
tokenizable, and every substitution preserves identity, including the two the
organometallic/inorganic split above would not have predicted:
`[OH][Na]` to `O[Na]` and `[K][Br]` to `[K]Br`.

| On the 11 declined targets | `identity` | `bare_organic_spelling` |
| --- | ---: | ---: |
| targets regenerated | 8 | 8 |
| declined expansions | 17 | 0 |
| candidate routes | 36 | 33 |
| routes the verifier reconstructed | 36 | 33 |
| logical expansions spent | 381 | 436 |
| `budget_exhausted` | 4 | 6 |

Both arms above were run under `verification-v1.4`.

So it removes every decline and recovers no target. Not one of the three
unsolved targets solved, and the arm came back with three fewer verified routes
for 55 more expansions. The reason is visible in the per-target records: a
molecule that used to end a branch is now expandable, so the planner spends
budget trying to synthesise it. `C=CCCC(O)CC(=C)C` is the clearest case - 5
expansions and 5 routes under `identity`, 50 expansions and 4 routes under
respelling.

That inverts the reading of the declines. The vocabulary gap was never the
binding constraint; the stock snapshot is. A decline ends a branch that could
not have terminated anyway, because the molecule at the end of it is a reagent
PaRoutes n1 does not stock. Spelling makes the engine ask for a synthesis of
sodium hydroxide instead of refusing to discuss it, which is worse. The fix for
that coverage is an inventory that contains bulk reagents, which the engine
already accepts.

### The rejection this exposed, and the check it changed

The first run of this arm came back 33 candidates, 32 verified - the first
verifier rejection on live planner output rather than on a fixture. The
rejected route was for `C#CC(O)c1cccnc1`, failing `binding:s0` with
`Candidate product is not the effective inference input`. That step's product
was `C#[C][Mg][Cl]`, the respelled molecule itself: the prediction record held
the effective input the model was given, `C#C[Mg]Cl`, the route step named the
canonical identity, and the check compared two different strings for one
molecule.

The verifier was right to refuse - it will not accept a step it cannot resolve
to a prediction record - but the comparison was asking the wrong question. It
now re-derives the expected input from the manifest and demands exact equality
against that:

```
prediction.effective_input != effective_input(manifest, product.canonical_smiles)
```

So a step binds to the input the declared setting actually produces. This is
not a relaxation to identity equality, which would accept any spelling of the
right molecule: `[CH3][Mg]Br` and `C[Mg][Br]` are the same molecule written
ways no manifest here emits, and both still fail to bind.

Because the accepted set changed, the label moved with it. Reports now record
`verification-v1.4`, or `verification-v1.5` under `round-trip-required`, rather
than silently redefining what `verification-v1.2` meant. The batch journal
binds that policy too, so records from either side of the change cannot be
summed together.

The numbers above are the re-run under the new policy. Two things are worth
reading off it. The respelled arm is now 33 of 33, so the fix resolved exactly
that rejection and introduced nothing. And the `identity` arm reproduced its
earlier run exactly - same 8 solved, same 36 candidates and 36 verified, same
381 expansions, same termination reasons - which is what a change confined to
manifests that declare a spelling should do to a manifest that declares none.
The 120-target result above was produced under a manifest of that kind, and
under `verification-v1.2`; the change does not reach it.

## What this number is not

81.7% is a capability measurement on this set under this budget. It is not a
generalisation claim: both checkpoints are trained on Pistachio and the overlap
with this labelled set has not been audited, which the manifests record rather
than argue away. A target whose route the generator effectively memorised and
one it reasoned to are indistinguishable here.

A verified route is structurally sound and nothing further. No conditions are
proposed, no quantities or yields appear, and the forward checker's agreement
is evidence about a second model trained on the same corpus, with correlated
errors, and not independent confirmation. The frozen round-trip measurement in
`../evidence-discrimination-2026-12-09/` is the reason the forward check stays
auxiliary rather than required: made mandatory it would refuse 4.43% of
expert-plausible chemistry, an order of magnitude above the 0.4% ceiling.

Timings are not a benchmark. An earlier run over these same targets was
interrupted, so the prediction store was already warm for most of this batch
and the seconds column measures replay rather than cold inference. The 1,755
forward cache hits against 356 fresh inferences are not all attributable to
that: a forward check repeats within a run too. Logical expansions are the
budget actually spent and are counted whether or not inference ran, which is
why 2,405 of them sit beside 356 inferences.

## Files

- `development-plan-batch.json` - the full report: the pins, the budget, the
  summary and one record per target, produced by `scripts/plan_batch.py`.
- `development-plan-batch-respelled-declined.json` - the same, for the 11
  declined targets under `bare_organic_spelling` and `verification-v1.4`.
- `development-plan-batch-identity-declined.json` - the `identity` arm on those
  same 11 targets under `verification-v1.4`, for a like-for-like comparison.
