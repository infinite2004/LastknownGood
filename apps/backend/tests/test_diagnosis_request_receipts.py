from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor

from app.schemas.contracts import DiagnosisResponse
from app.services.diagnosis import service


class CountingProvider:
    name = "fixture"
    model = "no-network"
    calls = 0

    async def diagnose(self, context):
        self.calls += 1
        await asyncio.sleep(0.05)
        return DiagnosisResponse.model_validate(
            {
                "summary": "Synthetic",
                "hypotheses": [{"cause": "Unconfirmed fixture", "confidence": 0.5}],
                "action": {"version": 1, "kind": "read_serial", "project_revision": context.project["revision"]},
            }
        )


def prepare(client, pid):
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "Synthetic symptom"})
    client.put("/api/v1/settings/ai/mode", json={"mode": "openai_cloud"})
    preview = client.post(f"/api/v1/projects/{pid}/diagnosis-context-preview", json={}).json()
    return {"approved_for_cloud": True, "preview_digest": preview["preview_digest"], "request_id": "explicit-fixture-request-001"}


def test_paid_request_receipt_blocks_replay_across_paths(client, project):
    pid = project["id"]
    request = prepare(client, pid)
    provider = CountingProvider()
    service.set_provider_for_tests(provider)
    try:
        first = client.post(f"/api/v1/projects/{pid}/diagnoses", json=request)
        assert first.status_code == 201, first.text
        repeat = client.post(f"/api/v1/diagnoses/{first.json()['id']}/regenerate", json=request)
        assert repeat.status_code == 409
        assert provider.calls == 1
    finally:
        service.set_provider_for_tests(None)


def test_concurrent_diagnoses_do_not_duplicate_provider_calls(client, project):
    pid = project["id"]
    request = prepare(client, pid)
    provider = CountingProvider()
    service.set_provider_for_tests(provider)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(client.post, f"/api/v1/projects/{pid}/diagnoses", json=request)
            b = pool.submit(
                client.post, f"/api/v1/projects/{pid}/diagnoses", json={**request, "request_id": "different-explicit-request-002"}
            )
            responses = [a.result(), b.result()]
        assert sorted(response.status_code for response in responses) == [201, 409]
        assert provider.calls == 1
    finally:
        service.set_provider_for_tests(None)


def test_cloud_queue_requires_current_approval_before_job_creation(client, project):
    pid = project["id"]
    prepare(client, pid)
    assert client.post(f"/api/v1/projects/{pid}/diagnosis-jobs", json={}).status_code == 409
    assert client.get(f"/api/v1/projects/{pid}/jobs").json() == []
