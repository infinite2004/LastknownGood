from __future__ import annotations

import asyncio
import time
from typing import Any

from app.domain.mock_diagnosis import generate_mock_diagnosis
from app.schemas.contracts import DiagnosisResponse, DiagnosticContext
from app.services.diagnosis import service as diagnosis_service
from app.services.diagnosis.provider import DiagnosisProviderError, ProviderHealth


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
