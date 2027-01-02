"""Project CRUD and workflow-state management."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.db.models.entities import BoardProfile, Experiment, Project
from app.domain.workflow import WorkflowError, WorkflowEvent, WorkflowState, allowed_events, transition
from app.schemas.contracts import ProjectCreate, ProjectUpdate
from app.services.timeline import record_event


def get_project_or_404(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None or project.archived_at is not None:
        raise ApplicationError(status_code=404, detail=f"Project {project_id} not found.")
    return project


def apply_workflow_event(db: Session, project: Project, event: WorkflowEvent) -> None:
    """Advance the persisted workflow state or raise 409 with the reason."""
    try:
        project.workflow_state = transition(WorkflowState(project.workflow_state), event).value
    except WorkflowError as error:
        raise ApplicationError(status_code=409, detail=str(error)) from error
    db.add(project)


def create_project(db: Session, payload: ProjectCreate) -> Project:
    data = payload.model_dump()
    for field in ("firmware_path", "git_repository_path"):
        if data[field] is not None:
            data[field] = validate_project_directory(str(data[field]), label=field.replace("_", " "))
    validate_board(db, data.get("board_profile_id"))
    project = Project(**data, status="setup", workflow_state=WorkflowState.PROJECT_READY.value)
    db.add(project)
    db.flush()
    record_event(db, project.id, "project_created", f"Project '{project.name}' created")
    return project


def require_expected_revision(project: Project, expected_revision: int | None) -> None:
    if expected_revision is not None and expected_revision != project.revision:
        raise ApplicationError(status_code=409, detail="Project context changed. Load the latest saved context before editing.")


def update_project(db: Session, project: Project, payload: ProjectUpdate) -> Project:
    require_expected_revision(project, payload.expected_revision)
    data = payload.model_dump(exclude_unset=True, exclude={"expected_revision"})
    for field in ("firmware_path", "git_repository_path"):
        if field in data and data[field] is not None:
            data[field] = validate_project_directory(str(data[field]), label=field.replace("_", " "))
    if "name" in data and (data["name"] is None or not str(data["name"]).strip()):
        raise ApplicationError(status_code=422, detail="A project name is required.")
    if "board_profile_id" in data:
        validate_board(db, data["board_profile_id"])
    changed = any(getattr(project, field) != value for field, value in data.items() if field != "status")
    if changed:
        revise_project(db, project, "Project configuration updated")
    new_status = data.pop("status", None)
    for field, value in data.items():
        setattr(project, field, value)
    if new_status is not None and new_status != project.status:
        _apply_status_change(db, project, new_status)
    db.add(project)
    db.flush()
    return project


def validate_project_directory(value: str, *, label: str) -> str:
    candidate = Path(value).expanduser()
    if candidate.is_symlink():
        raise ApplicationError(status_code=422, detail=f"The selected {label} cannot be a symbolic link.")
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as error:
        raise ApplicationError(status_code=422, detail=f"The selected {label} does not exist or is unavailable.") from error
    if not resolved.is_dir():
        raise ApplicationError(status_code=422, detail=f"The selected {label} must be a directory.")
    if resolved == Path(resolved.anchor) or resolved == Path.home().resolve():
        raise ApplicationError(status_code=422, detail=f"Choose a more specific {label}; a whole disk or home folder is too broad.")
    if not os.access(resolved, os.R_OK | os.X_OK):
        raise ApplicationError(status_code=422, detail=f"The selected {label} is not readable with the current permissions.")
    return str(resolved)


def _apply_status_change(db: Session, project: Project, new_status: str) -> None:
    if new_status == "working":
        active = (
            db.query(Experiment).filter(Experiment.project_id == project.id, Experiment.status.in_(["running", "result_required"])).first()
        )
        if active is not None:
            raise ApplicationError(
                status_code=409,
                detail="Finish or cancel the active test before marking the project working.",
            )
        apply_workflow_event(db, project, WorkflowEvent.MARKED_WORKING)
        record_event(db, project.id, "project_marked_working", "Project marked Working")
    elif new_status == "broken":
        apply_workflow_event(db, project, WorkflowEvent.MARKED_BROKEN)
        record_event(db, project.id, "project_marked_broken", "Project marked Broken")
    project.status = new_status


def archive_project(db: Session, project: Project) -> None:
    project.archived_at = datetime.now(UTC)
    project.status = "archived"
    db.add(project)


def allowed_events_for(project: Project) -> list[str]:
    return [event.value for event in allowed_events(WorkflowState(project.workflow_state))]


def validate_board(db: Session, board_id: int | None) -> None:
    if board_id is not None and db.get(BoardProfile, board_id) is None:
        raise ApplicationError(status_code=422, detail="Choose an existing board profile.")


def revise_project(db: Session, project: Project, reason: str) -> None:
    """Mutate revision, obsolete proposals, and history in the caller's transaction.

    Active tests retain their before-state and result requirements; configuration
    changes during them are captured by the after-state rather than hidden.
    """
    project.revision = (project.revision or 1) + 1
    proposals = db.query(Experiment).filter(Experiment.project_id == project.id, Experiment.status == "proposed").all()
    for proposal in proposals:
        proposal.status = "cancelled"
        proposal.cancelled_at = datetime.now(UTC)
    if project.workflow_state in {"test_proposed", "working", "checkpoint_saved"}:
        project.workflow_state = "observing"
        project.status = "broken"
    record_event(db, project.id, "project_revised", reason, metadata={"revision": project.revision, "obsolete_proposals": len(proposals)})
    db.add(project)
