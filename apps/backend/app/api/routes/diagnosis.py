"""API routes, /api/v1. Routers are grouped per concern and mounted in main."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import anyio
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session
from starlette.datastructures import Headers

from app.core.artifacts import delete_after_commit, register_created_file
from app.core.config import get_settings
from app.core.paths import project_dir
from app.db.models.entities import (
    Diagnosis,
    Evidence,
    Job,
    Observation,
    Project,
)
from app.db.session import get_db
from app.domain.arduino_source import SourceFile, aggregate_fingerprint, capture_sketch
from app.domain.redaction import is_within_directory
from app.domain.workflow import WorkflowEvent, WorkflowState, can
from app.schemas.contracts import (
    DiagnosisContextPreview,
    DiagnosisContextPreviewRequest,
    DiagnosisOut,
    DiagnosisRequest,
    EvidenceOut,
    EvidenceUpdate,
    JobOut,
    ObservationCreate,
    ObservationOut,
)
from app.services import projects as project_service
from app.services.arduino_benchmark import ArduinoBenchmarkOut, ArduinoBuildReceipt, compare_builds
from app.services.arduino_inbox import (
    archive_attached_receipt,
    latest_receipt,
    list_receipts,
    normalize_sketch,
    read_project_receipt,
    selected_receipt,
)
from app.services.diagnosis.service import preview_diagnosis, run_diagnosis, serialize_diagnosis
from app.services.downloads import prepare_download
from app.services.evidence_extraction import ALLOWED_EXTENSIONS, EvidenceExtractionError, store_and_extract_upload
from app.services.jobs import JobQueueError, get_job_manager, serialize_job
from app.services.timeline import record_event

diagnosis_router = APIRouter(tags=["diagnosis"])


@diagnosis_router.get("/projects/{project_id}/observations", response_model=list[ObservationOut])
def list_observations(project_id: int, db: Session = Depends(get_db, scope="function")) -> list[Observation]:
    project_service.get_project_or_404(db, project_id)
    return db.query(Observation).filter(Observation.project_id == project_id).order_by(Observation.created_at.desc()).all()


@diagnosis_router.post("/projects/{project_id}/observations", response_model=ObservationOut, status_code=201)
def create_observation(project_id: int, payload: ObservationCreate, db: Session = Depends(get_db, scope="function")) -> Observation:
    project = project_service.get_project_or_404(db, project_id)
    observation = Observation(project_id=project_id, type=payload.type, content=payload.content)
    db.add(observation)
    db.flush()
    if payload.type == "symptom":
        project_service.revise_project(db, project, "New symptom recorded")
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


@diagnosis_router.get("/settings/evidence-limits")
def evidence_limits() -> dict[str, object]:
    settings = get_settings()
    return {
        "max_bytes": settings.max_evidence_bytes,
        "extensions": sorted({extension for extensions in ALLOWED_EXTENSIONS.values() for extension in extensions}),
    }


@diagnosis_router.get("/projects/{project_id}/evidence", response_model=list[EvidenceOut])
def list_evidence(project_id: int, db: Session = Depends(get_db, scope="function")) -> list[Evidence]:
    project_service.get_project_or_404(db, project_id)
    return (
        db.query(Evidence)
        .filter(Evidence.deleted_at.is_(None))
        .filter(Evidence.project_id == project_id)
        .order_by(Evidence.created_at.desc())
        .all()
    )


@diagnosis_router.post("/projects/{project_id}/evidence", response_model=EvidenceOut, status_code=201)
async def upload_evidence(
    project_id: int,
    type: str = Form(...),
    title: str = Form(...),
    background: bool = Form(default=False),
    include_in_ai_context: bool = Form(default=True),
    file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db, scope="function"),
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
            db.query(Evidence)
            .filter(Evidence.deleted_at.is_(None))
            .filter(Evidence.project_id == project_id, Evidence.checksum == checksum)
            .order_by(Evidence.id)
            .first()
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
        include_in_ai_context=include_in_ai_context,
        extracted_text=extracted_text,
        extraction_status=extraction_status,
        extraction_metadata_json=extraction_metadata_json,
    )
    project_service.revise_project(db, project_service.get_project_or_404(db, project_id), "Evidence added")
    if file_path:
        register_created_file(db, Path(file_path))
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
            delete_after_commit(db, Path(file_path))
            db.delete(evidence)
            db.commit()
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    return evidence


_arduino_import_lock = asyncio.Lock()


class ArduinoInboxEntryOut(BaseModel):
    digest: str
    captured_at: datetime
    board_fqbn: str
    error_class: Literal["host_architecture", "source_or_library", "port_transport", "unknown"]
    status: Literal["pending", "attached", "removed"]
    evidence_id: int | None = None


def _linked_arduino_sketch(db: Session, project_id: int) -> str:
    project = project_service.get_project_or_404(db, project_id)
    sketch = normalize_sketch(project.firmware_path)
    if sketch is None:
        raise HTTPException(status_code=409, detail="Link the exact Arduino sketch folder first.")
    matches = [
        row.id for row in db.query(Project).filter(Project.archived_at.is_(None)).all() if normalize_sketch(row.firmware_path) == sketch
    ]
    if matches != [project_id]:
        raise HTTPException(status_code=409, detail="More than one project links this sketch. Resolve the ambiguity first.")
    return sketch


@diagnosis_router.get("/projects/{project_id}/arduino-inbox", response_model=list[ArduinoInboxEntryOut])
def arduino_inbox(project_id: int, db: Session = Depends(get_db, scope="function")) -> list[ArduinoInboxEntryOut]:
    """Read only reviewed receipt metadata for an exact, unambiguous project."""
    sketch = _linked_arduino_sketch(db, project_id)
    receipts = list_receipts(get_settings().data_dir, sketch)
    digests = [receipt[2] for receipt in receipts]
    attached = {
        row.checksum: row
        for row in db.query(Evidence)
        .filter(Evidence.project_id == project_id, Evidence.checksum.in_(digests))
        .order_by(Evidence.id.desc())
        .all()
    }
    out = []
    for record, _, digest in receipts:
        evidence = attached.get(digest)
        out.append(
            ArduinoInboxEntryOut(
                digest=digest,
                captured_at=record.captured_at,
                board_fqbn=record.board_fqbn,
                error_class=record.error_class,
                status="pending" if evidence is None else "removed" if evidence.deleted_at is not None else "attached",
                evidence_id=evidence.id if evidence is not None else None,
            )
        )
    return out


async def _import_arduino_error(project_id: int, db: Session, digest: str | None = None) -> Evidence:
    async with _arduino_import_lock:
        sketch = _linked_arduino_sketch(db, project_id)
        _, raw, checksum = (
            selected_receipt(get_settings().data_dir, sketch, digest)
            if digest is not None
            else latest_receipt(get_settings().data_dir, sketch)
        )
        duplicate = db.query(Evidence).filter_by(project_id=project_id, checksum=checksum).order_by(Evidence.id).first()
        if duplicate is not None:
            if duplicate.deleted_at is not None:
                raise HTTPException(
                    status_code=409, detail="This receipt was removed from the project; it will not be restored automatically."
                )
            return duplicate
        upload = UploadFile(
            file=io.BytesIO(raw),
            filename=f"arduino-error-{checksum[:16]}.json",
            headers=Headers({"content-type": "application/json"}),
        )
        return await upload_evidence(
            project_id,
            type="error_message",
            title="Arduino copied output",
            background=False,
            include_in_ai_context=False,
            file=upload,
            db=db,
        )


@diagnosis_router.post("/projects/{project_id}/arduino-inbox/import-latest", response_model=EvidenceOut)
async def import_arduino_error(project_id: int, db: Session = Depends(get_db, scope="function")) -> Evidence:
    """Explicit local copy from the private inbox, never from arbitrary paths."""
    return await _import_arduino_error(project_id, db)


@diagnosis_router.post("/projects/{project_id}/arduino-inbox/{digest}/import", response_model=EvidenceOut)
async def import_selected_arduino_error(project_id: int, digest: str, db: Session = Depends(get_db, scope="function")) -> Evidence:
    """Import the exact listed digest; a newer receipt never changes this selection."""
    return await _import_arduino_error(project_id, db, digest)


@diagnosis_router.post("/projects/{project_id}/arduino-inbox/{digest}/archive", status_code=204)
async def archive_arduino_error(project_id: int, digest: str, db: Session = Depends(get_db, scope="function")) -> None:
    """Free one inbox slot only after an identical attached artifact is verified."""
    async with _arduino_import_lock:
        sketch = _linked_arduino_sketch(db, project_id)
        evidence = db.query(Evidence).filter_by(project_id=project_id, checksum=digest).order_by(Evidence.id).first()
        if evidence is None or evidence.deleted_at is not None or not evidence.file_path or evidence.extraction_status != "complete":
            raise HTTPException(status_code=409, detail="Attach and verify this receipt before archiving its staged copy.")
        archive_attached_receipt(get_settings().data_dir, sketch, digest, project_id, evidence.file_path)


class ArduinoSourceCheckOut(BaseModel):
    project_id: int
    sketch_path: str
    captured_at: datetime
    source_sha256: str
    source_scope: Literal["sketch-tree"] = "sketch-tree"
    files: list[SourceFile]
    scope: Literal["Saved disk bytes at check time; not unsaved buffers, build dependencies, or hardware."] = (
        "Saved disk bytes at check time; not unsaved buffers, build dependencies, or hardware."
    )


@diagnosis_router.post("/projects/{project_id}/arduino-source/check", response_model=ArduinoSourceCheckOut)
def check_arduino_source(project_id: int, db: Session = Depends(get_db, scope="function")) -> ArduinoSourceCheckOut:
    """Explicit, bounded local read of the exact linked sketch, not a compile."""
    sketch = _linked_arduino_sketch(db, project_id)
    try:
        files = capture_sketch(Path(sketch))
        if files != capture_sketch(Path(sketch)):
            raise ValueError("Source changed during check. Save the sketch and retry.")
    except (OSError, ValueError) as error:
        raise HTTPException(
            status_code=409,
            detail="Could not fingerprint a stable source-only Arduino sketch. Save it and check links, unsupported files or size.",
        ) from error
    return ArduinoSourceCheckOut(
        project_id=project_id, sketch_path=sketch, captured_at=datetime.now(UTC), source_sha256=aggregate_fingerprint(files), files=files
    )


class ArduinoBenchmarkRequest(BaseModel):
    baseline_evidence_id: int = Field(gt=0)
    candidate_evidence_id: int = Field(gt=0)


def _benchmark_result(project_id: int, payload: ArduinoBenchmarkRequest, db: Session) -> ArduinoBenchmarkOut:
    sketch = _linked_arduino_sketch(db, project_id)
    records = []
    checksums = []
    for evidence_id in (payload.baseline_evidence_id, payload.candidate_evidence_id):
        evidence = db.get(Evidence, evidence_id)
        if evidence is None or evidence.project_id != project_id or evidence.deleted_at is not None:
            raise HTTPException(status_code=404, detail="Select existing build evidence from this project only.")
        if (
            not evidence.file_path
            or not evidence.checksum
            or evidence.mime_type != "application/json"
            or evidence.extraction_status != "complete"
        ):
            raise HTTPException(status_code=409, detail="Select a complete attached JSON build receipt.")
        try:
            raw = read_project_receipt(get_settings().data_dir, project_id, evidence.file_path, evidence.checksum)
            records.append(ArduinoBuildReceipt.model_validate_json(raw))
            checksums.append(evidence.checksum)
        except ValidationError as error:
            raise HTTPException(status_code=422, detail="Build receipt is malformed or manifest does not match its fingerprint.") from error
    try:
        return compare_builds(
            project_id,
            Path(sketch),
            payload.baseline_evidence_id,
            payload.candidate_evidence_id,
            records[0],
            records[1],
            checksums[0],
            checksums[1],
        )
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@diagnosis_router.post("/projects/{project_id}/arduino-benchmark/compare", response_model=ArduinoBenchmarkOut)
def compare_arduino_builds(
    project_id: int, payload: ArduinoBenchmarkRequest, db: Session = Depends(get_db, scope="function")
) -> ArduinoBenchmarkOut:
    return _benchmark_result(project_id, payload, db)


class SaveArduinoBenchmarkRequest(ArduinoBenchmarkRequest):
    comparison_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


@diagnosis_router.post("/projects/{project_id}/arduino-benchmark/save", response_model=EvidenceOut)
async def save_arduino_benchmark(
    project_id: int, payload: SaveArduinoBenchmarkRequest, db: Session = Depends(get_db, scope="function")
) -> Evidence:
    """Persist only the exact reviewed comparison, rechecking sources and evidence."""
    async with _arduino_import_lock:
        result = _benchmark_result(project_id, payload, db)
        if result.comparison_sha256 != payload.comparison_sha256:
            raise HTTPException(status_code=409, detail="Benchmark context changed. Compare the receipts again before saving.")
        raw = json.dumps(
            {"format": "lkg-arduino-benchmark-v1", "result": result.model_dump()}, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
        if len(raw.decode("utf-8")) > get_settings().max_evidence_extracted_characters:
            raise HTTPException(status_code=413, detail="Benchmark receipt exceeds the complete evidence limit.")
        digest = hashlib.sha256(raw).hexdigest()
        duplicate = db.query(Evidence).filter_by(project_id=project_id, checksum=digest).order_by(Evidence.id).first()
        if duplicate is not None:
            if duplicate.deleted_at is not None:
                raise HTTPException(status_code=409, detail="This benchmark was removed; it will not be restored automatically.")
            return duplicate
        upload = UploadFile(
            file=io.BytesIO(raw), filename=f"arduino-benchmark-{digest[:16]}.json", headers=Headers({"content-type": "application/json"})
        )
        return await upload_evidence(
            project_id, type="notes", title="Arduino compile benchmark", background=False, include_in_ai_context=False, file=upload, db=db
        )


@diagnosis_router.get("/evidence/{evidence_id}/content")
def evidence_content(evidence_id: int, db: Session = Depends(get_db, scope="function")) -> StreamingResponse:
    evidence = db.get(Evidence, evidence_id)
    if evidence is not None and evidence.deleted_at is not None:
        raise HTTPException(status_code=410, detail="This evidence was explicitly removed; historical identity and checksums are retained.")
    if evidence is None or not evidence.file_path:
        raise HTTPException(status_code=404, detail="Evidence file not found.")
    base = project_dir(evidence.project_id, "evidence")
    path = Path(evidence.file_path)
    if not is_within_directory(str(base), str(path)) or path.is_symlink() or not path.is_file():
        raise HTTPException(status_code=404, detail="Evidence file not found.")
    return prepare_download(
        path,
        get_settings().data_dir,
        checksum=evidence.checksum,
        media_type=evidence.mime_type,
        max_bytes=get_settings().max_evidence_bytes,
    )


@diagnosis_router.patch("/evidence/{evidence_id}", response_model=EvidenceOut)
def update_evidence(evidence_id: int, payload: EvidenceUpdate, db: Session = Depends(get_db, scope="function")) -> Evidence:
    evidence = db.get(Evidence, evidence_id)
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence not found.")
    if evidence.deleted_at is not None:
        raise HTTPException(status_code=410, detail="This evidence was removed; its historical provenance remains available.")
    project_service.revise_project(db, project_service.get_project_or_404(db, evidence.project_id), "Evidence selection updated")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(evidence, field, value)
    return evidence


@diagnosis_router.delete("/evidence/{evidence_id}", status_code=204)
def delete_evidence(evidence_id: int, db: Session = Depends(get_db, scope="function")) -> None:
    evidence = db.get(Evidence, evidence_id)
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence not found.")
    if evidence.deleted_at is not None:
        raise HTTPException(status_code=410, detail="This evidence was removed; its historical provenance remains available.")
    active_extractions = (
        db.query(Job)
        .filter(Job.project_id == evidence.project_id, Job.kind == "evidence_extraction", Job.status.in_(["queued", "running"]))
        .all()
    )
    if any(json.loads(job.payload_json).get("evidence_id") == evidence.id for job in active_extractions):
        raise HTTPException(
            status_code=409, detail="Evidence processing is active. Wait or cancel the queued job before removing the file."
        )
    if evidence.file_path and Path(evidence.file_path).exists():
        base = project_dir(evidence.project_id, "evidence")
        if is_within_directory(str(base), evidence.file_path):
            delete_after_commit(db, Path(evidence.file_path))
    record_event(
        db,
        evidence.project_id,
        "evidence_removed",
        f"Evidence removed: {evidence.title}",
        related_entity_type="evidence",
        related_entity_id=evidence.id,
    )
    project_service.revise_project(db, project_service.get_project_or_404(db, evidence.project_id), "Evidence removed")
    from app.db.models.entities import CaptureItem

    for capture in db.query(CaptureItem).filter_by(evidence_id=evidence.id).all():
        capture.evidence_id = None
        capture.status = "review"
    evidence.deleted_at = datetime.now(UTC)
    evidence.file_path = None
    evidence.extracted_text = None
    evidence.include_in_ai_context = False


@diagnosis_router.post("/projects/{project_id}/diagnosis-context-preview", response_model=DiagnosisContextPreview)
def diagnosis_context_preview(
    project_id: int,
    payload: DiagnosisContextPreviewRequest | None = Body(default=None),
    db: Session = Depends(get_db, scope="function"),
) -> DiagnosisContextPreview:
    project = project_service.get_project_or_404(db, project_id)
    return preview_diagnosis(db, project, payload)


@diagnosis_router.post("/projects/{project_id}/diagnoses", response_model=DiagnosisOut, status_code=201)
async def create_diagnosis(
    project_id: int, payload: DiagnosisRequest | None = Body(default=None), db: Session = Depends(get_db, scope="function")
) -> DiagnosisOut:
    project = project_service.get_project_or_404(db, project_id)
    return await run_diagnosis(db, project, payload)


@diagnosis_router.post("/projects/{project_id}/diagnosis-jobs", response_model=JobOut, status_code=202)
def create_diagnosis_job(
    project_id: int, payload: DiagnosisRequest | None = Body(default=None), db: Session = Depends(get_db, scope="function")
) -> JobOut:
    project = project_service.get_project_or_404(db, project_id)
    if not can(WorkflowState(project.workflow_state), WorkflowEvent.DIAGNOSIS_REQUESTED):
        if project.workflow_state == WorkflowState.CHECKPOINT_SAVED.value:
            detail = "This project is saved as known good. Record a new symptom to reopen it before requesting another diagnosis."
        else:
            detail = "The project is not ready for diagnosis. Complete or cancel the current workflow step first."
        raise HTTPException(status_code=409, detail=detail)
    preview = preview_diagnosis(db, project, payload)
    if preview.transmission_required and (
        payload is None or not payload.approved_for_cloud or payload.preview_digest != preview.preview_digest
    ):
        raise HTTPException(status_code=409, detail="Review and approve the exact current context before queueing cloud diagnosis.")
    try:
        job = get_job_manager().create(db, "diagnosis", project_id, (payload or DiagnosisRequest()).model_dump())
    except JobQueueError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    return serialize_job(job)


@diagnosis_router.get("/projects/{project_id}/jobs", response_model=list[JobOut])
def list_project_jobs(project_id: int, db: Session = Depends(get_db, scope="function")) -> list[JobOut]:
    project_service.get_project_or_404(db, project_id)
    jobs = db.query(Job).filter(Job.project_id == project_id).order_by(Job.id.desc()).limit(50).all()
    return [serialize_job(job) for job in jobs]


@diagnosis_router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db, scope="function")) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return serialize_job(job)


@diagnosis_router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: int, db: Session = Depends(get_db, scope="function")) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    try:
        return serialize_job(get_job_manager().cancel(db, job))
    except JobQueueError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@diagnosis_router.post("/jobs/{job_id}/retry", response_model=JobOut, status_code=202)
def retry_job(job_id: int, db: Session = Depends(get_db, scope="function")) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    try:
        return serialize_job(get_job_manager().retry(db, job))
    except JobQueueError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@diagnosis_router.get("/projects/{project_id}/diagnoses", response_model=list[DiagnosisOut])
def list_diagnoses(project_id: int, db: Session = Depends(get_db, scope="function")) -> list[DiagnosisOut]:
    project_service.get_project_or_404(db, project_id)
    rows = db.query(Diagnosis).filter(Diagnosis.project_id == project_id).order_by(Diagnosis.created_at.desc()).all()
    return [serialize_diagnosis(row) for row in rows]


@diagnosis_router.get("/diagnoses/{diagnosis_id}", response_model=DiagnosisOut)
def get_diagnosis(diagnosis_id: int, db: Session = Depends(get_db, scope="function")) -> DiagnosisOut:
    diagnosis = db.get(Diagnosis, diagnosis_id)
    if diagnosis is None:
        raise HTTPException(status_code=404, detail="Diagnosis not found.")
    return serialize_diagnosis(diagnosis, include_context=True)


@diagnosis_router.post("/diagnoses/{diagnosis_id}/regenerate", response_model=DiagnosisOut, status_code=201)
async def regenerate_diagnosis(
    diagnosis_id: int,
    payload: DiagnosisRequest | None = Body(default=None),
    db: Session = Depends(get_db, scope="function"),
) -> DiagnosisOut:
    diagnosis = db.get(Diagnosis, diagnosis_id)
    if diagnosis is None:
        raise HTTPException(status_code=404, detail="Diagnosis not found.")
    project = project_service.get_project_or_404(db, diagnosis.project_id)
    request = payload or DiagnosisRequest(symptom_observation_id=diagnosis.symptom_observation_id)
    result = await run_diagnosis(db, project, request)
    diagnosis.status = "superseded"
    return result


@diagnosis_router.get("/evidence/{evidence_id}", response_model=EvidenceOut)
def evidence_metadata(evidence_id: int, db: Session = Depends(get_db, scope="function")) -> Evidence:
    evidence = db.get(Evidence, evidence_id)
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence not found.")
    return evidence
