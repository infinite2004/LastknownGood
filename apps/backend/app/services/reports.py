"""Report assembly and export (Markdown + JSON)."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.artifacts import register_created_file
from app.core.paths import project_dir
from app.db.models.entities import (
    Checkpoint,
    Component,
    Diagnosis,
    Evidence,
    Experiment,
    Observation,
    PinAssignment,
    Project,
    Report,
    TimelineEvent,
)
from app.domain.reporting import build_json_report, build_markdown_report
from app.services.timeline import record_event


def _assemble_payload(db: Session, project: Project) -> dict[str, Any]:
    diagnoses = db.query(Diagnosis).filter(Diagnosis.project_id == project.id).order_by(Diagnosis.created_at).all()
    experiments = db.query(Experiment).filter(Experiment.project_id == project.id).order_by(Experiment.created_at).all()
    checkpoint = db.query(Checkpoint).filter(Checkpoint.project_id == project.id).order_by(Checkpoint.created_at.desc()).first()

    root_cause = None
    for diagnosis in reversed(diagnoses):
        for hypothesis in diagnosis.hypotheses:
            if hypothesis.status == "confirmed":
                root_cause = hypothesis.cause
                break
        if root_cause:
            break

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "project": {
            "name": project.name,
            "description": project.description,
            "status": project.status,
            "workflow_state": project.workflow_state,
            "power_source": project.power_source,
            "active_serial_port": project.active_serial_port,
            "baud_rate": project.baud_rate,
            "firmware_path": project.firmware_path,
        },
        "board": {
            "name": project.board_profile.name,
            "architecture": project.board_profile.architecture,
            "voltage_level": project.board_profile.voltage_level,
        }
        if project.board_profile
        else {},
        "components": [
            {"type": c.type, "manufacturer": c.manufacturer, "model": c.model, "quantity": c.quantity, "voltage": c.voltage}
            for c in db.query(Component).filter(Component.project_id == project.id).all()
        ],
        "pins": [
            {"signal_name": p.signal_name, "board_pin": p.board_pin, "direction": p.direction, "verified": p.verified}
            for p in db.query(PinAssignment).filter(PinAssignment.project_id == project.id).all()
        ],
        "observations": [
            {"created_at": o.created_at.isoformat(), "type": o.type, "content": o.content}
            for o in db.query(Observation).filter(Observation.project_id == project.id).order_by(Observation.created_at).all()
        ],
        "evidence": [
            {
                "id": e.id,
                "type": e.type,
                "title": e.title,
                "file_path": e.file_path,
                "checksum": e.checksum,
                "deleted_at": e.deleted_at.isoformat() if e.deleted_at else None,
            }
            for e in db.query(Evidence).filter(Evidence.project_id == project.id).all()
        ],
        "diagnoses": [
            {
                "created_at": d.created_at.isoformat(),
                "model_provider": d.model_provider,
                "model_name": d.model_name,
                "summary": d.summary,
                "hypotheses": [
                    {
                        "rank": h.rank,
                        "cause": h.cause,
                        "confidence": h.confidence,
                        "status": h.status,
                        "supporting_evidence": json.loads(h.supporting_evidence_json or "[]"),
                        "contradicting_evidence": json.loads(h.contradicting_evidence_json or "[]"),
                    }
                    for h in d.hypotheses
                ],
            }
            for d in diagnoses
        ],
        "experiments": [
            {
                "title": x.title,
                "status": x.status,
                "risk_level": x.risk_level,
                "instructions": json.loads(x.instructions_json or "[]"),
                "result": {
                    "outcome": x.result.outcome,
                    "notes": x.result.notes,
                    "hypothesis_effect": x.result.hypothesis_effect,
                }
                if x.result
                else None,
            }
            for x in experiments
        ],
        "root_cause": root_cause,
        "checkpoint": {
            "name": checkpoint.name,
            "created_at": checkpoint.created_at.isoformat(),
            "firmware_hash": checkpoint.firmware_hash,
            "git_commit": checkpoint.git_commit,
        }
        if checkpoint
        else None,
        "timeline": [
            {"created_at": t.created_at.isoformat(), "event_type": t.event_type, "title": t.title}
            for t in db.query(TimelineEvent).filter(TimelineEvent.project_id == project.id).order_by(TimelineEvent.created_at).all()
        ],
    }


def create_reports(db: Session, project: Project, fmt: str) -> list[Report]:
    payload = _assemble_payload(db, project)
    exports_dir = project_dir(project.id, "exports")
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
    reports: list[Report] = []
    formats = ["markdown", "json"] if fmt == "both" else [fmt]
    for report_format in formats:
        if report_format == "markdown":
            path = exports_dir / f"report-{stamp}.md"
            path.write_text(build_markdown_report(payload), encoding="utf-8")
        else:
            path = exports_dir / f"report-{stamp}.json"
            path.write_text(build_json_report(payload), encoding="utf-8")
        register_created_file(db, path)
        report = Report(
            project_id=project.id, format=report_format, file_path=str(path), checksum=hashlib.sha256(path.read_bytes()).hexdigest()
        )
        db.add(report)
        reports.append(report)
    db.flush()
    record_event(db, project.id, "report_exported", f"Report exported ({', '.join(formats)})")
    return reports
