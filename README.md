# ChemLab

Enter a target molecule and explore candidate synthesis routes. Inspect the
starting materials, every reaction step, structural checks, forward consistency
and available public precedent. Model proposals are untrusted inputs.

Reaction conditions and experimental procedures are excluded. A structurally verified
route is not a promise of experimental success. Conflicting/incomplete evidence
is retained and displayed separately.

## Clone and download models/data

Install Git and Git LFS, then clone and materialize the large files:

```sh
git lfs install
git clone https://github.com/soumik15630m/chemlab.git
cd chemlab
git lfs pull
```

The clone normally downloads LFS files automatically; `git lfs pull` also handles
a clone made with smudging disabled. The download includes both pretrained
checkpoints, tokenizers, original publisher ZIPs, stock and public precedent data
(about 3.3 GB together), plus `artifacts/runtime-v1.zip` (about 13.4 MB).
`artifacts/downloads.json` lists exact sizes and SHA-256 hashes. Use `git lfs pull`
to ensure the payloads are present, rather than relying on source archive settings.
Individual downloads: [generator weights](models/generator/combined.ckpt),
[checker weights](models/checker/combined.ckpt) and
[frozen runtime snapshot](artifacts/runtime-v1.zip).
Undownloaded LFS pointer files are rejected during startup with a recovery message.
See `docs/artifact-sources.md` for attribution, licenses and data limitations.

The auxiliary mapper artifacts are under `models/rxnmapper-albert-0.4.2`.
The separate prepared reaction-knowledge archive is about 820 MB:
`artifacts/reaction-knowledge-v1.zip`; its exact size and SHA-256 are recorded in
`configs/reaction-sources/knowledge-artifact.json`. `git lfs pull` materializes
these additions too. Setup verifies and restores the prepared indexes so normal
startup does not rebuild the full patent corpus.
`artifacts/reaction-downloads-v1.json` lists the additional archive/model files,
sizes and hashes; the upstream mapper license accompanies its model mirror.
Independent downloads of all 18 new LFS payloads were checked against their
hashes; records are in `evaluation/reports/reaction-lfs-distribution-2026-10-31.json`
and `evaluation/reports/reaction-evidence-lfs-distribution-2026-10-31.json`.

After downloading, choose Docker or the native venv below. Both launchers reuse
the materialized model/data files. Runtime history restoration is optional.

## Start with Docker

Install Docker Desktop (Linux containers) or Docker Engine with Compose v2 or
newer, start it, and run this from the checkout:

```sh
docker compose up --build
```

Open [ChemLab](http://127.0.0.1:8080) once the application reports it is running.
Compose builds the pinned Python 3.11 CPU environment, reuses or downloads the
models and public data, validates/registers them, and starts the web app. Setup failure
prevents the app from starting. No host Python installation is required.

The optional convenience script does the same thing:

```sh
python start_docker.py
python start_docker.py --detach --port 8081
```

The script needs Python 3.11+. Detached mode waits for the health check and exits
nonzero on failure. Alternatively run `docker compose up --build --detach --wait`
directly. First-time setup can take longer than the wrapper's four-hour wait on
slow connections; inspect `docker compose logs setup` and rerun after it finishes.

Use Ctrl+C to stop a foreground run. For a detached run:

```sh
docker compose logs -f
docker compose down
```

Stopping preserves `models/`, `var/docker/`, source downloads under
`var/reaction-data/` and the `chemlab-reaction-indexes` Docker volume. The running
application mounts models and reaction indexes read-only. To change the port
without the wrapper, set `CHEMLAB_PORT`
(for example, `$env:CHEMLAB_PORT='8081'` in PowerShell or
`CHEMLAB_PORT=8081 docker compose up --build` in a POSIX shell).

## Start without Docker

Install 64-bit Python **3.11** with `venv`/`ensurepip` available, then run:

```sh
python start_venv.py
```

On Windows, `py -3.11 start_venv.py` selects the right interpreter. On Linux or
macOS, use `python3.11 start_venv.py` if `python` names another version. The
launcher creates `.venv` and a separate `.venv-mapping`, installs the pinned dependencies, downloads and
registers the same models/data, and serves [ChemLab](http://127.0.0.1:8080).
Activation and global package installation are unnecessary. Run the same command
again to reuse the environment and downloads. Ctrl+C stops the server.

```sh
python start_venv.py --port 8081
python start_venv.py --venv .venv-other --state var/other --prepare-only
```

Python 3.11 on Linux is the tested native runtime. Windows interpreter selection
has contract tests; a native Windows/macOS end-to-end run has not been performed.
Newer Python versions require all pinned packages to publish compatible wheels.
The macOS launcher uses Torch 2.14.1 without the Linux/Windows `+cpu` build suffix;
this is a different platform build, not a cross-platform bit-identity promise.

Minimal Debian/Ubuntu installs may first need OS packages installed by their
administrator: `python3.11-venv`, `libxrender1`, `libxext6`, `libgomp1`, `libexpat1`,
`libfreetype6` and `fonts-dejavu-core`. Other systems need the equivalent native
libraries used by RDKit/Pillow/PyTorch. A failed dependency install exits before
starting the application. An incomplete existing venv is preserved; choose a new
`--venv` path to recover. Do not run two servers against the same state directory.

## First-run data and persistence

Allow several GB of disk space and an internet connection for dependency wheels,
two checkpoint archives and their extracted weights (about 1.7 GB), stock and the
public precedent corpus. A CPU is sufficient; inference can take minutes.
The expanded reported-reaction source index alone occupies about 4.7 GB, plus
the context index and prepared archive. Native startup keeps two separate Python
environments. Plan additional disk space for these components and retained
partial downloads/builds. A complete source rebuild can take hours on a laptop;
the prepared LFS archive avoids that step.
Models load on the first search. Subsequent launches reuse complete downloaded
files and verify registered artifact identities; they do not replace checkpoints.
Interrupted/inconsistent artifacts fail setup and need inspection.

| Path | Purpose |
| --- | --- |
| `models/` | Shared checkpoint downloads, tokenizer files and public source data |
| `.venv/` | Native Python dependencies |
| `var/local/` | Native registry, cache, runs and evidence bundles |
| `var/docker/` | Container registry, cache, runs and evidence bundles |

Models and the frozen runtime ZIP are versioned through Git LFS. The venv and
mutable state directories remain ignored by Git. Native and container registries
are separate because model manifests bind absolute checkpoint paths. Keep the state directory with its
corresponding environment. Use one launcher at a time while it prepares shared
model downloads. Both launch paths bind the web interface to localhost only.

The downloader uses official Figshare archives and checks the publisher's archive
checksum and size. Registration hashes the checkpoint directory and tokenizer.
The default stock is the PaRoutes v2 n1 snapshot: benchmark stock, not a live
supplier catalog.

An optional pinned [URSA-BBs stock import](docs/optional-stocks.md) is available,
with source bytes, identity-v1 conversion and an explicit quarantine audit.
Its data has separate CC BY-NC-SA 4.0 terms. Full-identity stocks can be combined
through `merge-stocks`; the original snapshots and component terms are retained.

Setup imports the 40,008-record OpenRetro USPTO-50K training split for exact
represented-reaction precedent lookup. Its Git blob and original source bytes
are verified and retained. Unsupported source rows are quarantined with an audit.
This corpus is not independent confirmation; overlap with a future benchmark must
be audited. The underlying dataset license is not separately specified in the
inspected repository, and is recorded separately from its MIT code license.

## Restore the included runtime history (optional, Docker)

The frozen ZIP contains the SQLite registry/cache and complete evidence bundles
for seven prior runs. It is a consistent database backup with per-file hashes;
WAL/shared-memory files and unfinished runs are excluded. It preserves the
original `/workspace/var` and `/workspace/models` bindings, so use it with Docker.
The native launcher prepares its own platform-specific registry instead.

On a fresh clone, before starting the application:

```sh
docker compose build setup
docker compose --profile artifacts run --rm restore
docker compose up --build
```

Restore validates the archive's paths, sizes, hashes, database and complete
bundles, then publishes to `var/docker`. It requires that directory to be absent
and refuses to overwrite any existing state. If you already ran the app, keep
using your current state; the downloaded snapshot stays available for inspection.
Stopping the app and deleting existing data is not part of this restore command.

The snapshot is historical computational evidence, not a new chemical validation
or a portable cache for arbitrary model versions/platforms. New runtime activity
remains local; it does not modify the committed download.

## Download your results

Enter the target as SMILES, including any specified stereochemistry, isotopes,
charge and disconnected fragments. The target preview and molecule cards offer
a PDF structure sheet and an editable MOL V3000 file.

After a search completes, download its PDF report for reaction schemes, evidence
statuses and source references. Each structurally verified route also offers an
editable chemistry ZIP containing MOL/SDF structures, RXN reaction files,
molecular/reaction SMILES, SVG schemes and the original JSON records. These are
exchange formats for chemistry editors; see [format details](docs/export-formats.md)
for vendor documentation and the tested compatibility boundary. Coordinates are
2D depictions; no conditions, procedures or optimized 3D geometries are invented.

The complete evidence bundle remains available for independent replay, including
rejected and unresolved diagnostics. Editing a downloaded structure or reaction
does not preserve its verification status automatically.

Each structurally verified route also offers read-only reaction observations and
a JSON download. These inspect represented atom inventories, applicable supplied
atom mappings and bounded comparisons of saved forward representations. Missing
mapping, incomplete enumeration and unsupported comparisons remain visible.
Chemical feasibility stays unresolved; these observations do not change stored
verification results or certify a reaction. See
[reaction verification development](docs/reaction-verification-development.md)
for the user-labelled challenge cases, step analysis and current limitations.

## Regenerate a route for a molecule

Give the engine a molecule and it searches backwards to the pinned stock
snapshot, then the verifier rebuilds every route it returns from the exported
record: it confirms the root is the molecule you asked for, walks each branch
for completeness and molecular ancestor recurrence, and matches every terminal
against the stock. A route counts as regenerated only with
`structural_status == "verified"`. A planner flag is never accepted as proof.

```sh
python -m chemlab --store var/plan-store run "C#CC(O)c1cccnc1" --config var/plan-config.json
```

`scripts/plan_batch.py` runs a target list through the same path with one
application open across it, journals each finished target, and reports the
solve rate beside the reasons the rest did not solve - a budget that ran out, a
molecule the checkpoint declines, a crash. Those are different statements and
the report keeps them apart: a missing route is never read as absent chemistry.
See [route regeneration](docs/route-regeneration.md) for registration, the
declined-input contract and the limitations that belong with any number from
this path.

On the pinned labelled set it regenerated 98 of 120 targets - 481
verifier-reconstructed routes, no failed runs - and every one of the 22 that
did not come back had exhausted its expansion budget with no candidate route
rather than failing a check. Both checkpoints are trained on Pistachio with
unaudited overlap against that set, so this is a capability measurement and not
a generalisation claim; the
[regeneration report](evaluation/reports/regeneration-2026-12-09/README.md)
states what the number is and is not.

## Check reactions and complete routes

Use **Check a reaction** with reaction SMILES in `reactants>>product` form,
for example `CC(=O)Cl.CN>>CNC(C)=O`. Keep required reactants on the left;
conditions and the middle agent field are excluded. Select the registered
reaction knowledge provider. For a saved route, use **Check every reaction in
this route** to bind the check to every original step and prediction record.

The checker reports listed atom sources, auxiliary mapping, exact patent reports
and source-derived template replay separately. Its CC0 source library contains
646,284 distinct represented reactions. Missing matches remain unknown, and
tool failures remain errors. Source support does not establish experimental
feasibility. Complete checks offer PDF, JSON and editable MOL/SDF/RXN/SMILES
downloads and can be replayed without fresh neural inference. See
[reaction checking](docs/reaction-checking.md) for the full contract and data pins.
The frozen held-out evaluation also found context support on 15 of 92
expert-implausible proposals. This layer is evidence checking, and the chemical
validity problem remains open; the recorded limitations are part of its output.

That same library can also supply search candidates instead of only confirming
them. With a `precedent_policy` set, each molecule is resolved against the stock,
then against recorded preparations, and only then by the model; a reported step is
bound to its preserved source row and the verifier re-reads that row. Reported
provenance does not make a route experimentally confirmed, and the policy is off
by default. See
[reported-precedent expansion](docs/reported-precedent-expansion.md).

## CLI

Run CLI commands in the configured environment:

```sh
docker compose run --rm --no-deps chemlab list
.venv/Scripts/python.exe -m chemlab --store var/local list
.venv/bin/python -m chemlab --store var/local list
```

The native examples select Windows and POSIX interpreters respectively. Run
commands from the checkout and use the matching state directory.

- `list`: inspect registered models, stocks and corpora.
- `register-model ALIAS manifest.json`: register a new immutable model version.
- `import-stock ALIAS stock.txt --source SOURCE --license TERMS`: import SMILES.
- `merge-stocks ALIAS STOCK...`: register an exact union of full-identity stocks.
- `import-corpus ALIAS corpus.json`: import partitioned reaction precedent.
- `run 'TARGET_SMILES' --config configs/local.json`: search and verify.
- `show RUN_ID`: inspect a completed or failed run.
- `check-bundle PATH`: validate publication hashes and references.
- `reverify RUN_ID`: reconstruct stored routes and compare replayed reports.
- `parity MODEL INPUT... --count K`: compare direct provider and adapter outputs.
- `check-reaction 'REACTANTS>>PRODUCT' --knowledge ALIAS`: run reaction evidence checks.
- `replay-chemical-check JOB_ID`: compare stored-input evidence replay without new inference.
- `register-reaction-knowledge ALIAS FILE`: register a trusted, pinned knowledge provider.
- `dataset-audit reactions.jsonl`: audit target and reaction overlap by partition.
- `dataset-export reactions.jsonl OUTPUT`: export training/development data only.

`configs/local.json` is a development run configuration. It is not a frozen
scientific benchmark. Change it deliberately before freezing a final experiment.
Its route threshold counts distinct candidate route identities before verification.

## Custom generators

Generation is a replaceable single-step provider; the search engine builds the
route. A provider can use its own tokenizer, graph representation and neural
architecture internally. It must emit the common product/precursor contract and
declare score semantics. The checker is selected independently.

See `docs/provider-contract.md`. The project does not expose a training command
for a model architecture that has not been designed or trained. Dataset export,
partition auditing, provider registration and parity checks are available now.

## Validation

```powershell
docker build --target test -t chemlab:test .
docker run --rm --network none --read-only --tmpfs /tmp chemlab:test -q --basetemp=/tmp/tests -o cache_dir=/tmp/pytest-cache
docker run --rm --network none --read-only --tmpfs /tmp --entrypoint python chemlab:test scripts/mutation_checks.py
```

Contract tests include positive routes and seeded corruptions. The bounded graph
experiment exhaustively compares 1,572 cases with a separately formulated graph
oracle. Mutation experiments require assertion failures rather than import/setup
errors. These are scoped software checks, not proof of chemical feasibility.

The current acceptance suite passes 220 tests and detects 57 named Python mutations;
lint, formatting and type checks also pass. The documented Dockerfile rebuild,
installed pins and direct upstream mapper parity are recorded under
`evaluation/reports/chemical-dockerfile-2026-10-31/`. Fresh generator/forward
adapter parity is under `evaluation/reports/pretrained-admission-2026-10-31/`.
The subsequent venv-interpreter regression and full revalidation are under
`evaluation/reports/chemical-runtime-fix-2026-10-31/`. Live complete-knowledge
browser checks are under
`evaluation/reports/chemical-production-browser-recovery-2026-10-31/`.
Export validation and real browser
download checks are under `evaluation/reports/export-validation/`. Distribution
checks are under `evaluation/reports/lfs-distribution/`. The packaged export image
is checked separately under `evaluation/reports/export-image-validation/`, with
its cached dependency provenance and pinned versions recorded explicitly.
Earlier startup evidence is under
`evaluation/reports/startup-acceptance/`, with the built-image suite under
`evaluation/reports/startup-image-acceptance/`. A fresh isolated Linux venv
completed real pretrained route generation and verification. Compose passed
automatic initialization, restart, health/registry/rendering checks and a failed
setup injection that kept the app stopped. These startup checks reused the
existing model/data downloads; they do not establish native Windows/macOS support
or chemical accuracy.

The reaction-observation checks and original-bundle replay are under
`evaluation/reports/reaction-challenges-2026-10-28/`. The controlled Chromium
contract test also detects false feasibility wording and reused route numbers.
These development cases do not establish chemical classification accuracy.

Optional-stock validation is under `evaluation/reports/stock-integration-2026-10-30/`.
The pinned URSA source yields 255,435 unique identity-v1 entries, with one unstable
source identity quarantined and all original rows retained. The default stock and
selected model checkpoints are unchanged. Import and provenance replay traverse
the complete source and can take minutes on CPU; no speed improvement is claimed.

## Boundaries and sources

The workspace also checks pasted reaction SMILES and every step of saved routes.
It reports listed atom sources, validated auxiliary mapping, exact patent reports
and source-derived template replay, with PDF/JSON and editable chemistry downloads.
See [reaction checking](docs/reaction-checking.md). Initial startup restores the
prepared, hash-pinned knowledge archive; subsequent starts validate its snapshot.
Source-development setup without that artifact descriptor builds from the
official corpus instead.
Evidence support remains distinct from experimental feasibility.
Model-proposed maps are checked against exact inputs; missing or failed evidence
remains visible. Whole-route evidence requires every selected step, and reports
can be replayed without new inference. The pinned RDKit stereo-cycle example is
rejected at engine/depiction admission while its original research record remains.

- RDKit: molecular identity and representations.
- RDChiral: recorded template application/replay.
- Syntheseus: pinned Retro* search; project-owned adapters and independent export checks.
- Pydantic: versioned records and validation.
- SQLite: registry, cache references and run state.
- FastAPI: local API shared with the CLI's application service.

No upstream source has been copied into this repository. Necessary integration
behavior is isolated in adapters, with contract fixtures.

Pretrained checkpoints: standalone RetroChimeraDeNovo and ForwardChimeraDeNovo,
MIT licenses on their official Figshare records:
https://figshare.com/articles/software/RetroChimeraDeNovo_Pistachio_/31150195
https://figshare.com/articles/software/ForwardChimeraDeNovo_Pistachio_/32994914

Both use Pistachio training data. Their agreement is not independent confirmation.
Training overlap with a future evaluation dataset must be audited/disclosed.

The current specification is `ARCHITECTURE.md`, together with the unchanged
identity, status and verification contracts in the original architecture document.
Research experiments and limitations are recorded in `RESEARCH.md`.

## License and citation

Copyright 2026 soumik15630m. ChemLab's original source and documentation are
licensed under the [Apache License 2.0](LICENSE). Third-party software, models and
datasets retain their own terms; see [artifact sources](docs/artifact-sources.md).

For research use, see [CITATION.md](CITATION.md) and record the exact Git commit
alongside the model, data and execution settings used.
