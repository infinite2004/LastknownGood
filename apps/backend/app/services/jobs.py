"""Bounded persisted in-process job queue for local long-running work."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.db.migrations import database_path, verify_database_integrity
from app.db.models.entities import DiagnosisRequestReceipt, Evidence, Job, Project
from app.schemas.contracts import CheckpointCreate, DiagnosisRequest, FrozenDiagnosisJobPayload, JobOut

logger = logging.getLogger(__name__)
JobKind = Literal["diagnosis", "evidence_extraction", "checkpoint_archive", "report_export", "integrity_check"]
TERMINAL_STATES = {"completed", "failed", "cancelled"}


def _is_frozen_job(job: Job) -> bool:
    return job.kind == "diagnosis" and "frozen_submission" in json.loads(job.payload_json)


class JobQueueError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


def _evidence_target(job: Job) -> int | None:
    if job.kind != "evidence_extraction":
        return None
    target = json.loads(job.payload_json).get("evidence_id")
    return target if type(target) is int and target > 0 else None


def serialize_job(job: Job) -> JobOut:
    return JobOut(
        evidence_id=_evidence_target(job),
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
            active = db.query(Job).filter(Job.status.in_(["queued", "running"])).all()
            for job in active:
                if job.kind == "diagnosis":
                    job.status = "failed"
                    if _is_frozen_job(job):
                        job.error_code = "fresh_frozen_approval_required"
                        job.error_message = (
                            "The frozen diagnosis was interrupted. Review a fresh candidate and explicitly approve a new request."
                        )
                    elif json.loads(job.payload_json).get("approved_for_cloud"):
                        job.error_code = "fresh_cloud_approval_required"
                        job.error_message = "The cloud request may already have been sent. Review a fresh preview before resubmitting."
                    else:
                        job.error_code = "fresh_diagnosis_required"
                        job.error_message = "The diagnosis was interrupted. Review current context and submit a new diagnosis explicitly."
                    job.completed_at = datetime.now(UTC)
                    continue
                if job.kind == "integrity_check":
                    job.status = "failed"
                    job.error_code = "integrity_check_interrupted"
                    job.error_message = "The database check was interrupted. Run a new check to verify the current database."
                    job.completed_at = datetime.now(UTC)
                    continue
                if job.status != "running":
                    continue
                if job.kind == "evidence_extraction" and job.attempts < job.max_attempts:
                    job.status = "queued"
                    job.error_code = "interrupted"
                    job.error_message = "The app stopped while this job was running; it was queued again."
                else:
                    job.status = "failed"
                    job.error_code = "attempts_exhausted"
                    job.error_message = (
                        "This operation was interrupted. Review its artifacts before retrying; automatic duplicate writes were prevented."
                    )
                    job.completed_at = datetime.now(UTC)
                    target = db.get(Evidence, _evidence_target(job)) if _evidence_target(job) is not None else None
                    if target is not None and target.project_id == job.project_id and target.deleted_at is None:
                        target.extraction_status = "failed"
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

    def create(
        self,
        db: Session,
        kind: JobKind,
        project_id: int | None,
        payload: dict[str, Any],
        *,
        receipt: DiagnosisRequestReceipt | None = None,
    ) -> Job:
        active_count = db.query(Job).filter(Job.status.in_(["queued", "running"])).count()
        if active_count >= self.settings.job_queue_capacity:
            raise JobQueueError("The local job queue is full. Wait for a job to finish and retry.", status_code=429)
        if project_id is not None or kind == "integrity_check":
            duplicate = db.query(Job).filter(Job.project_id == project_id, Job.kind == kind, Job.status.in_(["queued", "running"])).first()
            if duplicate:
                raise JobQueueError(
                    f"A {kind.replace('_', ' ')} job is already active."
                    if project_id is None
                    else f"A {kind.replace('_', ' ')} job is already active for this project."
                )
        job = Job(
            kind=kind,
            project_id=project_id,
            status="queued",
            progress=0,
            payload_json=json.dumps(payload, sort_keys=True),
            attempts=0,
            max_attempts=1 if kind == "diagnosis" and "frozen_submission" in payload else self.settings.job_max_attempts,
            cancel_requested=False,
        )
        db.add(job)
        if receipt is not None:
            db.flush()
            receipt.reserved_job_id = job.id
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
        if job.status == "running" and job.kind != "diagnosis":
            raise JobQueueError(
                "This file operation is already writing verified data. Wait for it to finish; it cannot be safely cancelled mid-write."
            )
        active = self.active.get(job.id)
        if active and self.loop:
            self.loop.call_soon_threadsafe(active.cancel)
        job.cancel_requested = True
        if job.status == "queued":
            job.status = "cancelled"
            job.progress = 0
            job.completed_at = datetime.now(UTC)
            target_id = _evidence_target(job)
            target = db.get(Evidence, target_id) if target_id is not None else None
            if target is not None and target.project_id == job.project_id and target.deleted_at is None:
                target.extraction_status = "cancelled"
        db.commit()
        db.refresh(job)
        return job

    def retry(self, db: Session, job: Job) -> Job:
        if job.kind == "diagnosis" and job.error_code in {
            "fresh_diagnosis_required",
            "fresh_cloud_approval_required",
            "fresh_frozen_approval_required",
        }:
            raise JobQueueError("The interrupted diagnosis needs fresh context review and a new explicit request; it cannot be replayed.")
        if _is_frozen_job(job):
            raise JobQueueError(
                "Frozen diagnosis approval cannot be reused. Review a fresh candidate and explicitly approve a new request."
            )
        if job.kind == "diagnosis" and json.loads(job.payload_json).get("approved_for_cloud"):
            if self.settings.ai_provider != "mock":
                raise JobQueueError("Cloud approval cannot be reused for retry. Review a fresh context and submit a new diagnosis request.")
            local_payload = json.loads(job.payload_json)
            local_payload.update(approved_for_cloud=False, preview_digest=None, request_id=None)
            job.payload_json = json.dumps(local_payload, sort_keys=True)
        if job.status not in {"failed", "cancelled"}:
            raise JobQueueError("Only failed or cancelled jobs can be retried.")
        if job.attempts >= job.max_attempts:
            raise JobQueueError("This job exhausted its bounded retry attempts.")
        duplicate = (
            db.query(Job)
            .filter(Job.project_id == job.project_id, Job.kind == job.kind, Job.id != job.id, Job.status.in_(["queued", "running"]))
            .first()
        )
        if duplicate or db.query(Job).filter(Job.status.in_(["queued", "running"])).count() >= self.settings.job_queue_capacity:
            raise JobQueueError("Another matching job is active or the local queue is full. Wait and retry.")
        if job.kind == "evidence_extraction":
            target_id = _evidence_target(job)
            target = db.get(Evidence, target_id) if target_id is not None else None
            if target is None or target.project_id != job.project_id or target.deleted_at is not None or not target.file_path:
                raise JobQueueError("The evidence file is removed or no longer available.")
            target.extraction_status = "pending"
        else:
            target = None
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
            if target is not None:
                target.extraction_status = "failed"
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
                result = await self._diagnosis(project_id, payload, job_id=job_id)
            else:
                work = asyncio.create_task(asyncio.to_thread(self._sync_work, kind, project_id, {**payload, "_job_id": job_id}))
                try:
                    result = await asyncio.shield(work)
                except asyncio.CancelledError:
                    # Cancelling to_thread never stops the underlying writer.
                    # Drain it before closing SQLite or changing job state.
                    result = await work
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
                    if _is_frozen_job(job):
                        job.status = "failed" if self.stopping else "cancelled"
                        job.error_code = "fresh_frozen_approval_required"
                        job.error_message = "Frozen diagnosis interrupted or cancelled. Review a fresh candidate and approve a new request."
                        job.completed_at = datetime.now(UTC)
                    elif job.kind == "diagnosis" and self.stopping:
                        job.status = "failed"
                        is_cloud = json.loads(job.payload_json).get("approved_for_cloud")
                        job.error_code = "fresh_cloud_approval_required" if is_cloud else "fresh_diagnosis_required"
                        job.error_message = "The diagnosis was interrupted. Review a fresh preview and explicitly submit a new request."
                        job.completed_at = datetime.now(UTC)
                    else:
                        job.status = "queued" if self.stopping else "cancelled"
                        job.error_code = "interrupted" if self.stopping else "cancelled_by_user"
                        job.error_message = "The app stopped; this job will resume next launch." if self.stopping else "Cancelled by user."
                        job.completed_at = None if self.stopping else datetime.now(UTC)
                    db.commit()
            return {}
        except Exception as error:
            code = "job_failed"
            message = "The local job failed. Retry it or review the application log."
            if isinstance(error, ApplicationError):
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
                        if evidence is not None and evidence.project_id == job.project_id and evidence.deleted_at is None:
                            evidence.extraction_status = "failed"
                    db.commit()
            return {}

    async def _diagnosis(self, project_id: int | None, payload: dict[str, Any], *, job_id: int | None = None) -> dict[str, Any]:
        if project_id is None:
            raise JobQueueError("Diagnosis jobs require a project.")
        from app.services.diagnosis.service import run_diagnosis

        with self.factory() as db:
            project = db.get(Project, project_id)
            if project is None:
                raise ApplicationError(status_code=404, detail="Project not found.")
            frozen = None
            if "frozen_submission" in payload:
                if set(payload) != {"frozen_submission"}:
                    raise ApplicationError(status_code=409, detail="Invalid frozen diagnosis job payload.")
                frozen = FrozenDiagnosisJobPayload.model_validate(payload["frozen_submission"])
                result = await run_diagnosis(db, project, None, frozen_job=frozen, job_id=job_id)
            else:
                result = await run_diagnosis(db, project, DiagnosisRequest.model_validate(payload))
            result_data: dict[str, Any] = {"diagnosis_id": result.id, "proposed_experiment_id": result.proposed_experiment_id}
            if frozen is not None:
                result_data.update(conversation_id=frozen.conversation_id, context_version_id=frozen.context_version_id)
            self._commit_result(db, job_id, result_data)
            return result_data

    def _sync_work(self, kind: str, project_id: int | None, payload: dict[str, Any]) -> dict[str, Any]:
        if kind == "integrity_check":
            verify_database_integrity(database_path(self.settings))
            return {"integrity": "ok"}
        if kind == "evidence_extraction":
            from app.services.evidence_extraction import EvidenceExtractionError, extract_evidence, validate_evidence_extension

            evidence_id = int(payload["evidence_id"])
            with self.factory() as db:
                evidence = db.get(Evidence, evidence_id)
                if evidence is None or evidence.project_id != project_id or evidence.deleted_at is not None or not evidence.file_path:
                    raise ApplicationError(status_code=404, detail="Evidence file not found.")
                path = Path(evidence.file_path)
                try:
                    detected, text, status, metadata = extract_evidence(path, path.name, evidence.mime_type, self.settings)
                    validate_evidence_extension(path.name, detected)
                except EvidenceExtractionError as error:
                    raise ApplicationError(status_code=error.status_code, detail=str(error)) from error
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
                raise ApplicationError(status_code=404, detail="Project not found.")
            if kind == "checkpoint_archive":
                from app.services.checkpoints import create_checkpoint

                checkpoint = create_checkpoint(db, project, CheckpointCreate.model_validate(payload))
                result_data = {"checkpoint_id": checkpoint.id}
                self._commit_result(db, payload.get("_job_id"), result_data)
                return result_data
            if kind == "report_export":
                from app.services.reports import create_reports

                reports = create_reports(db, project, str(payload["format"]))
                report_data = {"report_ids": [report.id for report in reports]}
                self._commit_result(db, payload.get("_job_id"), report_data)
                return report_data
        raise JobQueueError("Unsupported job kind.")

    @staticmethod
    def _commit_result(db: Session, job_id: int | None, result: dict[str, Any]) -> None:
        # Operation rows and durable job result are one SQLite transaction.
        # A crash cannot leave a committed checkpoint/diagnosis with a running
        # job that later repeats that operation automatically.
        job = db.get(Job, job_id) if job_id is not None else None
        if job is not None:
            job.status = "completed"
            job.progress = 100
            job.result_json = json.dumps(result, sort_keys=True)
            job.completed_at = datetime.now(UTC)
        db.commit()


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
