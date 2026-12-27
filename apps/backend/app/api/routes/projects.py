"""API routes, /api/v1. Routers are grouped per concern and mounted in main."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models.entities import (
    Checkpoint,
    Component,
    Diagnosis,
    Evidence,
    Experiment,
    Observation,
    PinAssignment,
    Project,
    TimelineEvent,
)
from app.db.session import get_db
from app.schemas.contracts import (
    ComponentOut,
    ObservationOut,
    PinOut,
    ProjectCreate,
    ProjectOut,
    ProjectStateOut,
    ProjectUpdate,
    TimelineEventOut,
)
from app.services import checkpoints as checkpoint_service
from app.services import experiments as experiment_service
from app.services import projects as project_service
from app.services.diagnosis.provenance import build_diagnosis_provenance
from app.services.diagnosis.service import serialize_diagnosis, serialize_experiment
from app.services.firmware.git_tracker import get_git_state
from app.services.firmware.watcher import get_watch_manager
from app.services.serial.manager import get_serial_manager
from app.services.timeline import list_events, record_event

projects_router = APIRouter(prefix="/projects", tags=["projects"])


@projects_router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db, scope="function")) -> list[Project]:
    return db.query(Project).filter(Project.archived_at.is_(None)).order_by(Project.updated_at.desc()).all()


@projects_router.post("", response_model=ProjectOut, status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db, scope="function")) -> Project:
    return project_service.create_project(db, payload)


@projects_router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db, scope="function")) -> Project:
    return project_service.get_project_or_404(db, project_id)


@projects_router.patch("/{project_id}", response_model=ProjectOut)
def update_project(project_id: int, payload: ProjectUpdate, db: Session = Depends(get_db, scope="function")) -> Project:
    project = project_service.get_project_or_404(db, project_id)
    if get_serial_manager().status(project_id).state in {"connected", "connecting", "reconnecting"} and any(
        field in payload.model_fields_set and getattr(payload, field) != getattr(project, field)
        for field in ("active_serial_port", "baud_rate")
    ):
        raise HTTPException(status_code=409, detail="Disconnect serial before changing its saved configuration.")
    updated = project_service.update_project(db, project, payload)
    if "firmware_path" in payload.model_fields_set:
        get_watch_manager().unwatch(project_id)
    if payload.firmware_path:
        get_watch_manager().watch(project_id, payload.firmware_path)
        record_event(db, project_id, "firmware_folder_selected", f"Firmware folder selected: {payload.firmware_path}")
    return updated


@projects_router.delete("/{project_id}", status_code=204)
def archive_project(project_id: int, db: Session = Depends(get_db, scope="function")) -> None:
    project = project_service.get_project_or_404(db, project_id)
    project_service.archive_project(db, project)


@projects_router.get("/{project_id}/timeline", response_model=list[TimelineEventOut])
def project_timeline(project_id: int, db: Session = Depends(get_db, scope="function")) -> list[TimelineEvent]:
    project_service.get_project_or_404(db, project_id)
    return list_events(db, project_id)


@projects_router.get("/{project_id}/state", response_model=ProjectStateOut)
def project_state(project_id: int, db: Session = Depends(get_db, scope="function")) -> ProjectStateOut:
    project = project_service.get_project_or_404(db, project_id)
    components = db.query(Component).filter(Component.project_id == project_id).all()
    pins = db.query(PinAssignment).filter(PinAssignment.project_id == project_id).order_by(PinAssignment.signal_name).all()
    latest_symptom = (
        db.query(Observation)
        .filter(Observation.project_id == project_id, Observation.type == "symptom")
        .order_by(Observation.created_at.desc())
        .first()
    )
    active = experiment_service.get_active_experiment(db, project_id)
    proposed = (
        db.query(Experiment)
        .filter(Experiment.project_id == project_id, Experiment.status == "proposed")
        .order_by(Experiment.created_at.desc())
        .first()
    )
    latest_finished = (
        db.query(Experiment)
        .filter(Experiment.project_id == project_id, Experiment.status.in_(["completed", "cancelled"]))
        .order_by(func.coalesce(Experiment.completed_at, Experiment.cancelled_at).desc(), Experiment.id.desc())
        .first()
    )
    latest_diagnosis = (
        db.query(Diagnosis)
        .filter(Diagnosis.project_id == project_id, Diagnosis.status == "complete")
        .order_by(Diagnosis.created_at.desc())
        .first()
    )
    last_checkpoint = db.query(Checkpoint).filter(Checkpoint.project_id == project_id).order_by(Checkpoint.created_at.desc()).first()

    # A running experiment takes precedence over a merely proposed one. Bound to
    # a single name so the None check happens exactly once — the previous
    # `(active or proposed)` repeated four times could not be narrowed, and read
    # as though the three occurrences might disagree.
    current_experiment = active or proposed
    proposed_experiment_id = (
        current_experiment.id
        if current_experiment is not None and latest_diagnosis is not None and current_experiment.diagnosis_id == latest_diagnosis.id
        else None
    )

    diagnosis = (
        serialize_diagnosis(latest_diagnosis, proposed_experiment_id=proposed_experiment_id) if latest_diagnosis is not None else None
    )
    return ProjectStateOut(
        project=ProjectOut.model_validate(project),
        components=[ComponentOut.model_validate(c) for c in components],
        pins=[PinOut.model_validate(p) for p in pins],
        evidence_count=db.query(Evidence).filter(Evidence.deleted_at.is_(None)).filter(Evidence.project_id == project_id).count(),
        latest_symptom=ObservationOut.model_validate(latest_symptom) if latest_symptom else None,
        active_experiment=serialize_experiment(current_experiment) if current_experiment is not None else None,
        latest_finished_experiment=serialize_experiment(latest_finished) if latest_finished is not None else None,
        latest_diagnosis=diagnosis,
        diagnosis_provenance=(
            build_diagnosis_provenance(db, project, latest_diagnosis, diagnosis)
            if latest_diagnosis is not None and diagnosis is not None
            else None
        ),
        last_checkpoint=checkpoint_service.serialize_checkpoint(last_checkpoint) if last_checkpoint else None,
        git=get_git_state(project.git_repository_path or project.firmware_path),
        serial_connected=get_serial_manager().is_connected(project_id),
        allowed_workflow_events=project_service.allowed_events_for(project),
    )
