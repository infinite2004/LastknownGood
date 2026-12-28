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
from pathlib import Path
from typing import Any, Literal, cast

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApplicationError
from app.core.paths import project_dir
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
from app.domain.redaction import is_within_directory, redact_lines, redact_secrets
from app.schemas.contracts import DiagnosisContextPreview, DiagnosticContext, DiagnosticImage, EvidencePreviewItem
from app.services.firmware.git_tracker import get_git_state
from app.services.preferences import diagnosis_mode

MAX_DIAGNOSTIC_IMAGES = 4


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

    evidence_query = (
        db.query(Evidence)
        .filter(Evidence.deleted_at.is_(None))
        .filter(Evidence.project_id == project.id, Evidence.include_in_ai_context.is_(True))
        .filter((Evidence.file_path.is_(None)) | (Evidence.extraction_status.in_(["complete", "truncated", "metadata_only"])))
    )
    if included_evidence_ids is not None:
        eligible = {
            row[0] for row in db.query(Evidence.id).filter(Evidence.deleted_at.is_(None)).filter(Evidence.project_id == project.id).all()
        }
        if not set(included_evidence_ids).issubset(eligible):
            raise ApplicationError(status_code=422, detail="Diagnosis evidence must belong to this project.")
        evidence_query = evidence_query.filter(Evidence.id.in_(set(included_evidence_ids)))
    evidence_rows = evidence_query.order_by(Evidence.created_at.desc()).limit(20).all()
    evidence_summary = []
    image_attachments: list[DiagnosticImage] = []
    image_bytes = 0
    for row in evidence_rows:
        title, hits = redact_secrets(row.title)
        redaction_count += hits
        content = row.extracted_text
        if content:
            content, hits = redact_secrets(content)
            redaction_count += hits
        metadata = row.extraction_metadata
        image_attached = False
        image_reason: str | None = None
        if row.mime_type in {"image/jpeg", "image/png", "image/gif"} and row.file_path and row.checksum:
            path = Path(row.file_path)
            evidence_dir = project_dir(project.id, "evidence")
            if not is_within_directory(str(evidence_dir), str(path)):
                image_reason = "The local image path failed the project-boundary check."
            else:
                try:
                    data = path.read_bytes()
                except OSError:
                    image_reason = "The local image file could not be read."
                else:
                    checksum = hashlib.sha256(data).hexdigest()
                    if checksum != row.checksum:
                        image_reason = "The local image changed after upload and was not attached."
                    elif len(image_attachments) >= MAX_DIAGNOSTIC_IMAGES:
                        image_reason = f"Excluded by the {MAX_DIAGNOSTIC_IMAGES}-image diagnosis limit."
                    elif image_bytes + len(data) > settings.max_evidence_bytes:
                        image_reason = "Excluded by the combined diagnosis image-size limit."
                    else:
                        image_attachments.append(
                            DiagnosticImage(
                                evidence_id=row.id,
                                title=title,
                                mime_type=cast(Literal["image/jpeg", "image/png", "image/gif"], row.mime_type),
                                checksum=checksum,
                                data=data,
                            )
                        )
                        image_bytes += len(data)
                        image_attached = True
        capture_origin: dict[str, object] = {}
        if row.source in {"capture_import", "wearable_import"}:
            claim = metadata.get("capture_origin_claim")
            allowed = ("manual_import", "phone_transfer", "desktop_camera", "claimed_wearable", "unknown")
            capture_origin = {
                "capture_origin_claim": claim if isinstance(claim, str) and claim in allowed else "unknown",
                "capture_origin_authenticated": False,
            }
        evidence_summary.append(
            {
                **capture_origin,
                "id": row.id,
                "type": row.type,
                "title": title,
                "mime_type": row.mime_type,
                "extraction_status": row.extraction_status,
                "truncated": bool(metadata.get("truncated", False)),
                "content": content,
                "image_attached": image_attached,
                "image_bytes": len(data) if image_attached else 0,
                "image_checksum": row.checksum if image_attached else None,
                "image_reason": image_reason,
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
        entry: dict[str, object] = {
            "id": experiment.id,
            "title": experiment.title,
            "status": experiment.status,
            "risk": experiment.risk_level,
            "action": json.loads(experiment.action_json) if experiment.action_json else None,
        }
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

    context = DiagnosticContext(
        project={
            "name": project.name,
            "revision": project.revision,
            "action_contract_version": 1,
            "action_targets": {
                "pins": [{"id": p.id, "signal": p.signal_name} for p in pins],
                "components": [{"id": c.id, "type": c.type} for c in components],
            },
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

    # Project labels, previous results, checkpoint fields and dictionary keys
    # are user-authored too; excerpt-only redaction is insufficient.
    def redact_value(value: Any) -> Any:
        nonlocal redaction_count
        if isinstance(value, str):
            cleaned, count = redact_secrets(value)
            redaction_count += count
            return cleaned
        if isinstance(value, list):
            return [redact_value(item) for item in value]
        if isinstance(value, dict):
            return {redact_value(key): redact_value(item) for key, item in value.items()}
        return value

    context = DiagnosticContext.model_validate(redact_value(context.model_dump()))
    context.redactions_applied = redaction_count
    context.image_attachments = image_attachments
    return context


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
    rows = (
        db.query(Evidence)
        .filter(Evidence.deleted_at.is_(None))
        .filter(Evidence.project_id == project.id)
        .order_by(Evidence.created_at.desc())
        .all()
    )
    included: list[EvidencePreviewItem] = []
    excluded: list[EvidencePreviewItem] = []
    context_ids = {int(item["id"]) for item in context.evidence_summary}
    for row in rows:
        metadata = row.extraction_metadata
        reason: str | None
        if not row.include_in_ai_context:
            reason = "Excluded in the evidence settings."
        elif row.file_path and row.extraction_status not in {"complete", "truncated", "metadata_only"}:
            reason = "Evidence processing has not completed successfully."
        elif selected is not None and row.id not in selected:
            reason = "Removed from this diagnosis request."
        elif row.id not in context_ids:
            reason = "Excluded by the 20-item outbound evidence limit."
        else:
            summary = next((item for item in context.evidence_summary if int(item["id"]) == row.id), None)
            if row.extraction_status == "metadata_only" and summary and summary.get("image_attached"):
                reason = (
                    "Image pixels will be sent to the selected AI provider."
                    if settings.ai_provider != "mock"
                    else "Saved locally; Offline Demo cannot inspect image pixels."
                )
            elif row.extraction_status == "metadata_only":
                reason = (summary.get("image_reason") if summary else None) or "Image pixels are not attached."
            else:
                reason = None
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

    image_manifest = [
        {
            "evidence_id": image.evidence_id,
            "title": image.title,
            "mime_type": image.mime_type,
            "checksum": image.checksum,
            "bytes": len(image.data),
        }
        for image in context.image_attachments
    ]
    canonical = context.model_dump_json(exclude_none=False)
    approval_payload = json.dumps(
        {
            "context": json.loads(canonical),
            "images": image_manifest,
            "provider": settings.ai_provider,
            "model": settings.active_ai_model,
            "project_revision": project.revision,
            "include_serial": include_serial,
            "timeout": settings.provider_timeout_seconds,
            "max_retries": settings.provider_max_retries,
            "context_limit": settings.provider_context_max_characters,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(approval_payload.encode("utf-8")).hexdigest()
    characters = len(canonical)
    cloud = settings.ai_provider != "mock"
    mode = diagnosis_mode(settings)
    return DiagnosisContextPreview(
        mode=mode,
        provider=settings.ai_provider,
        model=settings.active_ai_model,
        transmission_required=cloud,
        context=context,
        included_evidence=included,
        excluded_evidence=excluded,
        include_serial=include_serial,
        serial_line_count=len(context.serial_excerpt),
        image_count=len(context.image_attachments),
        image_bytes=sum(len(image.data) for image in context.image_attachments),
        redactions_applied=context.redactions_applied,
        estimated_characters=characters,
        estimated_tokens=(characters + 3) // 4,
        context_limit_characters=settings.provider_context_max_characters,
        within_context_budget=not cloud or characters <= settings.provider_context_max_characters,
        preview_digest=digest,
    )
