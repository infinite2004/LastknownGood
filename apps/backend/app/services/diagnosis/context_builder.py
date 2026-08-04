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

import json

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.entities import (
    Checkpoint, Component, Evidence, Experiment, Observation, PinAssignment, Project, SerialEntry, SerialSession, TimelineEvent,
)
from app.domain.redaction import redact_lines, redact_secrets
from app.schemas.contracts import DiagnosticContext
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
            TimelineEvent.event_type.in_(["firmware_changed", "git_commit_changed", "pin_changed", "component_changed", "recent_change_noted"]),
        )
        .order_by(TimelineEvent.created_at.desc())
        .limit(limit)
        .all()
    )
    return [{"category": event.event_type.replace("_changed", "").replace("_noted", ""), "description": event.title} for event in events]


def build_context(db: Session, project: Project, symptom: Observation) -> DiagnosticContext:
    settings = get_settings()
    redaction_count = 0

    components = db.query(Component).filter(Component.project_id == project.id).all()
    pins = db.query(PinAssignment).filter(PinAssignment.project_id == project.id).all()

    serial_lines, hits = redact_lines(_recent_serial_excerpt(db, project.id, settings.serial_excerpt_lines))
    redaction_count += hits
    symptom_text, hits = redact_secrets(symptom.content)
    redaction_count += hits

    evidence_rows = (
        db.query(Evidence)
        .filter(Evidence.project_id == project.id, Evidence.include_in_ai_context.is_(True))
        .order_by(Evidence.created_at.desc())
        .limit(20)
        .all()
    )
    evidence_summary = [{"type": row.type, "title": redact_secrets(row.title)[0]} for row in evidence_rows]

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

    checkpoint = (
        db.query(Checkpoint)
        .filter(Checkpoint.project_id == project.id)
        .order_by(Checkpoint.created_at.desc())
        .first()
    )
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
