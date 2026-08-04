"""Builds the structured DiagnosticContext sent to providers.

Privacy rules enforced here:
- Only excerpts, never entire repositories or full logs.
- Evidence flagged include_in_ai_context=False is excluded.
- Every string is passed through the secret redactor; the redaction count is
  surfaced to the UI so the user can see what happened.
- The full context is persisted with the diagnosis so the user can inspect
  exactly what was sent.
"""

from __future__ import annotations

import hashlib
import json

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.entities import (
    Checkpoint,
    Component,
    Evidence,
    Experiment,
    Observation,
    PinAssignment,
    Project,
    SerialEntry,
    SerialSession,
    TimelineEvent,
)
from app.domain.redaction import redact_lines, redact_secrets
from app.schemas.contracts import DiagnosisContextPreview, DiagnosticContext, EvidencePreviewItem
from app.services.firmware.git_tracker import get_git_state


def _recent_serial_excerpt(db: Session, project_id: int, limit: int) -> list[str]:
    rows = (
        db.query(SerialEntry)
        .join(SerialSession, SerialEntry.session_id == SerialSession.id)
        .filter(SerialSession.project_id == project_id)
        .order_by(SerialEntry.id.desc())
        .limit(limit)
        .all()
    )
    return [row.content for row in reversed(rows)]


def _recent_changes(db: Session, project_id: int, limit: int = 10) -> list[dict[str, str]]:
    events = (
        db.query(TimelineEvent)
        .filter(
            TimelineEvent.project_id == project_id,
            TimelineEvent.event_type.in_(
                ["firmware_changed", "git_commit_changed", "pin_changed", "component_changed", "recent_change_noted"]
            ),
        )
        .order_by(TimelineEvent.created_at.desc())
        .limit(limit)
        .all()
    )
    return [{"category": event.event_type.replace("_changed", "").replace("_noted", ""), "description": event.title} for event in events]


def build_context(
    db: Session,
    project: Project,
    symptom: Observation,
    *,
    included_evidence_ids: list[int] | None = None,
    include_serial: bool = True,
) -> DiagnosticContext:
    settings = get_settings()
    redaction_count = 0

    components = db.query(Component).filter(Component.project_id == project.id).all()
    pins = db.query(PinAssignment).filter(PinAssignment.project_id == project.id).all()

    raw_serial = _recent_serial_excerpt(db, project.id, settings.serial_excerpt_lines) if include_serial else []
    serial_lines, hits = redact_lines(raw_serial)
    redaction_count += hits
    symptom_text, hits = redact_secrets(symptom.content)
    redaction_count += hits

    evidence_query = db.query(Evidence).filter(Evidence.project_id == project.id, Evidence.include_in_ai_context.is_(True))
    if included_evidence_ids is not None:
        evidence_query = evidence_query.filter(Evidence.id.in_(set(included_evidence_ids)))
    evidence_rows = evidence_query.order_by(Evidence.created_at.desc()).limit(20).all()
    evidence_summary = []
    for row in evidence_rows:
        title, hits = redact_secrets(row.title)
        redaction_count += hits
        content = row.extracted_text
        if content:
            content, hits = redact_secrets(content)
            redaction_count += hits
        metadata = row.extraction_metadata
        evidence_summary.append(
            {
                "id": row.id,
                "type": row.type,
                "title": title,
                "mime_type": row.mime_type,
                "extraction_status": row.extraction_status,
                "truncated": bool(metadata.get("truncated", False)),
                "content": content,
            }
        )

    previous = (
        db.query(Experiment)
        .filter(Experiment.project_id == project.id, Experiment.status.in_(["completed", "cancelled"]))
        .order_by(Experiment.created_at.desc())
        .limit(10)
        .all()
    )
    previous_experiments = []
    for experiment in previous:
        entry: dict[str, object] = {"title": experiment.title, "status": experiment.status, "risk": experiment.risk_level}
        if experiment.result is not None:
            entry["outcome"] = experiment.result.outcome
            entry["hypothesis_effect"] = experiment.result.hypothesis_effect
        previous_experiments.append(entry)

    checkpoint = db.query(Checkpoint).filter(Checkpoint.project_id == project.id).order_by(Checkpoint.created_at.desc()).first()
    last_known_good = None
    if checkpoint is not None:
        snapshot = json.loads(checkpoint.snapshot_json)
        last_known_good = {
            "name": checkpoint.name,
            "created_at": checkpoint.created_at.isoformat(),
            "pins": snapshot.get("pins", []),
            "git_commit": checkpoint.git_commit,
        }

    git_state = get_git_state(project.git_repository_path or project.firmware_path)

    recent = _recent_changes(db, project.id)
    for change in recent:
        change["description"], hits = redact_secrets(change["description"])
        redaction_count += hits

    return DiagnosticContext(
        project={
            "name": project.name,
            "status": project.status,
            "board": project.board_profile.name if project.board_profile else None,
            "board_voltage": project.board_profile.voltage_level if project.board_profile else None,
            "power_source": project.power_source,
            "baud_rate": project.baud_rate,
            "components": [{"type": c.type, "model": c.model, "quantity": c.quantity, "voltage": c.voltage} for c in components],
            "git": {"branch": git_state["branch"], "commit": git_state["commit_short"], "dirty": git_state["dirty"]} if git_state else None,
        },
        symptom=symptom_text,
        pin_assignments={pin.signal_name.lower(): pin.board_pin for pin in pins},
        recent_changes=recent,
        serial_excerpt=serial_lines,
        evidence_summary=evidence_summary,
        previous_experiments=previous_experiments,
        last_known_good=last_known_good,
        redactions_applied=redaction_count,
    )


def build_context_preview(
    db: Session,
    project: Project,
    symptom: Observation,
    *,
    included_evidence_ids: list[int] | None = None,
    include_serial: bool = True,
) -> DiagnosisContextPreview:
    settings = get_settings()
    context = build_context(
        db,
        project,
        symptom,
        included_evidence_ids=included_evidence_ids,
        include_serial=include_serial,
    )
    selected = set(included_evidence_ids) if included_evidence_ids is not None else None
    rows = db.query(Evidence).filter(Evidence.project_id == project.id).order_by(Evidence.created_at.desc()).all()
    included: list[EvidencePreviewItem] = []
    excluded: list[EvidencePreviewItem] = []
    context_ids = {int(item["id"]) for item in context.evidence_summary}
    for row in rows:
        metadata = row.extraction_metadata
        reason: str | None
        if not row.include_in_ai_context:
            reason = "Excluded in the evidence settings."
        elif selected is not None and row.id not in selected:
            reason = "Removed from this diagnosis request."
        elif row.id not in context_ids:
            reason = "Excluded by the 20-item outbound evidence limit."
        else:
            reason = "Only metadata is included; image bytes are not sent." if row.extraction_status == "metadata_only" else None
        item = EvidencePreviewItem(
            id=row.id,
            title=row.title,
            mime_type=row.mime_type,
            extraction_status=row.extraction_status,
            included=row.id in context_ids,
            reason=reason,
            truncated=bool(metadata.get("truncated", False)),
        )
        (included if item.included else excluded).append(item)

    canonical = context.model_dump_json(exclude_none=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    characters = len(canonical)
    cloud = settings.ai_provider == "anthropic"
    return DiagnosisContextPreview(
        mode="anthropic_cloud" if cloud else "offline_demo",
        provider="anthropic" if cloud else "mock",
        model=settings.ai_model if cloud else "mock-diagnosis-1",
        transmission_required=cloud,
        context=context,
        included_evidence=included,
        excluded_evidence=excluded,
        include_serial=include_serial,
        serial_line_count=len(context.serial_excerpt),
        redactions_applied=context.redactions_applied,
        estimated_characters=characters,
        estimated_tokens=(characters + 3) // 4,
        context_limit_characters=settings.provider_context_max_characters,
        within_context_budget=not cloud or characters <= settings.provider_context_max_characters,
        preview_digest=digest,
    )
