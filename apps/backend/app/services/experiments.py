"""Controlled experiment workflow.

Enforces: one active test per project; a result is required before completion;
caution tests need explicit acknowledgement; completed/cancelled experiments
are immutable; before/after state snapshots bracket every run.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.db.models.entities import Component, Experiment, ExperimentResult, Hypothesis, Observation, PinAssignment, Project
from app.domain.hashing import hash_firmware_tree
from app.domain.safety import validate_test
from app.domain.workflow import WorkflowEvent
from app.schemas.actions import DiagnosticAction
from app.schemas.contracts import ExperimentCompleteRequest
from app.services.diagnosis.actions import compile_action
from app.services.firmware.git_tracker import get_git_state
from app.services.projects import apply_workflow_event
from app.services.timeline import record_event

ACTIVE_STATUSES = ("running", "result_required")


def _state_snapshot(db: Session, project: Project) -> dict[str, Any]:
    pins = db.query(PinAssignment).filter(PinAssignment.project_id == project.id).all()
    components = db.query(Component).filter(Component.project_id == project.id).all()
    git = get_git_state(project.git_repository_path or project.firmware_path)
    return {
        "captured_at": datetime.now(UTC).isoformat(),
        "status": project.status,
        "power_source": project.power_source,
        "serial": {"port": project.active_serial_port, "baud_rate": project.baud_rate},
        "pins": [
            {"signal_name": p.signal_name, "board_pin": p.board_pin, "direction": p.direction, "voltage": p.voltage, "verified": p.verified}
            for p in pins
        ],
        "components": [{"model": c.model, "type": c.type, "quantity": c.quantity, "voltage": c.voltage} for c in components],
        "firmware_hashes": hash_firmware_tree(project.firmware_path) if project.firmware_path else {},
        "git": {"commit": git["commit"], "branch": git["branch"], "dirty": git["dirty"]} if git else None,
    }


def get_active_experiment(db: Session, project_id: int) -> Experiment | None:
    return db.query(Experiment).filter(Experiment.project_id == project_id, Experiment.status.in_(ACTIVE_STATUSES)).first()


def _get_experiment_or_404(db: Session, experiment_id: int) -> Experiment:
    experiment = db.get(Experiment, experiment_id)
    if experiment is None:
        raise ApplicationError(status_code=404, detail=f"Experiment {experiment_id} not found.")
    return experiment


def _guard_mutable(experiment: Experiment) -> None:
    if experiment.status in ("completed", "cancelled"):
        raise ApplicationError(
            status_code=409, detail="This test is finished and immutable. Corrections should be recorded as new observations."
        )


def start_experiment(db: Session, experiment_id: int, *, confirm_caution: bool) -> Experiment:
    experiment = _get_experiment_or_404(db, experiment_id)
    _guard_mutable(experiment)
    if experiment.status != "proposed":
        raise ApplicationError(status_code=409, detail=f"Test is '{experiment.status}', not 'proposed'.")
    project = db.get(Project, experiment.project_id)
    assert project is not None
    if experiment.project_revision != project.revision:
        raise ApplicationError(status_code=409, detail="This proposal is obsolete. Review the project and run diagnosis again.")
    if experiment.proposal_digest != proposal_digest(db, project):
        raise ApplicationError(status_code=409, detail="Hardware or firmware changed. Run diagnosis again before starting this test.")
    if not experiment.action_json:
        raise ApplicationError(status_code=409, detail="This historical proposal has no typed authorization. Request a new diagnosis.")
    decision = compile_action(db, project, DiagnosticAction.model_validate_json(experiment.action_json))
    if decision.test is None:
        raise ApplicationError(status_code=409, detail="This action needs clarification before a test can start.")
    plan = decision.test
    experiment.title = plan.title
    experiment.instructions_json = json.dumps(plan.instructions)
    experiment.allowed_changes_json = json.dumps(plan.allowed_changes)
    experiment.expected_outcomes_json = json.dumps([item.model_dump() for item in plan.expected_outcomes])
    experiment.risk_level = plan.risk
    verdict = validate_test(plan.model_dump(), board_voltage=project.board_profile.voltage_level if project.board_profile else None)
    if not verdict.allowed:
        raise ApplicationError(status_code=422, detail="This test no longer passes safety validation: " + "; ".join(verdict.reasons))
    experiment.requires_confirmation = verdict.requires_confirmation
    active = get_active_experiment(db, project.id)
    if active is not None:
        raise ApplicationError(
            status_code=409,
            detail=f"Another test ('{active.title}') is already active. Record its result or cancel it before starting a new one.",
        )
    if experiment.requires_confirmation and not confirm_caution:
        raise ApplicationError(
            status_code=428,
            detail="This is a caution-level test. Confirm that you have read the power-off instructions before starting.",
        )
    claimed = db.scalar(
        update(Experiment)
        .where(Experiment.id == experiment.id, Experiment.status == "proposed")
        .values(status="running")
        .returning(Experiment.id)
        .execution_options(synchronize_session=False)
    )
    if claimed is None:
        raise ApplicationError(status_code=409, detail="This proposal was already started or invalidated. Refresh the workspace.")
    apply_workflow_event(db, project, WorkflowEvent.TEST_STARTED)
    project.status = "testing"
    experiment.before_state_json = json.dumps(_state_snapshot(db, project))
    experiment.started_at = datetime.now(UTC)
    experiment.status = "running"
    if experiment.requires_confirmation:
        experiment.confirmation_acknowledged_at = experiment.started_at
    if experiment.hypothesis_id:
        hypothesis = db.get(Hypothesis, experiment.hypothesis_id)
        if hypothesis is not None and hypothesis.status == "unconfirmed":
            hypothesis.status = "testing"
    db.add(experiment)
    record_event(
        db,
        project.id,
        "test_started",
        f"Test started: {experiment.title}",
        related_entity_type="experiment",
        related_entity_id=experiment.id,
        metadata={"risk": experiment.risk_level, "confirmed": confirm_caution},
    )
    return experiment


def complete_experiment(db: Session, experiment_id: int, payload: ExperimentCompleteRequest) -> Experiment:
    experiment = _get_experiment_or_404(db, experiment_id)
    _guard_mutable(experiment)
    if experiment.status != "running":
        raise ApplicationError(status_code=409, detail=f"Cannot record a result: test is '{experiment.status}', not 'running'.")
    project = db.get(Project, experiment.project_id)
    assert project is not None

    from app.db.models.entities import Evidence

    found = (
        db.query(Evidence.id)
        .filter(Evidence.deleted_at.is_(None))
        .filter(Evidence.project_id == project.id, Evidence.id.in_(payload.evidence_ids))
        .all()
    )
    if {row[0] for row in found} != set(payload.evidence_ids):
        raise ApplicationError(status_code=422, detail="Result evidence must belong to this project.")
    apply_workflow_event(db, project, WorkflowEvent.RESULT_RECORDED)
    result = ExperimentResult(
        experiment_id=experiment.id,
        outcome=payload.outcome,
        notes=payload.notes,
        evidence_ids_json=json.dumps(payload.evidence_ids),
        after_state_json=json.dumps(_state_snapshot(db, project)),
        hypothesis_effect=payload.hypothesis_effect,
    )
    db.add(result)
    db.add(
        Observation(project_id=project.id, type="result", content=payload.outcome, author_type="user", related_experiment_id=experiment.id)
    )
    record_event(
        db,
        project.id,
        "result_recorded",
        f"Result recorded: {payload.outcome[:120]}",
        related_entity_type="experiment",
        related_entity_id=experiment.id,
    )

    if experiment.hypothesis_id:
        hypothesis = db.get(Hypothesis, experiment.hypothesis_id)
        if hypothesis is not None:
            if payload.hypothesis_effect == "supports":
                hypothesis.status = "confirmed"
                hypothesis.confidence = min(1.0, round(hypothesis.confidence + 0.15, 2))
                record_event(
                    db,
                    project.id,
                    "hypothesis_confirmed",
                    f"Hypothesis supported: {hypothesis.cause}",
                    related_entity_type="hypothesis",
                    related_entity_id=hypothesis.id,
                )
            elif payload.hypothesis_effect == "contradicts":
                hypothesis.status = "rejected"
                hypothesis.confidence = max(0.0, round(hypothesis.confidence - 0.25, 2))
                record_event(
                    db,
                    project.id,
                    "hypothesis_rejected",
                    f"Hypothesis contradicted: {hypothesis.cause}",
                    related_entity_type="hypothesis",
                    related_entity_id=hypothesis.id,
                )
            else:
                hypothesis.status = "unconfirmed"
            db.add(hypothesis)

    apply_workflow_event(db, project, WorkflowEvent.TEST_COMPLETED)
    experiment.status = "completed"
    experiment.completed_at = datetime.now(UTC)
    project.status = "broken" if payload.hypothesis_effect != "supports" else project.status
    if project.status == "testing":
        project.status = "broken"
    db.add(experiment)
    record_event(
        db,
        project.id,
        "test_completed",
        f"Test completed: {experiment.title}",
        related_entity_type="experiment",
        related_entity_id=experiment.id,
    )
    return experiment


def cancel_experiment(db: Session, experiment_id: int, *, reason: str | None = None) -> Experiment:
    experiment = _get_experiment_or_404(db, experiment_id)
    _guard_mutable(experiment)
    project = db.get(Project, experiment.project_id)
    assert project is not None
    if experiment.status in ("running", "result_required"):
        apply_workflow_event(db, project, WorkflowEvent.TEST_CANCELLED)
        if project.status == "testing":
            project.status = "broken"
    elif experiment.status == "proposed":
        # Only transition the workflow if this is the currently proposed test.
        if project.workflow_state == "test_proposed":
            apply_workflow_event(db, project, WorkflowEvent.TEST_CANCELLED)
    experiment.status = "cancelled"
    experiment.cancelled_at = datetime.now(UTC)
    db.add(experiment)
    record_event(
        db,
        project.id,
        "test_cancelled",
        f"Test cancelled: {experiment.title}",
        description=reason,
        related_entity_type="experiment",
        related_entity_id=experiment.id,
    )
    return experiment


def proposal_digest(db: Session, project: Project) -> str:
    snapshot = _state_snapshot(db, project)
    snapshot.pop("captured_at")
    snapshot.pop("status")
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
