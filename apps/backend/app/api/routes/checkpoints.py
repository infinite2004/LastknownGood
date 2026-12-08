"""API routes, /api/v1. Routers are grouped per concern and mounted in main."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.entities import (
    Checkpoint,
    Report,
)
from app.db.session import get_db
from app.schemas.contracts import (
    CheckpointCompareRequest,
    CheckpointCreate,
    CheckpointExtractRequest,
    CheckpointOut,
    CheckpointRestoreDryRunRequest,
    JobOut,
    ReportCreateRequest,
    ReportOut,
)
from app.services import checkpoints as checkpoint_service
from app.services import projects as project_service
from app.services import reports as report_service
from app.services.diagnostics import create_diagnostics_bundle
from app.services.downloads import prepare_download
from app.services.full_recovery import export_full_data
from app.services.jobs import JobQueueError, get_job_manager, serialize_job

checkpoints_router = APIRouter(tags=["checkpoints"])


@checkpoints_router.get("/projects/{project_id}/checkpoints", response_model=list[CheckpointOut])
def list_checkpoints(project_id: int, db: Session = Depends(get_db, scope="function")) -> list[CheckpointOut]:
    project_service.get_project_or_404(db, project_id)
    rows = db.query(Checkpoint).filter(Checkpoint.project_id == project_id).order_by(Checkpoint.created_at.desc()).all()
    return [checkpoint_service.serialize_checkpoint(row) for row in rows]


@checkpoints_router.post("/projects/{project_id}/checkpoints", response_model=CheckpointOut, status_code=201)
def create_checkpoint(project_id: int, payload: CheckpointCreate, db: Session = Depends(get_db, scope="function")) -> CheckpointOut:
    project = project_service.get_project_or_404(db, project_id)
    checkpoint = checkpoint_service.create_checkpoint(db, project, payload)
    return checkpoint_service.serialize_checkpoint(checkpoint, include_snapshot=True)


@checkpoints_router.post("/projects/{project_id}/checkpoint-jobs", response_model=JobOut, status_code=202)
def create_checkpoint_job(project_id: int, payload: CheckpointCreate, db: Session = Depends(get_db, scope="function")) -> JobOut:
    project_service.get_project_or_404(db, project_id)
    try:
        return serialize_job(get_job_manager().create(db, "checkpoint_archive", project_id, payload.model_dump()))
    except JobQueueError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@checkpoints_router.get("/checkpoints/{checkpoint_id}", response_model=CheckpointOut)
def get_checkpoint(checkpoint_id: int, db: Session = Depends(get_db, scope="function")) -> CheckpointOut:
    checkpoint = db.get(Checkpoint, checkpoint_id)
    if checkpoint is None:
        raise HTTPException(status_code=404, detail="Checkpoint not found.")
    return checkpoint_service.serialize_checkpoint(checkpoint, include_snapshot=True)


@checkpoints_router.get("/checkpoints/{checkpoint_id}/download")
def download_checkpoint(checkpoint_id: int, db: Session = Depends(get_db, scope="function")) -> StreamingResponse:
    checkpoint = db.get(Checkpoint, checkpoint_id)
    if checkpoint is None:
        raise HTTPException(status_code=404, detail="Checkpoint not found.")
    if not checkpoint.firmware_archive_path or not Path(checkpoint.firmware_archive_path).exists():
        raise HTTPException(status_code=404, detail="This checkpoint has no firmware archive on disk.")
    return prepare_download(
        Path(checkpoint.firmware_archive_path),
        get_settings().data_dir,
        checksum=json.loads(checkpoint.snapshot_json).get("archive_file_sha256"),
        archive=True,
    )


@checkpoints_router.post(
    "/checkpoints/{checkpoint_id}/restore-dry-run",
    deprecated=True,
    description="Legacy extraction operation (not a read-only preview). Prefer restore-preview and explicitly approved restore-extract.",
)
def restore_checkpoint_dry_run(
    checkpoint_id: int,
    response: Response,
    payload: CheckpointRestoreDryRunRequest,
    db: Session = Depends(get_db, scope="function"),
) -> dict[str, Any]:
    checkpoint = db.get(Checkpoint, checkpoint_id)
    if checkpoint is None:
        raise HTTPException(status_code=404, detail="Checkpoint not found.")
    response.headers["Deprecation"] = "true"
    return checkpoint_service.restore_dry_run(db, checkpoint, Path(payload.destination))


@checkpoints_router.post("/checkpoints/compare")
def compare_checkpoints(payload: CheckpointCompareRequest, db: Session = Depends(get_db, scope="function")) -> dict[str, Any]:
    return checkpoint_service.compare(db, payload.left_checkpoint_id, payload.right_checkpoint_id)


@checkpoints_router.post("/projects/{project_id}/reports", response_model=list[ReportOut], status_code=201)
def create_report(project_id: int, payload: ReportCreateRequest, db: Session = Depends(get_db, scope="function")) -> list[Report]:
    project = project_service.get_project_or_404(db, project_id)
    return report_service.create_reports(db, project, payload.format)


@checkpoints_router.post("/projects/{project_id}/report-jobs", response_model=JobOut, status_code=202)
def create_report_job(project_id: int, payload: ReportCreateRequest, db: Session = Depends(get_db, scope="function")) -> JobOut:
    project_service.get_project_or_404(db, project_id)
    try:
        return serialize_job(get_job_manager().create(db, "report_export", project_id, payload.model_dump()))
    except JobQueueError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@checkpoints_router.post("/integrity-check-jobs", response_model=JobOut, status_code=202)
def create_integrity_check_job(db: Session = Depends(get_db, scope="function")) -> JobOut:
    try:
        return serialize_job(get_job_manager().create(db, "integrity_check", None, {}))
    except JobQueueError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error


@checkpoints_router.get("/reports/{report_id}", response_model=ReportOut)
def get_report(report_id: int, db: Session = Depends(get_db, scope="function")) -> Report:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    return report


@checkpoints_router.get("/reports/{report_id}/download")
def download_report(report_id: int, db: Session = Depends(get_db, scope="function")) -> StreamingResponse:
    report = db.get(Report, report_id)
    if report is None or not Path(report.file_path).exists():
        raise HTTPException(status_code=404, detail="Report file not found on disk. Export it again.")
    return prepare_download(Path(report.file_path), get_settings().data_dir, checksum=report.checksum)


@checkpoints_router.post("/data-exports", status_code=201)
def create_full_data_export() -> dict[str, Any]:
    result = export_full_data()
    return {"filename": Path(str(result["archive"])).name, "sha256": result["sha256"], "manifest": result["manifest"]}


@checkpoints_router.get("/data-exports/{filename}/download")
def download_full_data_export(
    filename: str, expected_sha256: str | None = Query(default=None, pattern=r"^[a-f0-9]{64}$")
) -> StreamingResponse:
    if Path(filename).name != filename or not filename.startswith("LastKnownGood-export-") or not filename.endswith(".zip"):
        raise HTTPException(status_code=400, detail="Invalid export filename.")
    path = get_settings().data_dir / "exports" / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Full-data export not found.")
    return prepare_download(
        path, get_settings().data_dir, checksum=expected_sha256, filename=filename, media_type="application/zip", archive=True
    )


@checkpoints_router.post("/diagnostics", status_code=201)
def create_diagnostics() -> dict[str, Any]:
    return create_diagnostics_bundle()


@checkpoints_router.get("/diagnostics/{filename}/download")
def download_diagnostics(filename: str, expected_sha256: str | None = Query(default=None, pattern=r"^[a-f0-9]{64}$")) -> StreamingResponse:
    if Path(filename).name != filename or not filename.startswith("LastKnownGood-diagnostics-") or not filename.endswith(".zip"):
        raise HTTPException(status_code=400, detail="Invalid diagnostics filename.")
    path = get_settings().data_dir / "exports" / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Diagnostics bundle not found.")
    return prepare_download(
        path, get_settings().data_dir, checksum=expected_sha256, filename=filename, media_type="application/zip", archive=True
    )


@checkpoints_router.post("/checkpoints/{checkpoint_id}/restore-preview")
def checkpoint_restore_preview(
    checkpoint_id: int, payload: CheckpointRestoreDryRunRequest, db: Session = Depends(get_db, scope="function")
) -> dict[str, Any]:
    checkpoint = db.get(Checkpoint, checkpoint_id)
    if checkpoint is None:
        raise HTTPException(status_code=404, detail="Checkpoint not found.")
    return checkpoint_service.preview_restore(db, checkpoint, Path(payload.destination))


@checkpoints_router.post("/checkpoints/{checkpoint_id}/restore-extract")
def checkpoint_restore_extract(
    checkpoint_id: int, payload: CheckpointExtractRequest, db: Session = Depends(get_db, scope="function")
) -> dict[str, Any]:
    checkpoint = db.get(Checkpoint, checkpoint_id)
    if checkpoint is None:
        raise HTTPException(status_code=404, detail="Checkpoint not found.")
    preview = checkpoint_service.preview_restore(db, checkpoint, Path(payload.destination))
    if not payload.approved or preview["archive_file_sha256"] != payload.archive_file_sha256:
        raise HTTPException(status_code=409, detail="Review and approve the current archive before extraction.")
    return checkpoint_service.restore_dry_run(db, checkpoint, Path(payload.destination))
