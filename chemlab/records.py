from __future__ import annotations

import hashlib
import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_serializer, model_validator


def canonical_bytes(value: Any) -> bytes:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=True
    ).encode("ascii")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)
    schema_version: Literal[1] = 1


class Molecule(Record):
    status: Literal["ok"] = "ok"
    original_smiles: str
    canonical_smiles: str
    identity_policy: Literal["identity-v1"] = "identity-v1"
    mapped_smiles: str | None = None
    unspecified_stereo: bool
    specified_stereo: bool


class MoleculeError(Record):
    status: Literal["parse_error", "unsupported_input"]
    original_smiles: str
    error: str


MoleculeResult = Annotated[Molecule | MoleculeError, Field(discriminator="status")]
Status = Literal["pass", "fail", "unknown", "not_checked", "error", "not_applicable"]
StructuralStatus = Literal["verified", "rejected", "unresolved"]
ForwardStatus = Literal["consistent", "conflict", "incomplete", "not_applicable"]
TerminationReason = Literal[
    "already_in_stock",
    "budget_exhausted",
    "candidate_space_exhausted",
    "requested_route_count_reached",
    "execution_error",
]


class Check(Record):
    name: str
    version: str = "1"
    status: Status
    reason: str
    mandatory: bool = True
    inputs: dict[str, Any] = Field(default_factory=dict)
    evidence: tuple[str, ...] = ()
    settings: dict[str, Any] = Field(default_factory=dict)


class ModelManifest(Record):
    name: str
    kind: Literal["template_based", "template_free", "forward"]
    backend: Literal["command", "replay", "syntheseus", "python"]
    checkpoint: str
    checkpoint_hash: str
    training_provenance: str
    license: str
    preprocessing: Literal["identity", "remove_stereo", "bare_organic_spelling"] = "identity"
    supported_atomic_numbers: tuple[int, ...] | None = None
    score_semantics: Literal["probability", "negative_log_cost", "cost"]
    score_direction: Literal["higher", "lower"]
    command: tuple[str, ...] = ()
    model_class: str | None = None
    device: str = "cpu"
    dtype: str = "float32"
    architecture_id: str = "unspecified"
    representation: str = "smiles"
    tokenizer_path: str | None = None
    tokenizer_hash: str | None = None
    provider_version: str = "1"
    determinism: Literal["deterministic", "seeded", "stochastic"] = "deterministic"
    inference_seed: int = 0
    decoding: dict[str, Any] = Field(default_factory=dict)
    templates: dict[str, str] = Field(default_factory=dict)
    template_order: tuple[str, ...] = ()
    template_settings: dict[str, Any] = Field(
        default_factory=lambda: {"combine_enantiomers": False, "keep_mapnums": False}
    )
    replay_file: str | None = None
    timeout_seconds: float = Field(default=120, gt=0)

    @model_validator(mode="after")
    def compatible(self) -> ModelManifest:
        expected = "higher" if self.score_semantics == "probability" else "lower"
        if self.score_direction != expected:
            raise ValueError("Score direction is incompatible with its cost transformation")
        if self.backend == "command" and not self.command:
            raise ValueError("Command backend requires an explicit argv")
        if self.backend == "replay" and not self.replay_file:
            raise ValueError("Replay backend requires a source artifact file")
        if self.backend in ("syntheseus", "python") and not self.model_class:
            raise ValueError("Native backends require a provider class")
        if bool(self.tokenizer_path) != bool(self.tokenizer_hash):
            raise ValueError("Tokenizer path and hash must be supplied together")
        if self.backend == "syntheseus" and self.determinism == "stochastic":
            raise ValueError("Native model caching cannot provide independent stochastic calls")
        if self.kind == "template_based":
            if not self.templates or set(self.template_order) != set(self.templates):
                raise ValueError("Template vocabulary and its exact order are required")
            if len(set(self.template_order)) != len(self.template_order):
                raise ValueError("Template vocabulary has duplicate IDs")
        return self


class Candidate(Record):
    status: Literal["ok"] = "ok"
    index: int = Field(ge=0)
    product: Molecule
    precursors: tuple[Molecule, ...] = Field(min_length=1)
    score: FiniteFloat
    cost: FiniteFloat = Field(ge=0)
    template_id: str | None = None
    mapped_reaction: str | None = None
    mapping_required: bool = False


class CandidateError(Record):
    status: Literal["error"] = "error"
    index: int = Field(ge=0)
    raw: Any
    error: str


CandidateResult = Annotated[Candidate | CandidateError, Field(discriminator="status")]


class Prediction(Record):
    manifest_ref: str
    effective_input: str
    requested_count: int = Field(gt=0)
    raw_output: Any
    candidates: tuple[CandidateResult, ...]
    status: Literal["ok", "error"]
    error: str | None = None
    settings: dict[str, Any]


class Occurrence(Record):
    id: str
    molecule: Molecule


class Step(Record):
    """One selected transformation, bound either to a model candidate or a reported row.

    A step carries exactly one provenance. Model provenance is an immutable adapter
    prediction; reported provenance is a preserved patent row in a bound reaction
    library. A reported row is a recorded claim, not a demonstrated preparation.
    """

    id: str
    product_id: str
    precursor_ids: tuple[str, ...] = Field(min_length=1)
    prediction_ref: str | None = None
    candidate_index: int | None = Field(default=None, ge=0)
    library_ref: str | None = None
    library_source: str | None = None
    library_row: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def exactly_one_provenance(self) -> Step:
        model = (self.prediction_ref, self.candidate_index)
        reported = (self.library_ref, self.library_source, self.library_row)
        if any(v is None for v in model) and not all(v is None for v in model):
            raise ValueError("Model provenance requires both a prediction and its candidate index")
        if any(v is None for v in reported) and not all(v is None for v in reported):
            raise ValueError("Reported provenance requires a library, source and row together")
        if all(v is None for v in model) == all(v is None for v in reported):
            raise ValueError("A step needs exactly one of model or reported provenance")
        return self

    @model_serializer(mode="wrap")
    def preserve_legacy_encoding(self, handler):
        # Absent provenance must not change existing route content addresses.
        data = handler(self)
        for key in (
            "prediction_ref",
            "candidate_index",
            "library_ref",
            "library_source",
            "library_row",
        ):
            if data.get(key) is None:
                data.pop(key, None)
        return data


class Route(Record):
    root_id: str
    molecules: tuple[Occurrence, ...] = Field(min_length=1)
    steps: tuple[Step, ...]
    search_cost: FiniteFloat = Field(ge=0)
    source: str


class Stock(Record):
    name: str
    source: str
    license: str
    identities: tuple[str, ...]
    source_artifact_ref: str | None = None
    ingestion_report_ref: str | None = None
    component_refs: tuple[str, ...] = ()

    @model_serializer(mode="wrap")
    def preserve_legacy_encoding(self, handler):
        # Empty provenance must not change existing stock content addresses.
        data = handler(self)
        for key in ("source_artifact_ref", "ingestion_report_ref", "component_refs"):
            if data.get(key) in (None, [], ()):
                data.pop(key, None)
        return data


class ForwardEvidence(Record):
    manifest_ref: str
    effective_input: str
    requested_count: int = Field(gt=0)
    products: tuple[MoleculeResult, ...]
    raw_output: Any
    status: Literal["ok", "error"]
    error: str | None = None
    information_lost: bool = False
    settings: dict[str, Any]


class PrecedentSource(Record):
    source_id: str
    product: str
    precursors: tuple[str, ...]
    template_id: str | None = None
    template_smarts: str | None = None
    reference: str | None = None


class Corpus(Record):
    name: str
    version: str
    partition: Literal["training", "development", "final_reference"]
    source: str
    license: str
    multiplicity: Literal["occurrences", "unique"]
    source_artifact_ref: str | None = None
    ingestion_report_ref: str | None = None
    records: tuple[PrecedentSource, ...]


class RunConfig(Record):
    backward_manifest: str
    forward_manifest: str | None
    stock_ref: str
    corpus_ref: str | None = None
    prediction_count: int = Field(gt=0)
    forward_k: int = Field(gt=0)
    logical_expansion_limit: int = Field(gt=0)
    route_limit: int = Field(gt=0)
    max_depth: int = Field(gt=0)
    actual_inference_limit: int | None = Field(default=None, gt=0)
    time_limit_seconds: float | None = Field(default=None, gt=0)
    mapping_profile: Literal["auxiliary", "mapping-required"] = "auxiliary"
    forward_profile: Literal["auxiliary", "round-trip-required"] = "auxiliary"
    full_diagnostics: bool = False
    seed: int
    knowledge_ref: str | None = None
    precedent_policy: Literal["disabled", "corpus_first", "augment"] = "disabled"

    @model_validator(mode="after")
    def precedent_binding(self) -> RunConfig:
        if self.precedent_policy != "disabled" and not self.knowledge_ref:
            raise ValueError("Reported-precedent expansion requires a bound reaction library")
        return self

    @model_validator(mode="after")
    def forward_binding(self) -> RunConfig:
        if self.forward_profile == "round-trip-required" and not self.forward_manifest:
            raise ValueError("A required forward round trip needs a forward model")
        return self

    @model_serializer(mode="wrap")
    def preserve_legacy_encoding(self, handler):
        # An unused precedent policy must not change existing run content addresses.
        data = handler(self)
        if data.get("knowledge_ref") is None:
            data.pop("knowledge_ref", None)
        if data.get("precedent_policy") == "disabled":
            data.pop("precedent_policy", None)
        if data.get("forward_profile") == "auxiliary":
            data.pop("forward_profile", None)
        return data


#: Every meaning the verifier has ever had. A behaviour change adds a label
#: here rather than redefining one, so two reports that agree on the label
#: agree on what the word "verified" meant when they were written.
VerificationPolicy = Literal[
    "verification-v1",
    "verification-v1.1",
    "verification-v1.2",
    "verification-v1.3",
    "verification-v1.4",
    "verification-v1.5",
]


class VerificationReport(Record):
    route_hash: str
    target: str
    stock_ref: str
    policy: VerificationPolicy = "verification-v1.2"
    mapping_profile: Literal["auxiliary", "mapping-required"]
    forward_profile: Literal["auxiliary", "round-trip-required"] = "auxiliary"
    structural_status: Literal["verified", "rejected", "unresolved"]
    forward_status: Literal["consistent", "conflict", "incomplete", "not_applicable"]
    checks: tuple[Check, ...]
    mapping_coverage: dict[str, int]
    precedent: dict[str, Any]

    @model_serializer(mode="wrap")
    def preserve_legacy_encoding(self, handler):
        # An auxiliary forward profile is the historical behaviour and must not
        # move the content address of a report produced under it.
        data = handler(self)
        if data.get("forward_profile") == "auxiliary":
            data.pop("forward_profile", None)
        return data


class SearchResult(Record):
    routes: tuple[Route, ...]
    termination_reason: Literal[
        "already_in_stock",
        "budget_exhausted",
        "candidate_space_exhausted",
        "requested_route_count_reached",
        "execution_error",
    ]
    exhausted_limit: str | None = None
    candidate_routes_found: int
    duplicate_discoveries: int
    logical_expansions: int
    actual_inferences: int
    cache_hits: int
    prediction_refs: tuple[str, ...] = ()
    error: str | None = None
    precedent_policy: Literal["disabled", "corpus_first", "augment"] = "disabled"
    precedent_expansions: int = 0
    precedent_reactions: int = 0
    model_expansions: int = 0
    library_refs: tuple[str, ...] = ()
    #: Molecules the model declined. They yield no children, so reduced
    #: coverage is recorded rather than inferred from a missing route.
    unsupported_expansions: int = 0
    unsupported_molecules: tuple[str, ...] = ()
    #: Otherwise expandable nodes the depth cap refused. A search can spend its
    #: whole expansion budget on branches the cap had already cut and terminate
    #: as budget_exhausted, which names the wrong limit; this separates the two.
    #: It counts refusals, not distinct molecules, so it can exceed the budget.
    depth_limited_expansions: int = 0
    depth_limited_molecules: tuple[str, ...] = ()

    @model_serializer(mode="wrap")
    def preserve_legacy_encoding(self, handler):
        # A disabled precedent policy must not change existing search payloads.
        data = handler(self)
        if not data.get("unsupported_expansions"):
            for key in ("unsupported_expansions", "unsupported_molecules"):
                data.pop(key, None)
        if not data.get("depth_limited_expansions"):
            for key in ("depth_limited_expansions", "depth_limited_molecules"):
                data.pop(key, None)
        if data.get("precedent_policy") == "disabled":
            for key in (
                "precedent_policy",
                "precedent_expansions",
                "precedent_reactions",
                "model_expansions",
                "library_refs",
            ):
                data.pop(key, None)
        return data
