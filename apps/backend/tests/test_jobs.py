from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import pytest

from app.core.config import get_settings
from app.db.models.entities import Job
from app.db.session import get_session_factory
from app.domain.mock_diagnosis import generate_mock_diagnosis
from app.schemas.contracts import DiagnosisResponse, DiagnosticContext
from app.services.diagnosis import service as diagnosis_service
from app.services.diagnosis.provider import DiagnosisProviderError, ProviderHealth
from app.services.jobs import JobManager, JobQueueError


def _symptom(client: Any, project_id: int) -> None:
    response = client.post(f"/api/v1/projects/{project_id}/observations", json={"type": "symptom", "content": "Display remains busy"})
    assert response.status_code == 201


def _wait(client: Any, job_id: int, states: set[str], timeout: float = 3.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job: dict[str, Any] = client.get(f"/api/v1/jobs/{job_id}").json()
        if job["status"] in states:
            return job
        time.sleep(0.01)
    raise AssertionError(f"job {job_id} did not reach {states}")


class SlowProvider:
    name = "slow-test"
    model = "slow-1"

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
        await asyncio.sleep(1)
        return DiagnosisResponse.model_validate(generate_mock_diagnosis(diagnostic_context.model_dump()))

    async def health(self) -> ProviderHealth:
        return ProviderHealth("ready", "test_ready", "ready", self.name, self.model)


class FailingProvider:
    name = "failing-test"
    model = "failing-1"

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
        raise DiagnosisProviderError("Provider temporarily unavailable.", code="provider_unavailable", retryable=True)

    async def health(self) -> ProviderHealth:
        return ProviderHealth("unavailable", "provider_unavailable", "unavailable", self.name, self.model)


def test_diagnosis_job_completes_and_persists_result(client: Any, project: Any) -> None:
    project_id = project["id"]
    _symptom(client, project_id)
    response = client.post(f"/api/v1/projects/{project_id}/diagnosis-jobs", json={})
    assert response.status_code == 202
    job = _wait(client, response.json()["id"], {"completed"})
    assert job["progress"] == 100
    assert job["result"]["diagnosis_id"] > 0
    assert job["attempts"] == 1
    assert client.get(f"/api/v1/projects/{project_id}/diagnoses").json()


def test_saved_checkpoint_requires_a_new_symptom_before_diagnosis(client: Any, project: Any) -> None:
    project_id = project["id"]
    _symptom(client, project_id)
    assert client.patch(f"/api/v1/projects/{project_id}", json={"status": "working"}).status_code == 200
    checkpoint = client.post(f"/api/v1/projects/{project_id}/checkpoints", json={"name": "Known good"})
    assert checkpoint.status_code == 201, checkpoint.text

    blocked = client.post(f"/api/v1/projects/{project_id}/diagnosis-jobs", json={})
    assert blocked.status_code == 409
    assert "Record a new symptom" in blocked.json()["detail"]
    assert not client.get(f"/api/v1/projects/{project_id}/jobs").json()

    _symptom(client, project_id)
    queued = client.post(f"/api/v1/projects/{project_id}/diagnosis-jobs", json={})
    assert queued.status_code == 202, queued.text
    assert _wait(client, queued.json()["id"], {"completed"})["status"] == "completed"


def test_running_job_can_be_cancelled_and_duplicate_is_bounded(client: Any, project: Any) -> None:
    project_id = project["id"]
    _symptom(client, project_id)
    diagnosis_service.set_provider_for_tests(SlowProvider())
    try:
        first = client.post(f"/api/v1/projects/{project_id}/diagnosis-jobs", json={})
        assert first.status_code == 202
        _wait(client, first.json()["id"], {"running"})
        duplicate = client.post(f"/api/v1/projects/{project_id}/diagnosis-jobs", json={})
        assert duplicate.status_code == 409
        cancelled = client.post(f"/api/v1/jobs/{first.json()['id']}/cancel")
        assert cancelled.status_code == 200
        final = _wait(client, first.json()["id"], {"cancelled"})
        assert final["error_code"] == "cancelled_by_user"
    finally:
        diagnosis_service.set_provider_for_tests(None)


def test_failed_job_has_safe_error_and_can_retry(client: Any, project: Any) -> None:
    project_id = project["id"]
    _symptom(client, project_id)
    diagnosis_service.set_provider_for_tests(FailingProvider())
    first = client.post(f"/api/v1/projects/{project_id}/diagnosis-jobs", json={}).json()
    failed = _wait(client, first["id"], {"failed"})
    assert failed["error_code"] == "provider_unavailable"
    assert "temporarily unavailable" in failed["error_message"]
    diagnosis_service.set_provider_for_tests(None)

    retried = client.post(f"/api/v1/jobs/{first['id']}/retry")
    assert retried.status_code == 202
    completed = _wait(client, first["id"], {"completed"})
    assert completed["attempts"] == 2


def test_integrity_job_completes(client: Any) -> None:
    response = client.post("/api/v1/integrity-check-jobs")
    assert response.status_code == 202
    job = _wait(client, response.json()["id"], {"completed"})
    assert job["result"] == {"integrity": "ok"}


def test_evidence_extraction_runs_as_persisted_job(client: Any, project: Any) -> None:
    response = client.post(
        f"/api/v1/projects/{project['id']}/evidence",
        data={"type": "serial_log", "title": "Compiler", "background": "true"},
        files={"file": ("compiler.log", b"error: BUSY pin mismatch\n", "text/plain")},
    )
    assert response.status_code == 201
    evidence_id = response.json()["id"]
    jobs = client.get(f"/api/v1/projects/{project['id']}/jobs").json()
    extraction = next(job for job in jobs if job["kind"] == "evidence_extraction")
    completed = _wait(client, extraction["id"], {"completed"})
    assert completed["result"] == {"evidence_id": evidence_id, "extraction_status": "complete"}
    evidence = next(item for item in client.get(f"/api/v1/projects/{project['id']}/evidence").json() if item["id"] == evidence_id)
    assert evidence["mime_type"] == "text/x-log"
    assert "BUSY pin mismatch" in evidence["extracted_text"]


def test_checkpoint_and_report_jobs_run_off_request_worker(client: Any, project: Any) -> None:
    project_id = project["id"]
    marked = client.patch(f"/api/v1/projects/{project_id}", json={"status": "working"})
    assert marked.status_code == 200
    checkpoint = client.post(f"/api/v1/projects/{project_id}/checkpoint-jobs", json={"name": "Background known good"})
    assert checkpoint.status_code == 202
    checkpoint_job = _wait(client, checkpoint.json()["id"], {"completed"})
    assert checkpoint_job["result"]["checkpoint_id"] > 0

    report = client.post(f"/api/v1/projects/{project_id}/report-jobs", json={"format": "both"})
    assert report.status_code == 202
    report_job = _wait(client, report.json()["id"], {"completed"})
    assert len(report_job["result"]["report_ids"]) == 2


def test_global_check_history_excludes_project_jobs_and_raw_failures(client: Any, project: Any) -> None:
    factory = get_session_factory()
    with factory() as db:
        db.add_all(
            [
                Job(
                    kind="integrity_check",
                    project_id=None,
                    status="failed",
                    payload_json='{"private":"SYNTHETIC_PRIVATE"}',
                    result_json='{"private":"SYNTHETIC_RAW"}',
                    error_code="private-error",
                    error_message="SYNTHETIC_PRIVATE_PATH",
                    attempts=1,
                    max_attempts=3,
                ),
                Job(
                    kind="integrity_check",
                    project_id=project["id"],
                    status="completed",
                    payload_json="{}",
                    result_json='{"integrity":"ok"}',
                    attempts=1,
                    max_attempts=3,
                ),
                Job(kind="diagnosis", project_id=None, status="failed", payload_json="{}", attempts=1, max_attempts=3),
            ]
        )
        db.commit()
    response = client.get("/api/v1/integrity-check-jobs")
    assert response.status_code == 200 and len(response.json()) == 1
    result = response.json()[0]
    assert result["project_id"] is None and result["kind"] == "integrity_check"
    assert result["result"] is None and result["error_code"] == "integrity_check_failed"
    assert "SYNTHETIC_PRIVATE" not in response.text and "SYNTHETIC_RAW" not in response.text
    check = client.post("/api/v1/integrity-check-jobs")
    assert check.status_code == 202
    completed = _wait(client, check.json()["id"], {"completed"})
    assert completed["result"] == {"integrity": "ok"}
    history = client.get("/api/v1/integrity-check-jobs").json()
    assert len(history) == 2 and history[0]["id"] == completed["id"]
    assert all(job["project_id"] == project["id"] for job in client.get(f"/api/v1/projects/{project['id']}/jobs").json())


def test_global_integrity_duplicate_is_rejected(client: Any) -> None:
    factory = get_session_factory()
    manager = JobManager(factory, get_settings())
    with factory() as db:
        first = manager.create(db, "integrity_check", None, {})
        assert first.status == "queued"
        with pytest.raises(JobQueueError, match="already active"):
            manager.create(db, "integrity_check", None, {})


def test_interrupted_global_check_and_legacy_diagnosis_require_explicit_new_request(client: Any, project: Any) -> None:
    factory = get_session_factory()
    ids = []
    with factory() as db:
        for kind, scope, payload, code in [
            ("integrity_check", None, {}, "integrity_check_interrupted"),
            ("diagnosis", project["id"], {}, "fresh_diagnosis_required"),
            ("diagnosis", project["id"], {"approved_for_cloud": True}, "fresh_cloud_approval_required"),
        ]:
            for status in ("queued", "running"):
                attempts = int(status == "running")
                job = Job(kind=kind, project_id=scope, status=status, payload_json=json.dumps(payload), attempts=attempts, max_attempts=3)
                db.add(job)
                db.flush()
                ids.append((job.id, attempts, code))
        db.commit()

    async def restart() -> None:
        manager = JobManager(factory, get_settings())
        await manager.start()
        try:
            assert manager.queue.empty()
            assert not manager.active
            with factory() as db:
                for jid, attempts, code in ids:
                    job = db.get(Job, jid)
                    assert job and job.status == "failed" and job.error_code == code and job.attempts == attempts
                    if job.kind == "diagnosis":
                        with pytest.raises(JobQueueError, match="cannot be replayed"):
                            manager.retry(db, job)
        finally:
            await manager.shutdown()

    asyncio.run(restart())
    assert all(
        j["status"] == "failed" and j["error_code"] == "integrity_check_interrupted"
        for j in client.get("/api/v1/integrity-check-jobs").json()
    )


def test_graceful_diagnosis_shutdown_never_requeues(client: Any, project: Any, monkeypatch: Any) -> None:
    factory = get_session_factory()
    with factory() as db:
        job = Job(kind="diagnosis", project_id=project["id"], status="running", payload_json="{}", attempts=1, max_attempts=3)
        db.add(job)
        db.commit()
        jid = job.id

    async def exercise() -> None:
        manager = JobManager(factory, get_settings())
        entered = asyncio.Event()

        async def waiting(*args: Any, **kwargs: Any) -> dict[str, Any]:
            entered.set()
            await asyncio.Future()
            return {}

        monkeypatch.setattr(manager, "_diagnosis", waiting)
        task = asyncio.create_task(manager._execute(jid))
        manager.active[jid] = task
        await asyncio.wait_for(entered.wait(), timeout=2)
        await manager.shutdown()

    asyncio.run(exercise())
    with factory() as db:
        job = db.get(Job, jid)
        assert job and job.status == "failed" and job.error_code == "fresh_diagnosis_required" and job.attempts == 1


def test_evidence_job_target_cancel_retry_and_removed_guard(client: Any, project: Any) -> None:
    from app.db.models.entities import Evidence
    from app.services.jobs import serialize_job

    project_id = project["id"]
    upload = client.post(
        f"/api/v1/projects/{project_id}/evidence",
        data={"type": "notes", "title": "Synthetic local evidence"},
        files={"file": ("test.txt", b"fixture only", "text/plain")},
    )
    assert upload.status_code == 201
    evidence_id = upload.json()["id"]
    factory = get_session_factory()
    manager = JobManager(factory, get_settings())
    with factory() as db:
        evidence = db.get(Evidence, evidence_id)
        assert evidence is not None
        evidence.extraction_status = "pending"
        job = Job(kind="evidence_extraction", project_id=project_id, status="queued", payload_json=json.dumps({"evidence_id": evidence_id}))
        db.add(job)
        db.commit()
        job_id = job.id
        assert serialize_job(job).evidence_id == evidence_id
    assert client.delete(f"/api/v1/evidence/{evidence_id}").status_code == 409
    with factory() as db:
        job = db.get(Job, job_id)
        assert job is not None
        manager.cancel(db, job)
        assert db.get(Evidence, evidence_id).extraction_status == "cancelled"
        manager.retry(db, job)
        assert db.get(Evidence, evidence_id).extraction_status == "pending"
        manager.cancel(db, job)
    assert client.delete(f"/api/v1/evidence/{evidence_id}").status_code == 204
    with factory() as db:
        job = db.get(Job, job_id)
        assert job is not None
        with pytest.raises(JobQueueError, match="removed"):
            manager.retry(db, job)
