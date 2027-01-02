"""Diagnosis flow, safety rejection, one-active-test lock, immutability."""

from app.schemas.contracts import DiagnosisResponse, DiagnosticContext
from app.services.diagnosis import service as diagnosis_service
from app.services.diagnosis.provider import DiagnosisProviderError, ProviderHealth


def _record_symptom(client, pid, text="Display freezes after first refresh."):
    return client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": text}).json()


def _diagnose(client, pid):
    response = client.post(f"/api/v1/projects/{pid}/diagnoses", json={})
    assert response.status_code == 201, response.text
    return response.json()


def test_diagnosis_requires_symptom(client, project):
    response = client.post(f"/api/v1/projects/{project['id']}/diagnoses", json={})
    assert response.status_code == 409


def test_diagnosis_returns_ranked_hypotheses_and_one_test(client, project):
    pid = project["id"]
    _record_symptom(client, pid)
    diagnosis = _diagnose(client, pid)
    assert 1 <= len(diagnosis["hypotheses"]) <= 5
    ranks = [h["rank"] for h in diagnosis["hypotheses"]]
    assert ranks == sorted(ranks)
    assert diagnosis["proposed_experiment_id"] is not None
    experiments = client.get(f"/api/v1/projects/{pid}/experiments").json()
    assert len([x for x in experiments if x["status"] == "proposed"]) == 1


class UnsafeProvider:
    name = "unsafe"
    model = "unsafe-1"

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
        return DiagnosisResponse.model_validate(
            {
                "summary": "Bad idea",
                "hypotheses": [{"cause": "mains fault", "confidence": 0.9}],
                "next_test": {
                    "title": "Probe the mains input",
                    "rationale": "check 120V supply",
                    "instructions": ["Open the outlet and probe the 120V line."],
                    "allowed_changes": ["mains wiring"],
                    "risk": "low",
                    "expected_outcomes": [{"outcome": "reading", "meaning": "info"}],
                },
            }
        )

    async def health(self) -> ProviderHealth:
        return ProviderHealth("ready", "test_ready", "ready", self.name, self.model)


class BrokenProvider:
    name = "broken"
    model = "broken-1"

    async def diagnose(self, diagnostic_context):
        raise DiagnosisProviderError("The AI provider returned invalid JSON; the diagnosis was rejected.")

    async def health(self) -> ProviderHealth:
        return ProviderHealth("unavailable", "test_broken", "broken", self.name, self.model)


class VisualProvider:
    name = "visual-test"
    model = "visual-1"

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
        image = diagnostic_context.image_attachments[0]
        return DiagnosisResponse.model_validate(
            {
                "action": {
                    "version": 1,
                    "kind": "read_serial",
                    "project_revision": diagnostic_context.project["revision"],
                    "target_id": None,
                    "missing_fields": [],
                },
                "summary": "The image clearly shows an ESP32-S3 development board connected to an e-ink display.",
                "visual_inspection": {
                    "image_evidence_ids": [image.evidence_id],
                    "quality": "usable",
                    "board_detected": True,
                    "board_name": "ESP32-S3 development board",
                    "board_confidence": 0.91,
                    "peripherals": [
                        {
                            "name": "e-ink display module",
                            "model_candidate": None,
                            "connection": "jumper wires to the development board",
                            "confidence": 0.84,
                            "visible_evidence": ["Display ribbon and jumper header are visible."],
                        }
                    ],
                    "observed_connections": ["Display GND wire terminates at a board GND pin."],
                    "uncertainties": ["The BUSY pin label is partly obscured."],
                    "retake_guidance": [],
                },
                "hypotheses": [
                    {
                        "cause": "BUSY wire may terminate at the wrong GPIO",
                        "confidence": 0.7,
                        "supporting_evidence": [f"Image evidence #{image.evidence_id} shows the BUSY endpoint is obscured."],
                    }
                ],
                "next_test": {
                    "title": "Verify the BUSY endpoint",
                    "rationale": "The endpoint cannot be confirmed visually.",
                    "instructions": ["Disconnect USB power.", "Trace the BUSY wire end-to-end."],
                    "allowed_changes": ["BUSY wire connection"],
                    "risk": "low",
                    "expected_outcomes": [{"outcome": "Endpoint matches", "meaning": "The visual wiring hypothesis is weakened."}],
                },
            }
        )

    async def health(self) -> ProviderHealth:
        return ProviderHealth("ready", "test_ready", "ready", self.name, self.model)


def test_unsafe_provider_output_is_rejected(client, project):
    pid = project["id"]
    _record_symptom(client, pid)
    diagnosis_service.set_provider_for_tests(UnsafeProvider())
    try:
        response = client.post(f"/api/v1/projects/{pid}/diagnoses", json={})
        assert response.status_code == 422
        assert "safety validator" in response.json()["detail"]
    finally:
        diagnosis_service.set_provider_for_tests(None)


def test_invalid_provider_json_is_502(client, project):
    pid = project["id"]
    _record_symptom(client, pid)
    diagnosis_service.set_provider_for_tests(BrokenProvider())
    try:
        response = client.post(f"/api/v1/projects/{pid}/diagnoses", json={})
        assert response.status_code == 502
    finally:
        diagnosis_service.set_provider_for_tests(None)


def test_circuit_photo_inventory_is_persisted_and_supports_hypotheses(client, project):
    pid = project["id"]
    _record_symptom(client, pid)
    png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (800).to_bytes(4, "big") + (600).to_bytes(4, "big")
    photo = client.post(
        f"/api/v1/projects/{pid}/evidence",
        data={"type": "wiring_photo", "title": "Full circuit"},
        files={"file": ("circuit.png", png, "image/png")},
    )
    assert photo.status_code == 201, photo.text
    diagnosis_service.set_provider_for_tests(VisualProvider())
    try:
        diagnosis = _diagnose(client, pid)
    finally:
        diagnosis_service.set_provider_for_tests(None)
    visual = diagnosis["visual_inspection"]
    assert visual["board_name"] == "ESP32-S3 development board"
    assert visual["peripherals"][0]["name"] == "e-ink display module"
    assert f"Image evidence #{photo.json()['id']}" in diagnosis["hypotheses"][0]["supporting_evidence"][0]


def test_one_active_test_and_result_required(client, project):
    pid = project["id"]
    _record_symptom(client, pid)
    first = _diagnose(client, pid)["proposed_experiment_id"]
    started = client.post(f"/api/v1/experiments/{first}/start", json={})
    assert started.status_code == 200
    assert started.json()["status"] == "running"

    # A second diagnosis (and therefore a second test) is impossible mid-test.
    blocked = client.post(f"/api/v1/projects/{pid}/diagnoses", json={})
    assert blocked.status_code == 409
    again = client.post(f"/api/v1/experiments/{first}/start", json={})
    assert again.status_code == 409

    completed = client.post(
        f"/api/v1/experiments/{first}/complete",
        json={
            "outcome": "Display refresh completes",
            "hypothesis_effect": "supports",
        },
    )
    assert completed.status_code == 200
    body = completed.json()
    assert body["status"] == "completed" and body["completed_at"]


def test_user_observation_receipt_and_blank_result_guard(client, project):
    pid = project["id"]
    _record_symptom(client, pid)
    eid = _diagnose(client, pid)["proposed_experiment_id"]
    started = client.post(f"/api/v1/experiments/{eid}/start", json={})
    assert started.status_code == 200 and started.json()["before_state_recorded"]
    assert started.json()["recorded_result"] is None
    blank = client.post(f"/api/v1/experiments/{eid}/complete", json={"outcome": "  ", "hypothesis_effect": "inconclusive"})
    assert blank.status_code == 422
    assert client.get(f"/api/v1/projects/{pid}/state").json()["active_experiment"]["id"] == eid
    complete = client.post(
        f"/api/v1/experiments/{eid}/complete",
        json={"outcome": "  Label differs from record.  ", "notes": "No wiring changed.", "hypothesis_effect": "inconclusive"},
    )
    assert complete.status_code == 200, complete.text
    assert complete.json()["recorded_result"]["outcome"] == "Label differs from record."
    state = client.get(f"/api/v1/projects/{pid}/state").json()
    assert state["active_experiment"] is None
    result = state["latest_finished_experiment"]["recorded_result"]
    assert result["notes"] == "No wiring changed." and result["hypothesis_effect"] == "inconclusive" and result["after_state_recorded"]
    assert "after_state_json" not in result and "before_state_json" not in state["latest_finished_experiment"]
    assert (
        client.post(f"/api/v1/experiments/{eid}/complete", json={"outcome": "duplicate", "hypothesis_effect": "supports"}).status_code
        == 409
    )
    other = client.post("/api/v1/projects", json={"name": "Other fixture"}).json()["id"]
    assert client.get(f"/api/v1/projects/{other}/state").json()["latest_finished_experiment"] is None


def test_completed_experiment_is_immutable(client, project):
    pid = project["id"]
    _record_symptom(client, pid)
    experiment_id = _diagnose(client, pid)["proposed_experiment_id"]
    client.post(f"/api/v1/experiments/{experiment_id}/start", json={})
    client.post(f"/api/v1/experiments/{experiment_id}/complete", json={"outcome": "done", "hypothesis_effect": "inconclusive"})
    for action in ("start", "cancel"):
        response = client.post(f"/api/v1/experiments/{experiment_id}/{action}", json={})
        assert response.status_code == 409
        assert "immutable" in response.json()["detail"]


def test_complete_requires_running_state(client, project):
    pid = project["id"]
    _record_symptom(client, pid)
    experiment_id = _diagnose(client, pid)["proposed_experiment_id"]
    response = client.post(f"/api/v1/experiments/{experiment_id}/complete", json={"outcome": "x", "hypothesis_effect": "supports"})
    assert response.status_code == 409


def test_hypothesis_updated_by_result(client, project):
    pid = project["id"]
    _record_symptom(client, pid)
    diagnosis = _diagnose(client, pid)
    experiment_id = diagnosis["proposed_experiment_id"]
    top_before = diagnosis["hypotheses"][0]
    client.post(f"/api/v1/experiments/{experiment_id}/start", json={})
    client.post(f"/api/v1/experiments/{experiment_id}/complete", json={"outcome": "fixed", "hypothesis_effect": "supports"})
    latest = client.get(f"/api/v1/projects/{pid}/diagnoses").json()[0]
    top_after = latest["hypotheses"][0]
    assert top_after["status"] == "confirmed"
    assert top_after["confidence"] > top_before["confidence"]
