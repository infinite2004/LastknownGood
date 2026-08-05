"""API routes, /api/v1. Routers are grouped per concern and mounted in main."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import anyio
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.auth import AUTH_PROTOCOL
from app.core.config import get_settings
from app.core.paths import project_dir
from app.core.secrets import api_key_status, delete_api_key, set_api_key
from app.core.startup import StartupPhase, startup_status
from app.db.models.entities import (
    BoardProfile,
    Checkpoint,
    Component,
    Diagnosis,
    Evidence,
    Experiment,
    Job,
    Observation,
    PinAssignment,
    Project,
    Report,
    SerialEntry,
    SerialSession,
    TimelineEvent,
)
from app.db.session import get_db
from app.domain.redaction import is_within_directory
from app.domain.workflow import WorkflowEvent, WorkflowState, can
from app.schemas.contracts import (
    BoardProfileOut,
    CheckpointCompareRequest,
    CheckpointCreate,
    CheckpointOut,
    CheckpointRestoreDryRunRequest,
    ComponentCreate,
    ComponentOut,
    ComponentUpdate,
    DiagnosisContextPreview,
    DiagnosisContextPreviewRequest,
    DiagnosisModeUpdate,
    DiagnosisOut,
    DiagnosisRequest,
    EvidenceOut,
    EvidenceUpdate,
    ExperimentCompleteRequest,
    ExperimentOut,
    ExperimentStartRequest,
    JobOut,
    ObservationCreate,
    ObservationOut,
    PinCreate,
    PinOut,
    PinUpdate,
    ProjectCreate,
    ProjectOut,
    ProjectStateOut,
    ProjectUpdate,
    ProviderHealthOut,
    ReportCreateRequest,
    ReportOut,
    SerialConnectionStateOut,
    SerialConnectRequest,
    SerialEntryOut,
    SerialPortInfo,
    SerialSessionOut,
    TimelineEventOut,
)
from app.services import checkpoints as checkpoint_service
from app.services import experiments as experiment_service
from app.services import projects as project_service
from app.services import reports as report_service
from app.services.diagnosis.service import get_provider, preview_diagnosis, run_diagnosis, serialize_diagnosis, serialize_experiment
from app.services.diagnostics import create_diagnostics_bundle
from app.services.evidence_extraction import EvidenceExtractionError, store_and_extract_upload
from app.services.firmware.git_tracker import get_git_state
from app.services.firmware.watcher import get_watch_manager
from app.services.full_recovery import export_full_data
from app.services.jobs import JobQueueError, get_job_manager, serialize_job
from app.services.preferences import diagnosis_mode, set_diagnosis_mode
from app.services.serial.manager import get_serial_manager, hub
from app.services.serial.pyserial_adapter import SerialConnectionError
from app.services.timeline import list_events, record_event

health_router = APIRouter(tags=["health"])
projects_router = APIRouter(prefix="/projects", tags=["projects"])
hardware_router = APIRouter(tags=["hardware"])
serial_router = APIRouter(tags=["serial"])
diagnosis_router = APIRouter(tags=["diagnosis"])
experiments_router = APIRouter(tags=["experiments"])
checkpoints_router = APIRouter(tags=["checkpoints"])
settings_router = APIRouter(prefix="/settings", tags=["settings"])
ws_router = APIRouter()


# --- Health / boards -------------------------------------------------------------


@health_router.get("/health")
def health() -> dict[str, Any]:
    snapshot = startup_status.snapshot()
    return {
        "status": "ok" if snapshot.phase is StartupPhase.READY else snapshot.phase.value,
        "app": "last-known-good",
        "ready": snapshot.phase is StartupPhase.READY,
    }


@health_router.get("/boards", response_model=list[BoardProfileOut])
def list_boards(db: Session = Depends(get_db)) -> list[BoardProfile]:
    return db.query(BoardProfile).filter(BoardProfile.supported.is_(True)).all()


# --- Projects ---------------------------------------------------------------------


@projects_router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)) -> list[Project]:
    return db.query(Project).filter(Project.archived_at.is_(None)).order_by(Project.updated_at.desc()).all()


@projects_router.post("", response_model=ProjectOut, status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)) -> Project:
    return project_service.create_project(db, payload)


@projects_router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db)) -> Project:
    return project_service.get_project_or_404(db, project_id)


@projects_router.patch("/{project_id}", response_model=ProjectOut)
def update_project(project_id: int, payload: ProjectUpdate, db: Session = Depends(get_db)) -> Project:
    project = project_service.get_project_or_404(db, project_id)
    updated = project_service.update_project(db, project, payload)
    if payload.firmware_path:
        get_watch_manager().watch(project_id, payload.firmware_path)
        record_event(db, project_id, "firmware_folder_selected", f"Firmware folder selected: {payload.firmware_path}")
    return updated


@projects_router.delete("/{project_id}", status_code=204)
def archive_project(project_id: int, db: Session = Depends(get_db)) -> None:
    project = project_service.get_project_or_404(db, project_id)
    project_service.archive_project(db, project)


@projects_router.get("/{project_id}/timeline", response_model=list[TimelineEventOut])
def project_timeline(project_id: int, db: Session = Depends(get_db)) -> list[TimelineEvent]:
    project_service.get_project_or_404(db, project_id)
    return list_events(db, project_id)


@projects_router.get("/{project_id}/state", response_model=ProjectStateOut)
def project_state(project_id: int, db: Session = Depends(get_db)) -> ProjectStateOut:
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

    return ProjectStateOut(
        project=ProjectOut.model_validate(project),
        components=[ComponentOut.model_validate(c) for c in components],
        pins=[PinOut.model_validate(p) for p in pins],
        evidence_count=db.query(Evidence).filter(Evidence.project_id == project_id).count(),
        latest_symptom=ObservationOut.model_validate(latest_symptom) if latest_symptom else None,
        active_experiment=serialize_experiment(current_experiment) if current_experiment is not None else None,
        latest_diagnosis=(
            serialize_diagnosis(latest_diagnosis, proposed_experiment_id=proposed_experiment_id) if latest_diagnosis is not None else None
        ),
        last_checkpoint=checkpoint_service.serialize_checkpoint(last_checkpoint) if last_checkpoint else None,
        git=get_git_state(project.git_repository_path or project.firmware_path),
        serial_connected=get_serial_manager().is_connected(project_id),
        allowed_workflow_events=project_service.allowed_events_for(project),
    )


# --- Components and pins --------------------------------------------------------------


@hardware_router.get("/projects/{project_id}/components", response_model=list[ComponentOut])
def list_components(project_id: int, db: Session = Depends(get_db)) -> list[Component]:
    project_service.get_project_or_404(db, project_id)
    return db.query(Component).filter(Component.project_id == project_id).all()


@hardware_router.post("/projects/{project_id}/components", response_model=ComponentOut, status_code=201)
def create_component(project_id: int, payload: ComponentCreate, db: Session = Depends(get_db)) -> Component:
    project_service.get_project_or_404(db, project_id)
    component = Component(project_id=project_id, **payload.model_dump())
    db.add(component)
    db.flush()
    record_event(
        db,
        project_id,
        "component_changed",
        f"Component added: {payload.type} {payload.model or ''}".strip(),
        related_entity_type="component",
        related_entity_id=component.id,
    )
    return component


@hardware_router.patch("/components/{component_id}", response_model=ComponentOut)
def update_component(component_id: int, payload: ComponentUpdate, db: Session = Depends(get_db)) -> Component:
    component = db.get(Component, component_id)
    if component is None:
        raise HTTPException(status_code=404, detail="Component not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(component, field, value)
    record_event(db, component.project_id, "component_changed", f"Component updated: {component.type} {component.model or ''}".strip())
    return component


@hardware_router.delete("/components/{component_id}", status_code=204)
def delete_component(component_id: int, db: Session = Depends(get_db)) -> None:
    component = db.get(Component, component_id)
    if component is None:
        raise HTTPException(status_code=404, detail="Component not found.")
    record_event(db, component.project_id, "component_changed", f"Component removed: {component.type} {component.model or ''}".strip())
    db.delete(component)


@hardware_router.get("/projects/{project_id}/pins", response_model=list[PinOut])
def list_pins(project_id: int, db: Session = Depends(get_db)) -> list[PinAssignment]:
    project_service.get_project_or_404(db, project_id)
    return db.query(PinAssignment).filter(PinAssignment.project_id == project_id).all()


@hardware_router.post("/projects/{project_id}/pins", response_model=PinOut, status_code=201)
def create_pin(project_id: int, payload: PinCreate, db: Session = Depends(get_db)) -> PinAssignment:
    project_service.get_project_or_404(db, project_id)
    pin = PinAssignment(project_id=project_id, **payload.model_dump())
    db.add(pin)
    db.flush()
    record_event(
        db,
        project_id,
        "pin_changed",
        f"Pin assigned: {payload.signal_name} -> {payload.board_pin}",
        related_entity_type="pin",
        related_entity_id=pin.id,
    )
    return pin


@hardware_router.patch("/pins/{pin_id}", response_model=PinOut)
def update_pin(pin_id: int, payload: PinUpdate, db: Session = Depends(get_db)) -> PinAssignment:
    pin = db.get(PinAssignment, pin_id)
    if pin is None:
        raise HTTPException(status_code=404, detail="Pin assignment not found.")
    before = pin.board_pin
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(pin, field, value)
    if payload.board_pin and payload.board_pin != before:
        record_event(db, pin.project_id, "pin_changed", f"Pin changed: {pin.signal_name} {before} -> {pin.board_pin}")
    return pin


@hardware_router.delete("/pins/{pin_id}", status_code=204)
def delete_pin(pin_id: int, db: Session = Depends(get_db)) -> None:
    pin = db.get(PinAssignment, pin_id)
    if pin is None:
        raise HTTPException(status_code=404, detail="Pin assignment not found.")
    record_event(db, pin.project_id, "pin_changed", f"Pin removed: {pin.signal_name}")
    db.delete(pin)


# --- Devices & serial ------------------------------------------------------------------


@serial_router.get("/devices/serial-ports", response_model=list[SerialPortInfo])
def list_serial_ports() -> list[SerialPortInfo]:
    return get_serial_manager().list_ports()


@serial_router.post("/projects/{project_id}/serial/connect", response_model=SerialSessionOut)
async def serial_connect(project_id: int, payload: SerialConnectRequest, db: Session = Depends(get_db)) -> SerialSession:
    project = project_service.get_project_or_404(db, project_id)
    try:
        session_id = await get_serial_manager().connect(project_id, payload.port, payload.baud_rate)
    except SerialConnectionError as error:
        raise HTTPException(
            status_code=409,
            detail=error.explanation,
            headers={"X-LKG-Error-Code": error.code, "X-LKG-Suggestion": error.recovery_action},
        ) from error
    project.active_serial_port = payload.port
    project.baud_rate = payload.baud_rate
    db.add(project)
    db.commit()
    session = db.get(SerialSession, session_id)
    if session is None:
        # The manager just committed this row, so its absence means the write was
        # rolled back underneath us. Returning null against a declared
        # response_model would surface as an unreadable client-side type error.
        raise HTTPException(
            status_code=500,
            detail="The serial session could not be read back after connecting.",
        )
    return session


@serial_router.post("/projects/{project_id}/serial/disconnect", status_code=204)
async def serial_disconnect(project_id: int, db: Session = Depends(get_db)) -> None:
    project_service.get_project_or_404(db, project_id)
    await get_serial_manager().disconnect(project_id)


@serial_router.get("/projects/{project_id}/serial/status", response_model=SerialConnectionStateOut)
def serial_status(project_id: int, db: Session = Depends(get_db)) -> SerialConnectionStateOut:
    project_service.get_project_or_404(db, project_id)
    return get_serial_manager().status(project_id)


@serial_router.post("/projects/{project_id}/serial/reconnect", response_model=SerialConnectionStateOut)
async def serial_reconnect(project_id: int, db: Session = Depends(get_db)) -> SerialConnectionStateOut:
    project_service.get_project_or_404(db, project_id)
    try:
        await get_serial_manager().reconnect(project_id)
    except SerialConnectionError as error:
        raise HTTPException(
            status_code=409,
            detail=error.explanation,
            headers={"X-LKG-Error-Code": error.code, "X-LKG-Suggestion": error.recovery_action},
        ) from error
    return get_serial_manager().status(project_id)


@serial_router.get("/projects/{project_id}/serial/sessions", response_model=list[SerialSessionOut])
def list_serial_sessions(project_id: int, db: Session = Depends(get_db)) -> list[SerialSession]:
    project_service.get_project_or_404(db, project_id)
    limit = get_settings().serial_max_retained_sessions
    return (
        db.query(SerialSession).filter(SerialSession.project_id == project_id).order_by(SerialSession.started_at.desc()).limit(limit).all()
    )


@serial_router.get("/serial/sessions/{session_id}", response_model=list[SerialEntryOut])
def get_serial_session_entries(session_id: int, limit: int = 2000, db: Session = Depends(get_db)) -> list[SerialEntry]:
    if db.get(SerialSession, session_id) is None:
        raise HTTPException(status_code=404, detail="Serial session not found.")
    return db.query(SerialEntry).filter(SerialEntry.session_id == session_id).order_by(SerialEntry.id).limit(min(limit, 10000)).all()


@serial_router.get("/serial/sessions/{session_id}/export")
def export_serial_session(session_id: int, db: Session = Depends(get_db)) -> FileResponse:
    if db.get(SerialSession, session_id) is None:
        raise HTTPException(status_code=404, detail="Serial session not found.")
    path = get_serial_manager().export_session(session_id)
    return FileResponse(path, filename=path.name, media_type="text/plain")


@ws_router.websocket("/ws/projects/{project_id}/serial")
async def serial_ws(websocket: WebSocket, project_id: int) -> None:
    await websocket.accept(subprotocol=AUTH_PROTOCOL)
    queue = hub.subscribe(project_id)
    try:
        state = get_serial_manager().status(project_id)
        await websocket.send_json({"type": "serial_status", "connected": state.state == "connected", **state.model_dump(mode="json")})
        while True:
            message = await queue.get()
            await websocket.send_json(message)
    except WebSocketDisconnect:
        pass
    finally:
        hub.unsubscribe(project_id, queue)


# --- Observations & evidence -----------------------------------------------------------


@diagnosis_router.get("/projects/{project_id}/observations", response_model=list[ObservationOut])
def list_observations(project_id: int, db: Session = Depends(get_db)) -> list[Observation]:
    project_service.get_project_or_404(db, project_id)
    return db.query(Observation).filter(Observation.project_id == project_id).order_by(Observation.created_at.desc()).all()


@diagnosis_router.post("/projects/{project_id}/observations", response_model=ObservationOut, status_code=201)
def create_observation(project_id: int, payload: ObservationCreate, db: Session = Depends(get_db)) -> Observation:
    project = project_service.get_project_or_404(db, project_id)
    observation = Observation(project_id=project_id, type=payload.type, content=payload.content)
    db.add(observation)
    db.flush()
    if payload.type == "symptom":
        project_service.apply_workflow_event(db, project, WorkflowEvent.SYMPTOM_RECORDED)
        if project.status in ("setup", "unknown", "working"):
            project.status = "broken"
        record_event(
            db,
            project_id,
            "symptom_recorded",
            f"Symptom recorded: {payload.content[:120]}",
            related_entity_type="observation",
            related_entity_id=observation.id,
        )
    else:
        record_event(
            db,
            project_id,
            "observation_added",
            f"{payload.type.title()} recorded",
            related_entity_type="observation",
            related_entity_id=observation.id,
        )
    return observation


_ALLOWED_EVIDENCE_TYPES = {
    "wiring_photo",
    "component_photo",
    "serial_log",
    "firmware_diff",
    "firmware_snapshot",
    "user_observation",
    "error_message",
    "screenshot",
    "notes",
    "external_file",
}


@diagnosis_router.get("/projects/{project_id}/evidence", response_model=list[EvidenceOut])
def list_evidence(project_id: int, db: Session = Depends(get_db)) -> list[Evidence]:
    project_service.get_project_or_404(db, project_id)
    return db.query(Evidence).filter(Evidence.project_id == project_id).order_by(Evidence.created_at.desc()).all()


@diagnosis_router.post("/projects/{project_id}/evidence", response_model=EvidenceOut, status_code=201)
async def upload_evidence(
    project_id: int,
    type: str = Form(...),
    title: str = Form(...),
    background: bool = Form(default=False),
    file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
) -> Evidence:
    project_service.get_project_or_404(db, project_id)
    if type not in _ALLOWED_EVIDENCE_TYPES:
        raise HTTPException(status_code=422, detail=f"Evidence type must be one of: {', '.join(sorted(_ALLOWED_EVIDENCE_TYPES))}.")
    file_path: str | None = None
    checksum: str | None = None
    mime: str | None = None
    extracted_text: str | None = None
    extraction_status = "complete"
    extraction_metadata_json: str | None = None
    if file is not None:
        evidence_dir = project_dir(project_id, "evidence")
        try:
            stored = await store_and_extract_upload(file, evidence_dir, get_settings(), defer_extraction=background)
        except EvidenceExtractionError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error
        file_path = str(stored.path)
        checksum = stored.checksum
        mime = stored.detected_mime_type
        extracted_text = stored.extracted_text
        extraction_status = stored.extraction_status
        extraction_metadata_json = json.dumps(stored.metadata, sort_keys=True)
        duplicate = (
            db.query(Evidence).filter(Evidence.project_id == project_id, Evidence.checksum == checksum).order_by(Evidence.id).first()
        )
        if duplicate is not None:
            stored.path.unlink(missing_ok=True)
            raise HTTPException(status_code=409, detail=f"This file already exists as evidence #{duplicate.id} ({duplicate.title}).")
    evidence = Evidence(
        project_id=project_id,
        type=type,
        title=title,
        file_path=file_path,
        mime_type=mime,
        checksum=checksum,
        source="user",
        extracted_text=extracted_text,
        extraction_status=extraction_status,
        extraction_metadata_json=extraction_metadata_json,
    )
    db.add(evidence)
    db.flush()
    record_event(
        db, project_id, "evidence_added", f"Evidence added: {title}", related_entity_type="evidence", related_entity_id=evidence.id
    )
    try:
        db.commit()
    except Exception:
        if file_path:
            await anyio.Path(file_path).unlink(missing_ok=True)
        raise
    if background and file_path:
        try:
            get_job_manager().create(db, "evidence_extraction", project_id, {"evidence_id": evidence.id})
        except JobQueueError as error:
            await anyio.Path(file_path).unlink(missing_ok=True)
            db.delete(evidence)
            db.commit()
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    return evidence


@diagnosis_router.get("/evidence/{evidence_id}/content")
def evidence_content(evidence_id: int, db: Session = Depends(get_db)) -> FileResponse:
    evidence = db.get(Evidence, evidence_id)
    if evidence is None or not evidence.file_path:
        raise HTTPException(status_code=404, detail="Evidence file not found.")
    base = project_dir(evidence.project_id, "evidence")
    path = Path(evidence.file_path)
    if not is_within_directory(str(base), str(path)) or path.is_symlink() or not path.is_file():
        raise HTTPException(status_code=404, detail="Evidence file not found.")
    return FileResponse(path, media_type=evidence.mime_type, filename=path.name)


@diagnosis_router.patch("/evidence/{evidence_id}", response_model=EvidenceOut)
def update_evidence(evidence_id: int, payload: EvidenceUpdate, db: Session = Depends(get_db)) -> Evidence:
    evidence = db.get(Evidence, evidence_id)
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(evidence, field, value)
    return evidence


@diagnosis_router.delete("/evidence/{evidence_id}", status_code=204)
def delete_evidence(evidence_id: int, db: Session = Depends(get_db)) -> None:
    evidence = db.get(Evidence, evidence_id)
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence not found.")
    if evidence.file_path and Path(evidence.file_path).exists():
        base = project_dir(evidence.project_id, "evidence")
        if is_within_directory(str(base), evidence.file_path):
            Path(evidence.file_path).unlink(missing_ok=True)
    record_event(db, evidence.project_id, "evidence_removed", f"Evidence removed: {evidence.title}")
    db.delete(evidence)


# --- Diagnosis ---------------------------------------------------------------------------


@diagnosis_router.post("/projects/{project_id}/diagnosis-context-preview", response_model=DiagnosisContextPreview)
def diagnosis_context_preview(
    project_id: int,
    payload: DiagnosisContextPreviewRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> DiagnosisContextPreview:
    project = project_service.get_project_or_404(db, project_id)
    return preview_diagnosis(db, project, payload)


@diagnosis_router.post("/projects/{project_id}/diagnoses", response_model=DiagnosisOut, status_code=201)
async def create_diagnosis(
    project_id: int, payload: DiagnosisRequest | None = Body(default=None), db: Session = Depends(get_db)
) -> DiagnosisOut:
    project = project_service.get_project_or_404(db, project_id)
    return await run_diagnosis(db, project, payload)


@diagnosis_router.post("/projects/{project_id}/diagnosis-jobs", response_model=JobOut, status_code=202)
def create_diagnosis_job(project_id: int, payload: DiagnosisRequest | None = Body(default=None), db: Session = Depends(get_db)) -> JobOut:
    project = project_service.get_project_or_404(db, project_id)
    if not can(WorkflowState(project.workflow_state), WorkflowEvent.DIAGNOSIS_REQUESTED):
        if project.workflow_state == WorkflowState.CHECKPOINT_SAVED.value:
            detail = "This project is saved as known good. Record a new symptom to reopen it before requesting another diagnosis."
        else:
            detail = "The project is not ready for diagnosis. Complete or cancel the current workflow step first."
        raise HTTPException(status_code=409, detail=detail)
    try:
        job = get_job_manager().create(db, "diagnosis", project_id, (payload or DiagnosisRequest()).model_dump())
    except JobQueueError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    return serialize_job(job)


@diagnosis_router.get("/projects/{project_id}/jobs", response_model=list[JobOut])
def list_project_jobs(project_id: int, db: Session = Depends(get_db)) -> list[JobOut]:
    project_service.get_project_or_404(db, project_id)
    jobs = db.query(Job).filter(Job.project_id == project_id).order_by(Job.id.desc()).limit(50).all()
    return [serialize_job(job) for job in jobs]


@diagnosis_router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db)) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return serialize_job(job)


@diagnosis_router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: int, db: Session = Depends(get_db)) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    try:
        return serialize_job(get_job_manager().cancel(db, job))
    except JobQueueError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@diagnosis_router.post("/jobs/{job_id}/retry", response_model=JobOut, status_code=202)
def retry_job(job_id: int, db: Session = Depends(get_db)) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    try:
        return serialize_job(get_job_manager().retry(db, job))
    except JobQueueError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@diagnosis_router.get("/projects/{project_id}/diagnoses", response_model=list[DiagnosisOut])
def list_diagnoses(project_id: int, db: Session = Depends(get_db)) -> list[DiagnosisOut]:
    project_service.get_project_or_404(db, project_id)
    rows = db.query(Diagnosis).filter(Diagnosis.project_id == project_id).order_by(Diagnosis.created_at.desc()).all()
    return [serialize_diagnosis(row) for row in rows]


@diagnosis_router.get("/diagnoses/{diagnosis_id}", response_model=DiagnosisOut)
def get_diagnosis(diagnosis_id: int, db: Session = Depends(get_db)) -> DiagnosisOut:
    diagnosis = db.get(Diagnosis, diagnosis_id)
    if diagnosis is None:
        raise HTTPException(status_code=404, detail="Diagnosis not found.")
    return serialize_diagnosis(diagnosis, include_context=True)


@diagnosis_router.post("/diagnoses/{diagnosis_id}/regenerate", response_model=DiagnosisOut, status_code=201)
async def regenerate_diagnosis(
    diagnosis_id: int,
    payload: DiagnosisRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> DiagnosisOut:
    diagnosis = db.get(Diagnosis, diagnosis_id)
    if diagnosis is None:
        raise HTTPException(status_code=404, detail="Diagnosis not found.")
    project = project_service.get_project_or_404(db, diagnosis.project_id)
    diagnosis.status = "superseded"
    request = payload or DiagnosisRequest(symptom_observation_id=diagnosis.symptom_observation_id)
    return await run_diagnosis(db, project, request)


# --- Experiments ---------------------------------------------------------------------------


@experiments_router.get("/projects/{project_id}/experiments", response_model=list[ExperimentOut])
def list_experiments(project_id: int, db: Session = Depends(get_db)) -> list[ExperimentOut]:
    project_service.get_project_or_404(db, project_id)
    rows = db.query(Experiment).filter(Experiment.project_id == project_id).order_by(Experiment.created_at.desc()).all()
    return [serialize_experiment(row) for row in rows]


@experiments_router.get("/experiments/{experiment_id}", response_model=ExperimentOut)
def get_experiment(experiment_id: int, db: Session = Depends(get_db)) -> ExperimentOut:
    experiment = db.get(Experiment, experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail="Experiment not found.")
    return serialize_experiment(experiment)


@experiments_router.post("/experiments/{experiment_id}/start", response_model=ExperimentOut)
def start_experiment(
    experiment_id: int, payload: ExperimentStartRequest | None = Body(default=None), db: Session = Depends(get_db)
) -> ExperimentOut:
    experiment = experiment_service.start_experiment(db, experiment_id, confirm_caution=bool(payload and payload.confirm_caution))
    return serialize_experiment(experiment)


@experiments_router.post("/experiments/{experiment_id}/complete", response_model=ExperimentOut)
def complete_experiment(experiment_id: int, payload: ExperimentCompleteRequest, db: Session = Depends(get_db)) -> ExperimentOut:
    experiment = experiment_service.complete_experiment(db, experiment_id, payload)
    return serialize_experiment(experiment)


@experiments_router.post("/experiments/{experiment_id}/cancel", response_model=ExperimentOut)
def cancel_experiment(experiment_id: int, db: Session = Depends(get_db)) -> ExperimentOut:
    experiment = experiment_service.cancel_experiment(db, experiment_id)
    return serialize_experiment(experiment)


# --- Checkpoints & reports ---------------------------------------------------------------------


@checkpoints_router.get("/projects/{project_id}/checkpoints", response_model=list[CheckpointOut])
def list_checkpoints(project_id: int, db: Session = Depends(get_db)) -> list[CheckpointOut]:
    project_service.get_project_or_404(db, project_id)
    rows = db.query(Checkpoint).filter(Checkpoint.project_id == project_id).order_by(Checkpoint.created_at.desc()).all()
    return [checkpoint_service.serialize_checkpoint(row) for row in rows]


@checkpoints_router.post("/projects/{project_id}/checkpoints", response_model=CheckpointOut, status_code=201)
def create_checkpoint(project_id: int, payload: CheckpointCreate, db: Session = Depends(get_db)) -> CheckpointOut:
    project = project_service.get_project_or_404(db, project_id)
    checkpoint = checkpoint_service.create_checkpoint(db, project, payload)
    return checkpoint_service.serialize_checkpoint(checkpoint, include_snapshot=True)


@checkpoints_router.post("/projects/{project_id}/checkpoint-jobs", response_model=JobOut, status_code=202)
def create_checkpoint_job(project_id: int, payload: CheckpointCreate, db: Session = Depends(get_db)) -> JobOut:
    project_service.get_project_or_404(db, project_id)
    try:
        return serialize_job(get_job_manager().create(db, "checkpoint_archive", project_id, payload.model_dump()))
    except JobQueueError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@checkpoints_router.get("/checkpoints/{checkpoint_id}", response_model=CheckpointOut)
def get_checkpoint(checkpoint_id: int, db: Session = Depends(get_db)) -> CheckpointOut:
    checkpoint = db.get(Checkpoint, checkpoint_id)
    if checkpoint is None:
        raise HTTPException(status_code=404, detail="Checkpoint not found.")
    return checkpoint_service.serialize_checkpoint(checkpoint, include_snapshot=True)


@checkpoints_router.get("/checkpoints/{checkpoint_id}/download")
def download_checkpoint(checkpoint_id: int, db: Session = Depends(get_db)) -> FileResponse:
    checkpoint = db.get(Checkpoint, checkpoint_id)
    if checkpoint is None:
        raise HTTPException(status_code=404, detail="Checkpoint not found.")
    if not checkpoint.firmware_archive_path or not Path(checkpoint.firmware_archive_path).exists():
        raise HTTPException(status_code=404, detail="This checkpoint has no firmware archive on disk.")
    return FileResponse(checkpoint.firmware_archive_path, filename=Path(checkpoint.firmware_archive_path).name)


@checkpoints_router.post("/checkpoints/{checkpoint_id}/restore-dry-run")
def restore_checkpoint_dry_run(
    checkpoint_id: int,
    payload: CheckpointRestoreDryRunRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    checkpoint = db.get(Checkpoint, checkpoint_id)
    if checkpoint is None:
        raise HTTPException(status_code=404, detail="Checkpoint not found.")
    return checkpoint_service.restore_dry_run(db, checkpoint, Path(payload.destination))


@checkpoints_router.post("/checkpoints/compare")
def compare_checkpoints(payload: CheckpointCompareRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return checkpoint_service.compare(db, payload.left_checkpoint_id, payload.right_checkpoint_id)


@checkpoints_router.post("/projects/{project_id}/reports", response_model=list[ReportOut], status_code=201)
def create_report(project_id: int, payload: ReportCreateRequest, db: Session = Depends(get_db)) -> list[Report]:
    project = project_service.get_project_or_404(db, project_id)
    return report_service.create_reports(db, project, payload.format)


@checkpoints_router.post("/projects/{project_id}/report-jobs", response_model=JobOut, status_code=202)
def create_report_job(project_id: int, payload: ReportCreateRequest, db: Session = Depends(get_db)) -> JobOut:
    project_service.get_project_or_404(db, project_id)
    try:
        return serialize_job(get_job_manager().create(db, "report_export", project_id, payload.model_dump()))
    except JobQueueError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@checkpoints_router.post("/integrity-check-jobs", response_model=JobOut, status_code=202)
def create_integrity_check_job(db: Session = Depends(get_db)) -> JobOut:
    try:
        return serialize_job(get_job_manager().create(db, "integrity_check", None, {}))
    except JobQueueError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@checkpoints_router.get("/reports/{report_id}", response_model=ReportOut)
def get_report(report_id: int, db: Session = Depends(get_db)) -> Report:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    return report


@checkpoints_router.get("/reports/{report_id}/download")
def download_report(report_id: int, db: Session = Depends(get_db)) -> FileResponse:
    report = db.get(Report, report_id)
    if report is None or not Path(report.file_path).exists():
        raise HTTPException(status_code=404, detail="Report file not found on disk. Export it again.")
    return FileResponse(report.file_path, filename=Path(report.file_path).name)


@checkpoints_router.post("/data-exports", status_code=201)
def create_full_data_export() -> dict[str, Any]:
    result = export_full_data()
    return {"filename": Path(str(result["archive"])).name, "sha256": result["sha256"], "manifest": result["manifest"]}


@checkpoints_router.get("/data-exports/{filename}/download")
def download_full_data_export(filename: str) -> FileResponse:
    if Path(filename).name != filename or not filename.startswith("LastKnownGood-export-") or not filename.endswith(".zip"):
        raise HTTPException(status_code=400, detail="Invalid export filename.")
    path = get_settings().data_dir / "exports" / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Full-data export not found.")
    return FileResponse(path, filename=filename, media_type="application/zip")


@checkpoints_router.post("/diagnostics", status_code=201)
def create_diagnostics() -> dict[str, Any]:
    return create_diagnostics_bundle()


@checkpoints_router.get("/diagnostics/{filename}/download")
def download_diagnostics(filename: str) -> FileResponse:
    if Path(filename).name != filename or not filename.startswith("LastKnownGood-diagnostics-") or not filename.endswith(".zip"):
        raise HTTPException(status_code=400, detail="Invalid diagnostics filename.")
    path = get_settings().data_dir / "exports" / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Diagnostics bundle not found.")
    return FileResponse(path, filename=filename, media_type="application/zip")


# --- Settings (never returns or logs key material) ------------------------------------------------


@settings_router.get("/ai")
def ai_settings() -> dict[str, Any]:
    settings = get_settings()
    mode = diagnosis_mode(settings)
    provider = settings.ai_provider
    key = (
        api_key_status(provider)
        if provider != "mock"
        else {"provider": "mock", "configured": False, "keychain_available": False, "source": None}
    )
    return {
        "mode": mode,
        "provider": provider,
        "model": settings.active_ai_model,
        "health": "ready" if provider == "mock" or key["configured"] else "configuration_required",
        "api_key": key,
    }


@settings_router.put("/ai/mode", status_code=204)
def update_ai_mode(payload: DiagnosisModeUpdate) -> None:
    set_diagnosis_mode(get_settings(), payload.mode)


@settings_router.post("/ai/health", response_model=ProviderHealthOut)
async def check_ai_health() -> ProviderHealthOut:
    provider = get_provider()
    health = await provider.health()
    return ProviderHealthOut(**health.__dict__)


@settings_router.put("/ai/key", status_code=204)
def store_api_key(payload: dict[str, str] = Body(...)) -> None:
    provider = payload.get("provider") or get_settings().ai_provider
    if provider not in {"anthropic", "openai", "gemini"}:
        raise HTTPException(status_code=422, detail="Select a cloud AI provider before saving an API key.")
    value = payload.get("api_key", "")
    if not value or len(value) < 8:
        raise HTTPException(status_code=422, detail="Provide a non-empty API key.")
    if not set_api_key(provider, value):
        variable = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY"}[provider]
        raise HTTPException(
            status_code=501,
            detail=(
                "No OS keychain is available, and LastKnownGood never stores keys in plaintext. "
                f"Set the {variable} environment variable instead."
            ),
        )


@settings_router.delete("/ai/key", status_code=204)
def remove_api_key() -> None:
    provider = get_settings().ai_provider
    if provider not in {"anthropic", "openai", "gemini"}:
        raise HTTPException(status_code=422, detail="Select a cloud AI provider before removing an API key.")
    delete_api_key(provider)
