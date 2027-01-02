"""SQLAlchemy models — one class per spec entity (section 10)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="setup")  # setup|working|broken|testing|unknown|archived
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    workflow_state: Mapped[str] = mapped_column(String(30), default="project_ready")
    board_profile_id: Mapped[int | None] = mapped_column(ForeignKey("board_profiles.id"))
    firmware_path: Mapped[str | None] = mapped_column(Text)
    git_repository_path: Mapped[str | None] = mapped_column(Text)
    active_serial_port: Mapped[str | None] = mapped_column(String(200))
    baud_rate: Mapped[int | None] = mapped_column(Integer)
    power_source: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __mapper_args__: dict[str, Any] = {"version_id_col": revision, "version_id_generator": False}  # noqa: RUF012 - SQLAlchemy mapper config

    board_profile: Mapped[BoardProfile | None] = relationship()
    components: Mapped[list[Component]] = relationship(back_populates="project", cascade="all, delete-orphan")
    pins: Mapped[list[PinAssignment]] = relationship(back_populates="project", cascade="all, delete-orphan")


class BoardProfile(Base):
    __tablename__ = "board_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    manufacturer: Mapped[str | None] = mapped_column(String(120))
    architecture: Mapped[str | None] = mapped_column(String(60))
    default_baud_rate: Mapped[int] = mapped_column(Integer, default=115200)
    voltage_level: Mapped[float | None] = mapped_column(Float)
    common_usb_identifiers: Mapped[str | None] = mapped_column(Text)  # JSON list of vid:pid
    supported: Mapped[bool] = mapped_column(Boolean, default=True)
    metadata_json: Mapped[str | None] = mapped_column(Text)


class Component(Base):
    __tablename__ = "components"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(60))
    manufacturer: Mapped[str | None] = mapped_column(String(120))
    model: Mapped[str | None] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    voltage: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[str | None] = mapped_column(Text)

    project: Mapped[Project] = relationship(back_populates="components")


class PinAssignment(Base):
    __tablename__ = "pin_assignments"
    __table_args__ = (UniqueConstraint("project_id", "signal_name", name="uq_pin_signal_per_project"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    component_id: Mapped[int | None] = mapped_column(ForeignKey("components.id", ondelete="SET NULL"))
    signal_name: Mapped[str] = mapped_column(String(60))
    board_pin: Mapped[str] = mapped_column(String(30))
    direction: Mapped[str | None] = mapped_column(String(20))  # input|output|bidirectional
    voltage: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    project: Mapped[Project] = relationship(back_populates="pins")


class Observation(Base):
    __tablename__ = "observations"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(20))  # symptom|note|result|correction|success|failure
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    author_type: Mapped[str] = mapped_column(String(20), default="user")  # user|system|ai
    related_experiment_id: Mapped[int | None] = mapped_column(ForeignKey("experiments.id"))


class Evidence(Base):
    __tablename__ = "evidence"

    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    file_path: Mapped[str | None] = mapped_column(Text)
    mime_type: Mapped[str | None] = mapped_column(String(120))
    checksum: Mapped[str | None] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(30), default="user")  # user|serial|firmware|system
    include_in_ai_context: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    metadata_json: Mapped[str | None] = mapped_column(Text)
    extracted_text: Mapped[str | None] = mapped_column(Text)
    extraction_status: Mapped[str] = mapped_column(String(20), default="pending")
    extraction_metadata_json: Mapped[str | None] = mapped_column(Text)

    @property
    def extraction_metadata(self) -> dict[str, object]:
        return cast(dict[str, object], json.loads(self.extraction_metadata_json or "{}"))


class SerialSession(Base):
    __tablename__ = "serial_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    port: Mapped[str] = mapped_column(String(200))
    baud_rate: Mapped[int] = mapped_column(Integer)
    device_metadata_json: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|closed|error
    log_file_path: Mapped[str | None] = mapped_column(Text)

    entries: Mapped[list[SerialEntry]] = relationship(back_populates="session", cascade="all, delete-orphan")


class SerialEntry(Base):
    __tablename__ = "serial_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("serial_sessions.id", ondelete="CASCADE"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    direction: Mapped[str] = mapped_column(String(10), default="output")  # input|output|system
    content: Mapped[str] = mapped_column(Text)

    session: Mapped[SerialSession] = relationship(back_populates="entries")


class Diagnosis(Base):
    __tablename__ = "diagnoses"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    symptom_observation_id: Mapped[int | None] = mapped_column(ForeignKey("observations.id"))
    model_provider: Mapped[str] = mapped_column(String(40))
    model_name: Mapped[str] = mapped_column(String(80))
    prompt_version: Mapped[str] = mapped_column(String(20), default="v1")
    input_context_json: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    visual_inspection_json: Mapped[str | None] = mapped_column(Text)
    missing_information_json: Mapped[str | None] = mapped_column(Text)
    warnings_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(20), default="complete")  # complete|rejected|superseded

    hypotheses: Mapped[list[Hypothesis]] = relationship(
        back_populates="diagnosis", cascade="all, delete-orphan", order_by="Hypothesis.rank"
    )


class Hypothesis(Base):
    __tablename__ = "hypotheses"

    id: Mapped[int] = mapped_column(primary_key=True)
    diagnosis_id: Mapped[int] = mapped_column(ForeignKey("diagnoses.id", ondelete="CASCADE"), index=True)
    rank: Mapped[int] = mapped_column(Integer)
    cause: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    grounding_json: Mapped[str | None] = mapped_column(Text)
    supporting_evidence_json: Mapped[str | None] = mapped_column(Text)
    contradicting_evidence_json: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="unconfirmed")  # unconfirmed|testing|confirmed|rejected
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    diagnosis: Mapped[Diagnosis] = relationship(back_populates="hypotheses")


class Experiment(Base):
    __tablename__ = "experiments"
    __table_args__ = (
        Index("uq_active_experiment_per_project", "project_id", unique=True, sqlite_where=text("status IN ('running', 'result_required')")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    action_json: Mapped[str | None] = mapped_column(Text)
    proposal_digest: Mapped[str | None] = mapped_column(String(64))
    project_revision: Mapped[int | None] = mapped_column(Integer)
    diagnosis_id: Mapped[int | None] = mapped_column(ForeignKey("diagnoses.id"))
    hypothesis_id: Mapped[int | None] = mapped_column(ForeignKey("hypotheses.id"))
    title: Mapped[str] = mapped_column(String(300))
    rationale: Mapped[str | None] = mapped_column(Text)
    instructions_json: Mapped[str] = mapped_column(Text)
    allowed_changes_json: Mapped[str] = mapped_column(Text)
    risk_level: Mapped[str] = mapped_column(String(10))
    requires_confirmation: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmation_acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expected_outcomes_json: Mapped[str] = mapped_column(Text)
    before_state_json: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="proposed")  # proposed|running|result_required|completed|cancelled
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    result: Mapped[ExperimentResult | None] = relationship(back_populates="experiment", uselist=False, cascade="all, delete-orphan")


class ExperimentResult(Base):
    __tablename__ = "experiment_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    experiment_id: Mapped[int] = mapped_column(ForeignKey("experiments.id", ondelete="CASCADE"), unique=True)
    outcome: Mapped[str] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    evidence_ids_json: Mapped[str | None] = mapped_column(Text)
    after_state_json: Mapped[str | None] = mapped_column(Text)
    hypothesis_effect: Mapped[str] = mapped_column(String(20))  # supports|contradicts|inconclusive
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    experiment: Mapped[Experiment] = relationship(back_populates="result")


class Checkpoint(Base):
    __tablename__ = "checkpoints"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="known_good")
    snapshot_json: Mapped[str] = mapped_column(Text)
    firmware_archive_path: Mapped[str | None] = mapped_column(Text)
    firmware_hash: Mapped[str | None] = mapped_column(String(64))
    git_commit: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    immutable: Mapped[bool] = mapped_column(Boolean, default=True)


class TimelineEvent(Base):
    __tablename__ = "timeline_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    related_entity_type: Mapped[str | None] = mapped_column(String(40))
    related_entity_id: Mapped[int | None] = mapped_column(Integer)
    metadata_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Report(Base):
    __tablename__ = "reports"

    checksum: Mapped[str | None] = mapped_column(String(64))
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    format: Mapped[str] = mapped_column(String(10))  # markdown|json
    file_path: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), index=True, default="queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    result_json: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(String(60))
    error_message: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class CaptureItem(Base):
    __tablename__ = "capture_items"

    provenance: Mapped[str] = mapped_column(String(40), default="unknown")
    id: Mapped[int] = mapped_column(primary_key=True)
    source_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    normalized_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    file_path: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(30), default="wearable_import")
    status: Mapped[str] = mapped_column(String(20), default="review")
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"))
    observation_id: Mapped[int | None] = mapped_column(ForeignKey("observations.id"))
    experiment_id: Mapped[int | None] = mapped_column(ForeignKey("experiments.id"))
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DiagnosisRequestReceipt(Base):
    __tablename__ = "diagnosis_request_receipts"
    request_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    context_digest: Mapped[str] = mapped_column(String(64))
    diagnosis_id: Mapped[int | None] = mapped_column(ForeignKey("diagnoses.id"))
    # Nullable for older ordinary diagnosis receipts. The ID remains useful
    # even if a historical job is removed; workers validate project ownership.
    reserved_job_id: Mapped[int | None] = mapped_column(Integer)
    dispatch_claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="note")
    author_type: Mapped[str] = mapped_column(String(20), default="user")
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ContextVersion(Base):
    __tablename__ = "context_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    digest: Mapped[str] = mapped_column(String(64))
    snapshot_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    @property
    def snapshot(self) -> dict[str, object]:
        return cast(dict[str, object], json.loads(self.snapshot_json))
