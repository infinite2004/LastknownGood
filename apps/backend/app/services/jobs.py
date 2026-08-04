"""Bounded persisted in-process job queue for local long-running work."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

from fastapi import HTTPException
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.migrations import database_path, verify_database_integrity
from app.db.models.entities import Evidence, Job, Project
from app.schemas.contracts import CheckpointCreate, DiagnosisRequest, JobOut

logger = logging.getLogger(__name__)
JobKind = Literal["diagnosis", "evidence_extraction", "checkpoint_archive", "report_export", "integrity_check"]
TERMINAL_STATES = {"completed", "failed", "cancelled"}


class JobQueueError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


def serialize_job(job: Job) -> JobOut:
    return JobOut(
        id=job.id,
        kind=job.kind,
        project_id=job.project_id,
        status=cast(Any, job.status),
        progress=job.progress,
        result=json.loads(job.result_json) if job.result_json else None,
        error_code=job.error_code,
        error_message=job.error_message,
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        cancel_requested=job.cancel_requested,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        updated_at=job.updated_at,
    )


class JobManager:
    def __init__(self, factory: sessionmaker[Session], settings: Settings) -> None:
        self.factory = factory
        self.settings = settings
        self.queue: asyncio.Queue[int] = asyncio.Queue(maxsize=settings.job_queue_capacity)
        self.workers: list[asyncio.Task[None]] = []
        self.active: dict[int, asyncio.Task[dict[str, Any]]] = {}
        self.stopping = False
        self.loop: asyncio.AbstractEventLoop | None = None

    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()
        with self.factory() as db:
            running = db.query(Job).filter(Job.status == "running").all()
            for job in running:
                if job.attempts < job.max_attempts:
                    job.status = "queued"
                    job.error_code = "interrupted"
                    job.error_message = "The app stopped while this job was running; it was queued again."
                else:
                    job.status = "failed"
                    job.error_code = "attempts_exhausted"
                    job.error_message = "The job was interrupted and exhausted its bounded attempts."
                    job.completed_at = datetime.now(UTC)
            db.commit()
            queued = db.query(Job.id).filter(Job.status == "queued").order_by(Job.id).limit(self.settings.job_queue_capacity).all()
        for (job_id,) in queued:
            self.queue.put_nowait(job_id)
        self.workers = [
            asyncio.create_task(self._worker(), name=f"lkg-job-worker-{index}") for index in range(self.settings.job_worker_count)
        ]

    async def shutdown(self) -> None:
        self.stopping = True
        for task in list(self.active.values()):
            task.cancel()
        if self.active:
            await asyncio.gather(*self.active.values(), return_exceptions=True)
        for worker in self.workers:
            worker.cancel()
        if self.workers:
            await asyncio.gather(*self.workers, return_exceptions=True)
        self.workers.clear()
        self.active.clear()

    def create(self, db: Session, kind: JobKind, project_id: int | None, payload: dict[str, Any]) -> Job:
        active_count = db.query(Job).filter(Job.status.in_(["queued", "running"])).count()
        if active_count >= self.settings.job_queue_capacity:
            raise JobQueueError("The local job queue is full. Wait for a job to finish and retry.", status_code=429)
        if project_id is not None:
            duplicate = db.query(Job).filter(Job.project_id == project_id, Job.kind == kind, Job.status.in_(["queued", "running"])).first()
            if duplicate:
                raise JobQueueError(f"A {kind.replace('_', ' ')} job is already active for this project.")
        job = Job(
            kind=kind,
            project_id=project_id,
            status="queued",
            progress=0,
            payload_json=json.dumps(payload, sort_keys=True),
            attempts=0,
            max_attempts=self.settings.job_max_attempts,
            cancel_requested=False,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        try:
            self.queue.put_nowait(job.id)
        except asyncio.QueueFull as error:
            job.status = "failed"
            job.error_code = "queue_full"
            job.error_message = "The local job queue filled before the job could start."
            job.completed_at = datetime.now(UTC)
            db.commit()
            raise JobQueueError(job.error_message, status_code=429) from error
        return job

    def cancel(self, db: Session, job: Job) -> Job:
        if job.status in TERMINAL_STATES:
            raise JobQueueError("Only queued or running jobs can be cancelled.")
        active = self.active.get(job.id)
        if active and self.loop:
            self.loop.call_soon_threadsafe(active.cancel)
        job.cancel_requested = True
        if job.status == "queued":
            job.status = "cancelled"
            job.progress = 0
            job.completed_at = datetime.now(UTC)
        db.commit()
        db.refresh(job)
        return job

    def retry(self, db: Session, job: Job) -> Job:
        if job.status not in {"failed", "cancelled"}:
            raise JobQueueError("Only failed or cancelled jobs can be retried.")
        if job.attempts >= job.max_attempts:
            raise JobQueueError("This job exhausted its bounded retry attempts.")
        job.status = "queued"
        job.progress = 0
        job.cancel_requested = False
        job.error_code = None
        job.error_message = None
        job.completed_at = None
        db.commit()
        try:
            self.queue.put_nowait(job.id)
        except asyncio.QueueFull as error:
            job.status = "failed"
            job.error_code = "queue_full"
            job.error_message = "The local job queue is full."
            db.commit()
            raise JobQueueError(job.error_message, status_code=429) from error
        db.refresh(job)
        return job

    async def _worker(self) -> None:
        while True:
            job_id = await self.queue.get()
            try:
                with self.factory() as db:
                    job = db.get(Job, job_id)
                    if job is None or job.status != "queued" or job.cancel_requested:
                        continue
                    job.status = "running"
                    job.progress = 5
                    job.attempts += 1
                    job.started_at = datetime.now(UTC)
                    db.commit()
                task = asyncio.create_task(self._execute(job_id), name=f"lkg-job-{job_id}")
                self.active[job_id] = task
                await task
            finally:
                self.active.pop(job_id, None)
                self.queue.task_done()

    async def _execute(self, job_id: int) -> dict[str, Any]:
        try:
            with self.factory() as db:
                job = db.get(Job, job_id)
                if job is None:
                    return {}
                kind = job.kind
                project_id = job.project_id
                payload = json.loads(job.payload_json)
            if kind == "diagnosis":
                result = await self._diagnosis(project_id, payload)
            else:
                result = await asyncio.to_thread(self._sync_work, kind, project_id, payload)
            with self.factory() as db:
                job = db.get(Job, job_id)
                if job is not None:
                    job.status = "completed"
                    job.progress = 100
                    job.result_json = json.dumps(result, sort_keys=True)
                    job.completed_at = datetime.now(UTC)
                    db.commit()
            return result
        except asyncio.CancelledError:
            with self.factory() as db:
                job = db.get(Job, job_id)
                if job is not None:
                    job.status = "queued" if self.stopping else "cancelled"
                    job.error_code = "interrupted" if self.stopping else "cancelled_by_user"
                    job.error_message = "The app stopped; this job will resume next launch." if self.stopping else "Cancelled by user."
                    job.completed_at = None if self.stopping else datetime.now(UTC)
                    db.commit()
            return {}
        except Exception as error:
            code = "job_failed"
            message = "The local job failed. Retry it or review the application log."
            if isinstance(error, HTTPException):
                code = (error.headers or {}).get("X-LKG-Error-Code", f"http_{error.status_code}")
                message = str(error.detail)
            logger.warning("Job %s failed (%s)", job_id, code)
            with self.factory() as db:
                job = db.get(Job, job_id)
                if job is not None:
                    job.status = "failed"
                    job.error_code = code
                    job.error_message = message
                    job.completed_at = datetime.now(UTC)
                    if job.kind == "evidence_extraction":
                        evidence_id = json.loads(job.payload_json).get("evidence_id")
                        evidence = db.get(Evidence, evidence_id) if isinstance(evidence_id, int) else None
                        if evidence is not None:
                            evidence.extraction_status = "failed"
                    db.commit()
            return {}

    async def _diagnosis(self, project_id: int | None, payload: dict[str, Any]) -> dict[str, Any]:
        if project_id is None:
            raise JobQueueError("Diagnosis jobs require a project.")
        from app.services.diagnosis.service import run_diagnosis

        with self.factory() as db:
            project = db.get(Project, project_id)
            if project is None:
                raise HTTPException(status_code=404, detail="Project not found.")
            result = await run_diagnosis(db, project, DiagnosisRequest.model_validate(payload))
            db.commit()
            return {"diagnosis_id": result.id, "proposed_experiment_id": result.proposed_experiment_id}

    def _sync_work(self, kind: str, project_id: int | None, payload: dict[str, Any]) -> dict[str, Any]:
        if kind == "integrity_check":
            verify_database_integrity(database_path(self.settings))
            return {"integrity": "ok"}
        if kind == "evidence_extraction":
            from app.services.evidence_extraction import extract_evidence, validate_evidence_extension

            evidence_id = int(payload["evidence_id"])
            with self.factory() as db:
                evidence = db.get(Evidence, evidence_id)
                if evidence is None or not evidence.file_path:
                    raise HTTPException(status_code=404, detail="Evidence file not found.")
                path = Path(evidence.file_path)
                detected, text, status, metadata = extract_evidence(path, path.name, evidence.mime_type, self.settings)
                validate_evidence_extension(path.name, detected)
                prior = evidence.extraction_metadata
                metadata.update(
                    {
                        "original_bytes": path.stat().st_size,
                        "claimed_mime_type": prior.get("claimed_mime_type"),
                        "detected_mime_type": detected,
                        "validated_extension": path.suffix.lower(),
                        "limits": {
                            "characters": self.settings.max_evidence_extracted_characters,
                            "lines": self.settings.max_evidence_extracted_lines,
                            "pdf_pages": self.settings.max_evidence_pdf_pages,
                        },
                    }
                )
                evidence.mime_type = detected
                evidence.extracted_text = text
                evidence.extraction_status = status
                evidence.extraction_metadata_json = json.dumps(metadata, sort_keys=True)
                db.commit()
                return {"evidence_id": evidence.id, "extraction_status": status}
        if project_id is None:
            raise JobQueueError("This job requires a project.")
        with self.factory() as db:
            project = db.get(Project, project_id)
            if project is None:
                raise HTTPException(status_code=404, detail="Project not found.")
            if kind == "checkpoint_archive":
                from app.services.checkpoints import create_checkpoint

                checkpoint = create_checkpoint(db, project, CheckpointCreate.model_validate(payload))
                db.commit()
                return {"checkpoint_id": checkpoint.id}
            if kind == "report_export":
                from app.services.reports import create_reports

                reports = create_reports(db, project, str(payload["format"]))
                db.commit()
                return {"report_ids": [report.id for report in reports]}
        raise JobQueueError("Unsupported job kind.")


_manager: JobManager | None = None


async def start_job_manager(factory: sessionmaker[Session], settings: Settings | None = None) -> JobManager:
    global _manager
    _manager = JobManager(factory, settings or get_settings())
    await _manager.start()
    return _manager


async def shutdown_job_manager() -> None:
    global _manager
    manager, _manager = _manager, None
    if manager:
        await manager.shutdown()


def get_job_manager() -> JobManager:
    if _manager is None:
        raise RuntimeError("The local job manager is not running.")
    return _manager
