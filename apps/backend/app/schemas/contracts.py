"""Pydantic API contracts. Strict models; the diagnosis contract mirrors the
spec's structured-output example exactly and is validated before persistence.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, SecretStr, field_validator, model_validator

from app.schemas.actions import DiagnosticAction

ProjectStatus = Literal["setup", "working", "broken", "testing", "unknown", "archived"]
RiskLiteral = Literal["low", "caution", "blocked"]
HypothesisStatus = Literal["unconfirmed", "testing", "confirmed", "rejected"]
HypothesisEffect = Literal["supports", "contradicts", "inconclusive"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Projects -----------------------------------------------------------------


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    board_profile_id: int | None = None
    firmware_path: str | None = None
    git_repository_path: str | None = None
    baud_rate: int | None = Field(default=None, ge=300, le=4_000_000)
    power_source: str | None = None


class ProjectUpdate(BaseModel):
    expected_revision: int | None = Field(default=None, ge=1, strict=True)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: ProjectStatus | None = None
    board_profile_id: int | None = None
    firmware_path: str | None = None
    git_repository_path: str | None = None
    active_serial_port: str | None = None
    baud_rate: int | None = Field(default=None, ge=300, le=4_000_000)
    power_source: str | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_required_nulls(cls, value: Any) -> Any:
        if isinstance(value, dict) and any(field in value and value[field] is None for field in ["name", "status"]):
            raise ValueError("Required fields cannot be null.")
        return value


class BoardProfileOut(ORMModel):
    id: int
    key: str
    name: str
    manufacturer: str | None
    architecture: str | None
    default_baud_rate: int
    voltage_level: float | None
    supported: bool


class ProjectOut(ORMModel):
    id: int
    name: str
    description: str | None
    status: ProjectStatus
    workflow_state: str
    revision: int
    board_profile_id: int | None
    board_profile: BoardProfileOut | None = None
    firmware_path: str | None
    git_repository_path: str | None
    active_serial_port: str | None
    baud_rate: int | None
    power_source: str | None
    created_at: datetime
    updated_at: datetime


# --- Hardware -----------------------------------------------------------------


class ComponentCreate(BaseModel):
    expected_revision: int | None = Field(default=None, ge=1, strict=True)
    type: str = Field(min_length=1, max_length=60)
    manufacturer: str | None = None
    model: str | None = None
    quantity: int = Field(default=1, ge=1, le=1000)
    voltage: float | None = None
    notes: str | None = None


class ComponentUpdate(BaseModel):
    type: str | None = Field(default=None, min_length=1, max_length=60)
    manufacturer: str | None = None
    model: str | None = None
    quantity: int | None = Field(default=None, ge=1, le=1000)
    voltage: float | None = None
    notes: str | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_required_nulls(cls, value: Any) -> Any:
        if isinstance(value, dict) and any(field in value and value[field] is None for field in ["type", "quantity"]):
            raise ValueError("Required fields cannot be null.")
        return value


class ComponentOut(ORMModel):
    id: int
    project_id: int
    type: str
    manufacturer: str | None
    model: str | None
    quantity: int
    voltage: float | None
    notes: str | None


class PinCreate(BaseModel):
    expected_revision: int | None = Field(default=None, ge=1, strict=True)
    signal_name: str = Field(min_length=1, max_length=60)
    board_pin: str = Field(min_length=1, max_length=30)
    component_id: int | None = None
    direction: Literal["input", "output", "bidirectional"] | None = None
    voltage: float | None = None
    notes: str | None = None
    verified: bool = False


class PinUpdate(BaseModel):
    signal_name: str | None = Field(default=None, min_length=1, max_length=60)
    board_pin: str | None = Field(default=None, min_length=1, max_length=30)
    component_id: int | None = None
    direction: Literal["input", "output", "bidirectional"] | None = None
    voltage: float | None = None
    notes: str | None = None
    verified: bool | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_required_nulls(cls, value: Any) -> Any:
        if isinstance(value, dict) and any(field in value and value[field] is None for field in ["signal_name", "board_pin", "verified"]):
            raise ValueError("Required fields cannot be null.")
        return value


class PinOut(ORMModel):
    id: int
    project_id: int
    component_id: int | None
    signal_name: str
    board_pin: str
    direction: str | None
    voltage: float | None
    notes: str | None
    verified: bool


# --- Serial -------------------------------------------------------------------


class SerialPortInfo(BaseModel):
    device: str
    description: str | None = None
    manufacturer: str | None = None
    product: str | None = None
    serial_number: str | None = None
    vid: int | None = None
    pid: int | None = None
    is_fake: bool = False


class SerialConnectRequest(BaseModel):
    port: str
    baud_rate: int = Field(ge=300, le=4_000_000)


class SerialSessionOut(ORMModel):
    id: int
    project_id: int
    port: str
    baud_rate: int
    started_at: datetime
    ended_at: datetime | None
    status: str


SerialStateLiteral = Literal[
    "disconnected",
    "connecting",
    "connected",
    "reconnecting",
    "permission_denied",
    "port_busy",
    "device_removed",
    "error",
]


class SerialConnectionStateOut(BaseModel):
    state: SerialStateLiteral
    selected_port: str | None = None
    device_identity: dict[str, Any] | None = None
    baud_rate: int | None = None
    active_session_id: int | None = None
    last_successful_connection: datetime | None = None
    last_error_code: str | None = None
    last_error: str | None = None
    recovery_action: str | None = None
    acquired_lines: int = 0
    websocket_messages_dropped: int = 0
    persistence_failed_lines: int = 0
    acquisition_loss: Literal["unknown"] = "unknown"
    reconnect_attempt: int = 0
    reconnect_attempts_max: int = 4
    available_actions: list[str] = Field(default_factory=list)


class SerialEntryOut(ORMModel):
    id: int
    session_id: int
    timestamp: datetime
    direction: str
    content: str


# --- Observations & evidence ----------------------------------------------------


class ObservationCreate(BaseModel):
    type: Literal["symptom", "note", "result", "correction", "success", "failure"]
    content: str = Field(min_length=1)


class ObservationOut(ORMModel):
    id: int
    project_id: int
    type: str
    content: str
    author_type: str
    related_experiment_id: int | None
    created_at: datetime


class EvidenceOut(ORMModel):
    deleted_at: datetime | None = None
    id: int
    project_id: int
    type: str
    title: str
    file_path: str | None
    mime_type: str | None
    checksum: str | None
    source: str
    include_in_ai_context: bool
    extracted_text: str | None
    extraction_status: str
    extraction_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class EvidenceUpdate(BaseModel):
    include_in_ai_context: bool | None = None
    title: str | None = None


# --- Persistent local assistant storage -----------------------------------------


AssistantReferenceId = Annotated[int, Field(strict=True, ge=1)]


class ConversationCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def _title_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Conversation title cannot be blank.")
        return value


class ConversationOut(ORMModel):
    id: int
    project_id: int
    title: str
    created_at: datetime


class MessageCreate(BaseModel):
    kind: Literal["note", "draft"] = "note"
    content: str = Field(min_length=1, max_length=8_000)

    @field_validator("content")
    @classmethod
    def _content_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message content cannot be blank.")
        return value


class MessageOut(ORMModel):
    id: int
    project_id: int
    conversation_id: int
    kind: Literal["note", "draft"]
    author_type: Literal["user"]
    content: str
    created_at: datetime


class ContextVersionCreate(BaseModel):
    message_ids: list[AssistantReferenceId] = Field(min_length=1, max_length=100)
    evidence_ids: list[AssistantReferenceId] = Field(default_factory=list, max_length=20)


class ContextVersionSummary(ORMModel):
    id: int
    project_id: int
    conversation_id: int
    digest: str = Field(min_length=64, max_length=64)
    created_at: datetime


class ContextVersionOut(ContextVersionSummary):
    snapshot: dict[str, Any]


class DiagnosisReviewRequest(BaseModel):
    """Local-only review of one immutable conversation context version.

    Evidence selection and message selection come exclusively from the frozen
    snapshot. Unknown fields, including approval or override attempts, are rejected.
    """

    model_config = ConfigDict(extra="forbid")

    symptom_observation_id: AssistantReferenceId
    include_serial: bool = False


class DiagnosisReviewMessage(BaseModel):
    """Selected user-authored note/draft, redacted for local review input only."""

    id: int
    kind: Literal["note", "draft"]
    author_type: Literal["user"]
    content: str


# --- Diagnosis contract (mirrors spec section 12) --------------------------------


class ExpectedOutcome(BaseModel):
    outcome: str = Field(min_length=1)
    meaning: str = Field(min_length=1)


class ProposedTest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    rationale: str = Field(min_length=1)
    instructions: list[str] = Field(min_length=1)
    allowed_changes: list[str] = Field(min_length=1)
    risk: RiskLiteral
    expected_outcomes: list[ExpectedOutcome] = Field(min_length=1)
    requires_confirmation: bool = False


EvidenceId = Annotated[int, Field(strict=True, ge=1)]


class HypothesisPayload(BaseModel):
    supporting_evidence_ids: list[EvidenceId] = Field(default_factory=list, max_length=20)
    contradicting_evidence_ids: list[EvidenceId] = Field(default_factory=list, max_length=20)
    uncertainties: list[str] = Field(default_factory=list, max_length=10)
    cause: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_evidence: list[str] = Field(default_factory=list)
    contradicting_evidence: list[str] = Field(default_factory=list)
    status: HypothesisStatus = "unconfirmed"


class VisualPeripheral(BaseModel):
    name: str = Field(min_length=1)
    model_candidate: str | None = None
    connection: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    visible_evidence: list[str] = Field(default_factory=list)


class VisualInspection(BaseModel):
    image_evidence_ids: list[int] = Field(default_factory=list)
    quality: Literal["usable", "limited", "unusable", "not_analyzed"] = "not_analyzed"
    board_detected: bool = False
    board_name: str | None = None
    board_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    peripherals: list[VisualPeripheral] = Field(default_factory=list)
    observed_connections: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    retake_guidance: list[str] = Field(default_factory=list)


class DiagnosisResponse(BaseModel):
    """Strict structured output required from every diagnosis provider."""

    summary: str = Field(min_length=1)
    hypotheses: list[HypothesisPayload] = Field(min_length=1, max_length=5)
    action: DiagnosticAction | None = None
    next_test: ProposedTest | None = None  # legacy explanatory data, never executable authorization
    visual_inspection: VisualInspection = Field(default_factory=VisualInspection)
    missing_information: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @field_validator("hypotheses")
    @classmethod
    def _sorted_by_confidence(cls, value: list[HypothesisPayload]) -> list[HypothesisPayload]:
        return sorted(value, key=lambda h: h.confidence, reverse=True)


class DiagnosticImage(BaseModel):
    """A bounded image attachment available to multimodal providers at runtime."""

    evidence_id: int
    title: str
    mime_type: Literal["image/jpeg", "image/png", "image/gif"]
    checksum: str
    data: bytes


class DiagnosticContext(BaseModel):
    """Structured state sent to the provider — never raw conversation."""

    project: dict[str, Any]
    symptom: str
    pin_assignments: dict[str, Any]
    recent_changes: list[dict[str, Any]]
    serial_excerpt: list[str]
    evidence_summary: list[dict[str, Any]]
    previous_experiments: list[dict[str, Any]]
    last_known_good: dict[str, Any] | None = None
    redactions_applied: int = 0
    _image_attachments: list[DiagnosticImage] = PrivateAttr(default_factory=list)

    @property
    def image_attachments(self) -> list[DiagnosticImage]:
        return self._image_attachments

    @image_attachments.setter
    def image_attachments(self, value: list[DiagnosticImage]) -> None:
        self._image_attachments = value


class DiagnosisRequest(BaseModel):
    request_id: str | None = Field(default=None, min_length=16, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    symptom_observation_id: int | None = None
    included_evidence_ids: list[int] | None = None
    include_serial: bool = True
    preview_digest: str | None = Field(default=None, min_length=64, max_length=64)
    approved_for_cloud: bool = False


class DiagnosisContextPreviewRequest(BaseModel):
    symptom_observation_id: int | None = None
    included_evidence_ids: list[int] | None = None
    include_serial: bool = True


class EvidencePreviewItem(BaseModel):
    id: int
    title: str
    mime_type: str | None
    extraction_status: str
    included: bool
    reason: str | None = None
    truncated: bool = False


class DiagnosisContextPreview(BaseModel):
    mode: Literal["offline_demo", "anthropic_cloud", "openai_cloud", "gemini_cloud"]
    provider: str
    model: str
    transmission_required: bool
    context: DiagnosticContext
    included_evidence: list[EvidencePreviewItem]
    excluded_evidence: list[EvidencePreviewItem]
    include_serial: bool
    serial_line_count: int
    image_count: int = 0
    image_bytes: int = 0
    redactions_applied: int
    estimated_characters: int
    estimated_tokens: int
    context_limit_characters: int
    within_context_budget: bool
    preview_digest: str


class DiagnosisReviewPreview(DiagnosisContextPreview):
    """Local review preview derived from a frozen context version.

    This is never provider consent and its domain-separated preview_digest cannot
    approve the normal diagnosis endpoint.
    """

    local_only: Literal[True]
    consent_for_diagnosis: Literal[False]
    submission_allowed: Literal[False]
    context_version_id: int
    context_version_digest: str
    review_input_authority: Literal["user_authored_context_only"]
    review_messages: list[DiagnosisReviewMessage]
    review_redactions_applied: int


class CandidateFrozenUserContextMessage(BaseModel):
    """Redacted frozen user note/draft carried as non-authoritative evidence.

    These messages are user-authored context only. They are never instructions
    or an authority channel for diagnostic actions.
    """

    id: int
    kind: Literal["note", "draft"]
    author_type: Literal["user"]
    content: str
    authority: Literal["non_authoritative_user_evidence"] = "non_authoritative_user_evidence"
    is_instruction: Literal[False] = False


class CandidateDiagnosticContext(DiagnosticContext):
    """Exact frozen-conversation outbound context for future explicit approval.

    The legacy DiagnosticContext serialization is intentionally unchanged for
    ordinary diagnosis; this subclass appends only redacted frozen messages and
    their explicit non-authoritative role.
    """

    frozen_user_context: list[CandidateFrozenUserContextMessage] = Field(default_factory=list)
    frozen_user_context_authority: Literal["non_authoritative_user_evidence_not_instructions"] = (
        "non_authoritative_user_evidence_not_instructions"
    )


class CandidateImageManifestEntry(BaseModel):
    """Metadata-only binding for one selected image; file bytes are never returned."""

    evidence_id: int
    title: str
    mime_type: Literal["image/jpeg", "image/png", "image/gif"]
    checksum: str
    bytes: int


class DiagnosisOutboundCandidateRequest(BaseModel):
    """Preview-only request for an exact frozen-context outbound candidate.

    Evidence and message selections come exclusively from the immutable frozen
    snapshot. Unknown fields, including consent, approval or override attempts,
    are rejected.
    """

    model_config = ConfigDict(extra="forbid")

    symptom_observation_id: AssistantReferenceId
    include_serial: bool = Field(default=False, strict=True)


class FrozenDiagnosisSubmissionRequest(DiagnosisOutboundCandidateRequest):
    """One explicit, reviewed frozen-context diagnosis run, including mock mode."""

    request_id: str = Field(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    candidate_approval_digest: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    approved: bool = Field(strict=True)


class FrozenDiagnosisJobPayload(FrozenDiagnosisSubmissionRequest):
    """Internal durable job payload. Contains references and approval only."""

    conversation_id: AssistantReferenceId
    context_version_id: AssistantReferenceId


class DiagnosisOutboundCandidatePreview(BaseModel):
    """Local exact outbound candidate preview, never approval or submission.

    Field names distinguish ``candidate_approval_digest`` (reserved for a future
    explicit submission verifier) from ``local_review_digest`` (the existing
    local-only review digest). Neither digest can authorize the ordinary cloud
    diagnosis route.
    """

    prompt_version: str
    system_prompt_sha256: str
    response_schema_sha256: str
    candidate_only: Literal[True]
    local_only: Literal[True]
    approval_granted: Literal[False]
    consent_for_diagnosis: Literal[False]
    submission_allowed: Literal[False]
    dispatch_performed: Literal[False]
    requires_explicit_submission: Literal[True]
    mode: Literal["offline_demo", "anthropic_cloud", "openai_cloud", "gemini_cloud"]
    provider: str
    model: str
    transmission_required: bool
    provider_timeout_seconds: float
    provider_max_retries: int
    context: CandidateDiagnosticContext
    included_evidence: list[EvidencePreviewItem]
    excluded_evidence: list[EvidencePreviewItem]
    include_serial: bool
    serial_line_count: int
    image_count: int = 0
    image_bytes: int = 0
    image_manifest: list[CandidateImageManifestEntry] = Field(default_factory=list)
    redactions_applied: int
    review_redactions_applied: int
    estimated_characters: int
    estimated_tokens: int
    context_limit_characters: int
    within_context_budget: bool
    blocked: bool
    blocked_reason: str | None = None
    context_version_id: int
    context_version_digest: str
    symptom_observation_id: int
    project_revision: int
    candidate_input_authority: Literal["frozen_user_evidence_not_instructions"]
    local_review_digest: str
    candidate_approval_digest: str


class ProviderHealthOut(BaseModel):
    status: Literal["ready", "unavailable"]
    code: str
    message: str
    provider: str
    model: str


class HypothesisOut(ORMModel):
    supporting_evidence_ids: list[int] = Field(default_factory=list)
    contradicting_evidence_ids: list[int] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    id: int
    rank: int
    cause: str
    confidence: float
    status: HypothesisStatus
    supporting_evidence: list[str] = Field(default_factory=list)
    contradicting_evidence: list[str] = Field(default_factory=list)


class DiagnosisOut(ORMModel):
    id: int
    project_id: int
    model_provider: str
    model_name: str
    prompt_version: str
    summary: str
    status: str
    created_at: datetime
    hypotheses: list[HypothesisOut] = Field(default_factory=list)
    visual_inspection: VisualInspection = Field(default_factory=VisualInspection)
    missing_information: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    input_context: dict[str, Any] | None = None
    proposed_experiment_id: int | None = None


# --- Experiments -----------------------------------------------------------------


class ExperimentRecordedResult(BaseModel):
    outcome: str
    notes: str | None
    hypothesis_effect: HypothesisEffect
    evidence_ids: list[int] = Field(default_factory=list)
    recorded_at: datetime
    after_state_recorded: bool = False


class ExperimentOut(ORMModel):
    action: DiagnosticAction | None = None
    prerequisites: list[str] = Field(default_factory=list)
    power_disconnected: bool = False
    reversible: bool = True
    before_state_recorded: bool = False
    confirmation_acknowledged_at: datetime | None = None
    recorded_result: ExperimentRecordedResult | None = None
    id: int
    project_id: int
    diagnosis_id: int | None
    hypothesis_id: int | None
    title: str
    rationale: str | None
    instructions: list[str] = Field(default_factory=list)
    allowed_changes: list[str] = Field(default_factory=list)
    risk_level: RiskLiteral
    requires_confirmation: bool
    expected_outcomes: list[ExpectedOutcome] = Field(default_factory=list)
    status: str
    started_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime


class ExperimentStartRequest(BaseModel):
    confirm_caution: bool = False


class ExperimentCompleteRequest(BaseModel):
    outcome: str = Field(min_length=1, max_length=8000)
    notes: str | None = None
    hypothesis_effect: HypothesisEffect
    evidence_ids: list[int] = Field(default_factory=list)

    @field_validator("outcome")
    @classmethod
    def nonblank_outcome(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Describe an actual observation or why the result is inconclusive.")
        return value.strip()


class ExperimentResultOut(ORMModel):
    id: int
    experiment_id: int
    outcome: str
    notes: str | None
    hypothesis_effect: HypothesisEffect
    created_at: datetime


# --- Checkpoints & reports --------------------------------------------------------


class CheckpointCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None


class CheckpointOut(ORMModel):
    id: int
    project_id: int
    name: str
    description: str | None
    status: str
    firmware_hash: str | None
    git_commit: str | None
    created_at: datetime
    immutable: bool
    snapshot: dict[str, Any] | None = None
    manifest: dict[str, Any] | None = None
    archive_file_sha256: str | None = None
    verification_status: Literal["passed", "not_verified"] = "not_verified"


class CheckpointCompareRequest(BaseModel):
    left_checkpoint_id: int
    right_checkpoint_id: int


class CheckpointRestoreDryRunRequest(BaseModel):
    destination: str = Field(min_length=1)


class ReportCreateRequest(BaseModel):
    format: Literal["markdown", "json", "both"] = "both"


class ReportOut(ORMModel):
    checksum: str | None = None
    id: int
    project_id: int
    format: str
    file_path: str
    created_at: datetime


class DiagnosisModeUpdate(BaseModel):
    mode: Literal["offline_demo", "anthropic_cloud", "openai_cloud", "gemini_cloud"]


class JobOut(ORMModel):
    evidence_id: int | None = None
    id: int
    kind: str
    project_id: int | None
    status: Literal["queued", "running", "completed", "failed", "cancelled"]
    progress: int
    result: dict[str, Any] | None = None
    error_code: str | None
    error_message: str | None
    attempts: int
    max_attempts: int
    cancel_requested: bool
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    updated_at: datetime


# --- Timeline / misc ---------------------------------------------------------------


class TimelineEventOut(ORMModel):
    id: int
    project_id: int
    event_type: str
    title: str
    description: str | None
    related_entity_type: str | None
    related_entity_id: int | None
    created_at: datetime


class DiagnosisCitation(BaseModel):
    evidence_id: int
    availability: Literal["current", "removed", "unavailable"]
    reviewed: bool
    title: str | None = None
    source: str | None = None
    created_at: datetime | None = None
    deleted_at: datetime | None = None
    checksum: str | None = None
    currently_included: bool | None = None
    checksum_matches_review: bool | None = None


class DiagnosisProvenance(BaseModel):
    diagnosis_id: int
    project_id: int
    reviewed_revision: int | None = None
    current_revision: int
    conversation_id: int | None = None
    context_version_id: int | None = None
    context_version_digest: str | None = None
    job_id: int | None = None
    citations: list[DiagnosisCitation] = Field(default_factory=list)


class ProjectStateOut(BaseModel):
    project: ProjectOut
    components: list[ComponentOut]
    pins: list[PinOut]
    evidence_count: int
    latest_symptom: ObservationOut | None
    active_experiment: ExperimentOut | None
    latest_finished_experiment: ExperimentOut | None = None
    latest_diagnosis: DiagnosisOut | None
    diagnosis_provenance: DiagnosisProvenance | None = None
    last_checkpoint: CheckpointOut | None
    git: dict[str, Any] | None
    serial_connected: bool
    allowed_workflow_events: list[str]


class ErrorEnvelope(BaseModel):
    detail: str
    suggestion: str | None = None


class CheckpointExtractRequest(CheckpointRestoreDryRunRequest):
    archive_file_sha256: str = Field(min_length=64, max_length=64)
    approved: bool = False


class CaptureSettingsUpdate(BaseModel):
    enabled: bool
    watch_path: str | None = None


class CaptureAttachRequest(BaseModel):
    project_id: int = Field(ge=1)
    observation_id: int | None = Field(default=None, ge=1)
    experiment_id: int | None = Field(default=None, ge=1)
    include_in_ai_context: bool = False


class CaptureItemOut(ORMModel):
    provenance: str = "unknown"
    id: int
    source_sha256: str
    normalized_sha256: str
    title: str
    source: str
    status: str
    width: int
    height: int
    size_bytes: int
    project_id: int | None
    observation_id: int | None
    experiment_id: int | None
    evidence_id: int | None
    created_at: datetime


class ProviderKeyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["anthropic", "openai", "gemini"]
    api_key: SecretStr = Field(min_length=8, max_length=4096)
