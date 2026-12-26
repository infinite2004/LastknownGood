"""Explicit approved frozen diagnosis jobs: local fixtures only, no provider network."""

from __future__ import annotations

import asyncio
import json
import threading
from typing import Any

from app.core.config import get_settings
from app.db.models.entities import Diagnosis, DiagnosisRequestReceipt, Job
from app.db.session import get_session_factory
from app.domain.mock_diagnosis import generate_mock_diagnosis
from app.schemas.contracts import CandidateDiagnosticContext, DiagnosisResponse, DiagnosticContext
from app.services.diagnosis import service as diagnosis_service
from app.services.diagnosis.outbound_candidate import frozen_request_key
from app.services.jobs import JobManager
from tests.test_assistant_outbound_candidate import (
    _candidate,
    _context_version,
    _conversation,
    _create_project,
    _image_evidence,
    _message,
    _symptom,
)
from tests.test_jobs import _wait


def _setup(client: Any, project: Any, *, request_id: str = "synthetic-request-0001") -> tuple[str, dict[str, Any], dict[str, Any]]:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id)
    message = _message(client, project_id, conversation["id"], "Synthetic password=not-real note.")
    image = _image_evidence(client, project_id, "synthetic-bench")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [image["id"]])
    preview = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert preview.status_code == 200, preview.text
    path = f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/context-versions/{version['id']}/diagnosis-jobs"
    body = {
        "symptom_observation_id": symptom["id"],
        "include_serial": False,
        "request_id": request_id,
        "approved": True,
        "candidate_approval_digest": preview.json()["candidate_approval_digest"],
    }
    return path, body, {"conversation": conversation, "version": version, "image": image, "preview": preview.json()}


class ReceiptCheckingProvider:
    name = "mock"
    model = "mock-diagnosis-1"

    def __init__(self, project_id: int, request_id: str, digest: str, *, slow: bool = False):
        self.project_id = project_id
        self.request_id = request_id
        self.digest = digest
        self.slow = slow
        self.calls = 0
        self.context: CandidateDiagnosticContext | None = None

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
        self.calls += 1
        assert isinstance(diagnostic_context, CandidateDiagnosticContext)
        self.context = diagnostic_context
        with get_session_factory()() as db:
            receipt = db.get(DiagnosisRequestReceipt, frozen_request_key(self.project_id, self.request_id))
            assert receipt is not None and receipt.context_digest == self.digest and receipt.diagnosis_id is None
            assert receipt.reserved_job_id is not None and receipt.dispatch_claimed_at is not None
            assert db.query(Job).filter_by(project_id=self.project_id, status="running").count() == 1
        if self.slow:
            await asyncio.sleep(3)
        return DiagnosisResponse.model_validate(generate_mock_diagnosis(diagnostic_context.model_dump()))


def test_frozen_job_requires_exact_explicit_consent_and_persists_receipt_and_result(client: Any, project: Any) -> None:
    project_id = project["id"]
    path, body, fixture = _setup(client, project)
    provider = ReceiptCheckingProvider(project_id, body["request_id"], body["candidate_approval_digest"])
    diagnosis_service.set_provider_for_tests(provider)
    try:
        assert client.post(path, json={**body, "approved": False}).status_code == 409
        assert client.post(path, json={**body, "approved": 1}).status_code == 422
        assert client.post(path, json={**body, "candidate_approval_digest": fixture["preview"]["local_review_digest"]}).status_code == 409
        assert client.post(path, json={**body, "candidate_approval_digest": "0" * 64}).status_code == 409
        assert client.post(path, json={**body, "include_serial": True}).status_code == 409
        assert client.post(path, json={**body, "included_evidence_ids": []}).status_code == 422
        other = _create_project(client, "Other project")
        assert client.post(path.replace(f"/projects/{project_id}/", f"/projects/{other['id']}/"), json=body).status_code == 404
        assert provider.calls == 0
        with get_session_factory()() as db:
            assert db.query(DiagnosisRequestReceipt).count() == 0
        accepted = client.post(path, json=body)
        assert accepted.status_code == 202, accepted.text
        job_id = accepted.json()["id"]
        job = _wait(client, job_id, {"completed", "failed"})
        assert job["status"] == "completed", job
        assert job["attempts"] == job["max_attempts"] == 1
        assert job["result"]["context_version_id"] == fixture["version"]["id"]
        assert job["result"]["conversation_id"] == fixture["conversation"]["id"]
        assert provider.calls == 1 and provider.context is not None
        assert provider.context.model_dump() == fixture["preview"]["context"]
        assert provider.context.image_attachments[0].evidence_id == fixture["image"]["id"]
        assert "not-real" not in provider.context.model_dump_json()
        result = client.get(f"/api/v1/diagnoses/{job['result']['diagnosis_id']}").json()
        assert result["input_context"]["frozen_user_context"] == fixture["preview"]["context"]["frozen_user_context"]
        with get_session_factory()() as db:
            receipt = db.get(DiagnosisRequestReceipt, frozen_request_key(project_id, body["request_id"]))
            assert receipt is not None and receipt.diagnosis_id == job["result"]["diagnosis_id"]
            assert db.query(DiagnosisRequestReceipt).count() == 1
        assert client.post(path, json=body).status_code == 409
        assert client.post(f"/api/v1/jobs/{job_id}/retry").status_code == 409
        assert provider.calls == 1
    finally:
        diagnosis_service.set_provider_for_tests(None)


def test_workspace_provenance_keeps_tombstone_and_scopes_unreviewed_citations(client: Any, project: Any) -> None:
    pid = project["id"]
    path, body, fixture = _setup(client, project)
    accepted = client.post(path, json=body)
    assert accepted.status_code == 202, accepted.text
    job = _wait(client, accepted.json()["id"], {"completed", "failed"})
    assert job["status"] == "completed", job
    image_id = fixture["image"]["id"]
    other = _create_project(client, "Synthetic other project")
    foreign = _image_evidence(client, other["id"], "Foreign private fixture")
    unreviewed = _image_evidence(client, pid, "Excluded from frozen review", index=1)
    # Seed anomalous historical citation IDs to guard the read boundary, not an actual provider output.
    with get_session_factory()() as db:
        row = db.get(Diagnosis, job["result"]["diagnosis_id"])
        assert row is not None and row.hypotheses
        row.hypotheses[0].grounding_json = json.dumps(
            {
                "supporting_evidence_ids": [image_id, foreign["id"], 999999],
                "contradicting_evidence_ids": [unreviewed["id"]],
                "uncertainties": [],
            }
        )
        db.commit()
    state = client.get(f"/api/v1/projects/{pid}/state").json()
    provenance = state["diagnosis_provenance"]
    assert provenance["diagnosis_id"] == job["result"]["diagnosis_id"]
    assert provenance["job_id"] == job["id"]
    assert provenance["conversation_id"] == fixture["conversation"]["id"]
    assert provenance["context_version_id"] == fixture["version"]["id"]
    assert provenance["context_version_digest"] == fixture["version"]["digest"]
    assert provenance["reviewed_revision"] < provenance["current_revision"]
    refs = {item["evidence_id"]: item for item in provenance["citations"]}
    assert refs[image_id]["reviewed"] and refs[image_id]["availability"] == "current"
    assert refs[image_id]["checksum_matches_review"] is True
    for item_id in [foreign["id"], unreviewed["id"], 999999]:
        assert refs[item_id]["availability"] == "unavailable"
        assert not refs[item_id]["reviewed"] and refs[item_id]["title"] is None
    assert "Foreign private fixture" not in json.dumps(provenance)
    assert "file_path" not in json.dumps(provenance)
    assert "extracted_text" not in json.dumps(provenance)
    assert client.delete(f"/api/v1/evidence/{image_id}").status_code == 204
    after = client.get(f"/api/v1/projects/{pid}/state").json()["diagnosis_provenance"]
    tombstone = next(item for item in after["citations"] if item["evidence_id"] == image_id)
    assert tombstone["availability"] == "removed" and tombstone["deleted_at"]
    assert tombstone["checksum"] == refs[image_id]["checksum"]
    assert not tombstone["currently_included"]
    assert client.get(f"/api/v1/evidence/{image_id}/content").status_code == 410
    assert client.get(f"/api/v1/projects/{other['id']}/state").json()["diagnosis_provenance"] is None


def test_frozen_job_rechecks_evidence_after_queue_before_provider_dispatch(client: Any, project: Any, monkeypatch: Any) -> None:
    path, body, fixture = _setup(client, project)
    provider = ReceiptCheckingProvider(project["id"], body["request_id"], body["candidate_approval_digest"])
    diagnosis_service.set_provider_for_tests(provider)
    entered = threading.Event()
    release = threading.Event()
    original = JobManager._diagnosis

    async def paused(self: JobManager, *args: Any, **kwargs: Any) -> Any:
        entered.set()
        for _ in range(400):
            if release.is_set():
                return await original(self, *args, **kwargs)
            await asyncio.sleep(0.01)
        raise AssertionError("Test did not release job")

    monkeypatch.setattr(JobManager, "_diagnosis", paused)
    try:
        accepted = client.post(path, json=body)
        assert accepted.status_code == 202, accepted.text
        assert entered.wait(3)
        assert client.patch(f"/api/v1/evidence/{fixture['image']['id']}", json={"include_in_ai_context": False}).status_code == 200
        release.set()
        failed = _wait(client, accepted.json()["id"], {"failed"})
        assert "eligible" in failed["error_message"]
        assert provider.calls == 0
        assert client.post(f"/api/v1/jobs/{failed['id']}/retry").status_code == 409
        with get_session_factory()() as db:
            assert db.query(DiagnosisRequestReceipt).count() == 1
    finally:
        release.set()
        diagnosis_service.set_provider_for_tests(None)


def test_frozen_running_cancellation_requires_fresh_request(client: Any, project: Any) -> None:
    path, body, _ = _setup(client, project)
    provider = ReceiptCheckingProvider(project["id"], body["request_id"], body["candidate_approval_digest"], slow=True)
    diagnosis_service.set_provider_for_tests(provider)
    try:
        accepted = client.post(path, json=body)
        assert accepted.status_code == 202, accepted.text
        job = _wait(client, accepted.json()["id"], {"running"})
        assert client.post(f"/api/v1/jobs/{job['id']}/cancel").status_code == 200
        cancelled = _wait(client, job["id"], {"cancelled"})
        assert cancelled["error_code"] == "fresh_frozen_approval_required"
        assert client.post(f"/api/v1/jobs/{job['id']}/retry").status_code == 409
        assert client.post(path, json=body).status_code == 409
        assert provider.calls <= 1
    finally:
        diagnosis_service.set_provider_for_tests(None)


def test_frozen_queued_and_running_jobs_are_not_replayed_on_restart(client: Any, project: Any) -> None:
    _, body, fixture = _setup(client, project)
    factory = get_session_factory()
    ids = []
    with factory() as db:
        for status in ("queued", "running"):
            request_id = f"synthetic-restart-{status}"
            payload = {
                **body,
                "request_id": request_id,
                "conversation_id": fixture["conversation"]["id"],
                "context_version_id": fixture["version"]["id"],
            }
            db.add(
                DiagnosisRequestReceipt(
                    request_key=frozen_request_key(project["id"], request_id),
                    project_id=project["id"],
                    context_digest=body["candidate_approval_digest"],
                )
            )
            job = Job(
                kind="diagnosis",
                project_id=project["id"],
                status=status,
                payload_json=json.dumps({"frozen_submission": payload}),
                attempts=0 if status == "queued" else 1,
                max_attempts=1,
            )
            db.add(job)
            db.flush()
            ids.append(job.id)
        db.commit()

    async def restart() -> None:
        manager = JobManager(factory, get_settings())
        await manager.start()
        try:
            assert manager.queue.empty()
        finally:
            await manager.shutdown()

    asyncio.run(restart())
    with factory() as db:
        for job_id in ids:
            job = db.get(Job, job_id)
            assert job and job.status == "failed" and job.error_code == "fresh_frozen_approval_required"
        assert db.query(DiagnosisRequestReceipt).count() == 2


def test_frozen_cloud_config_uses_injected_no_network_provider_and_failed_claim_cannot_replay(client: Any, project: Any) -> None:
    from app.services.diagnosis.provider import DiagnosisProviderError

    class DeliberateFailure(ReceiptCheckingProvider):
        async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
            await super().diagnose(diagnostic_context)
            raise DiagnosisProviderError("Synthetic provider failure.", code="provider_unavailable")

    settings = get_settings()
    old_provider = settings.ai_provider
    # Inject before changing provider settings: this test cannot call a network provider.
    provider = DeliberateFailure(project["id"], "synthetic-cloud-0001", "pending")
    diagnosis_service.set_provider_for_tests(provider)
    try:
        settings.ai_provider = "anthropic"
        path, body, fixture = _setup(client, project, request_id="synthetic-cloud-0001")
        provider.digest = body["candidate_approval_digest"]
        assert fixture["preview"]["transmission_required"]
        accepted = client.post(path, json=body)
        assert accepted.status_code == 202, accepted.text
        failed = _wait(client, accepted.json()["id"], {"failed"})
        assert failed["error_code"] == "provider_unavailable"
        assert provider.calls == 1
        # Even after an explicit mode switch, this accepted request is one-use.
        assert client.post(path, json=body).status_code == 409
        settings.ai_provider = "mock"
        assert client.post(f"/api/v1/jobs/{failed['id']}/retry").status_code == 409
        with get_session_factory()() as db:
            receipt = db.get(DiagnosisRequestReceipt, frozen_request_key(project["id"], body["request_id"]))
            assert receipt is not None and receipt.dispatch_claimed_at is not None and receipt.diagnosis_id is None
        assert client.get(f"/api/v1/projects/{project['id']}/diagnoses").json() == []
        assert provider.calls == 1
    finally:
        settings.ai_provider = old_provider
        diagnosis_service.set_provider_for_tests(None)


def test_frozen_result_rejects_unapproved_evidence_citation(client: Any, project: Any) -> None:
    class InvalidGrounding(ReceiptCheckingProvider):
        async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
            response = await super().diagnose(diagnostic_context)
            response.hypotheses[0].supporting_evidence_ids = [999999]
            return response

    path, body, _ = _setup(client, project)
    provider = InvalidGrounding(project["id"], body["request_id"], body["candidate_approval_digest"])
    diagnosis_service.set_provider_for_tests(provider)
    try:
        accepted = client.post(path, json=body)
        assert accepted.status_code == 202, accepted.text
        failed = _wait(client, accepted.json()["id"], {"failed"})
        assert failed["error_code"] == "invalid_evidence_reference"
        assert client.get(f"/api/v1/projects/{project['id']}/diagnoses").json() == []
        assert client.post(f"/api/v1/jobs/{failed['id']}/retry").status_code == 409
        assert provider.calls == 1
    finally:
        diagnosis_service.set_provider_for_tests(None)
