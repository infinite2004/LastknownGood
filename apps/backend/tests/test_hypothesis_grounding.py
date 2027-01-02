from __future__ import annotations

import pytest

from app.schemas.contracts import DiagnosisResponse
from app.services.diagnosis import service


class GroundingProvider:
    name = "fixture"
    model = "synthetic"

    def __init__(self, supporting, contradicting=(), status="unconfirmed"):
        self.supporting, self.contradicting = supporting, contradicting
        self.status = status

    async def diagnose(self, context):
        return DiagnosisResponse.model_validate(
            {
                "summary": "Synthetic explanation",
                "hypotheses": [
                    {
                        "cause": "Possible mismatch",
                        "status": self.status,
                        "confidence": 0.6,
                        "supporting_evidence_ids": self.supporting,
                        "contradicting_evidence_ids": list(self.contradicting),
                        "uncertainties": ["Unmeasured condition"],
                    }
                ],
                "action": {"version": 1, "kind": "read_serial", "project_revision": context.project["revision"]},
            }
        )


def note(client, pid, text):
    return client.post(
        f"/api/v1/projects/{pid}/evidence",
        data={"type": "notes", "title": "record"},
        files={"file": ("record.txt", text.encode(), "text/plain")},
    ).json()


@pytest.mark.parametrize("invalid", ["foreign", "excluded", "both"])
def test_invalid_hypothesis_references_never_persist(client, project, invalid):
    pid = project["id"]
    other = client.post("/api/v1/projects", json={"name": "Other"}).json()["id"]
    own = note(client, pid, "local observation")
    foreign = note(client, other, "foreign observation")
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "Mismatch"})
    if invalid == "excluded":
        client.patch(f"/api/v1/evidence/{own['id']}", json={"include_in_ai_context": False})
    selected = foreign if invalid == "foreign" else own
    service.set_provider_for_tests(GroundingProvider([selected["id"]], [selected["id"]] if invalid == "both" else []))
    try:
        response = client.post(f"/api/v1/projects/{pid}/diagnoses", json={})
    finally:
        service.set_provider_for_tests(None)
    assert response.status_code == 502, response.text
    assert client.get(f"/api/v1/projects/{pid}/experiments").json() == []


def test_valid_support_and_contradiction_survive_history(client, project):
    pid = project["id"]
    a, b = note(client, pid, "supports"), note(client, pid, "contradicts")
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "Mismatch"})
    service.set_provider_for_tests(GroundingProvider([a["id"]], [b["id"]]))
    try:
        response = client.post(f"/api/v1/projects/{pid}/diagnoses", json={})
    finally:
        service.set_provider_for_tests(None)
    assert response.status_code == 201, response.text
    h = response.json()["hypotheses"][0]
    assert h["supporting_evidence_ids"] == [a["id"]] and h["contradicting_evidence_ids"] == [b["id"]]
    assert h["uncertainties"] == ["Unmeasured condition"]
    latest = client.get(f"/api/v1/diagnoses/{response.json()['id']}").json()
    assert latest["hypotheses"][0] == h


def test_all_user_context_fields_are_redacted(client, project):
    pid = project["id"]
    secret = "sk-" + "synthetic" * 5
    client.patch(f"/api/v1/projects/{pid}", json={"name": secret, "power_source": secret})
    client.post(f"/api/v1/projects/{pid}/components", json={"type": "display", "model": secret})
    client.post(f"/api/v1/projects/{pid}/pins", json={"signal_name": secret, "board_pin": "4"})
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "Mismatch"})
    preview = client.post(f"/api/v1/projects/{pid}/diagnosis-context-preview", json={})
    assert preview.status_code == 200, preview.text
    assert secret not in preview.text
    assert preview.json()["redactions_applied"] >= 4


def test_previous_experiment_outcome_is_redacted_from_context(client, project):
    pid = project["id"]
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "Synthetic mismatch"})
    diagnosis = client.post(f"/api/v1/projects/{pid}/diagnoses", json={}).json()
    eid = diagnosis["proposed_experiment_id"]
    assert client.post(f"/api/v1/experiments/{eid}/start", json={"confirm_caution": True}).status_code == 200
    secret = "sk-" + "fixture" * 6
    assert (
        client.post(f"/api/v1/experiments/{eid}/complete", json={"outcome": secret, "hypothesis_effect": "inconclusive"}).status_code == 200
    )
    preview = client.post(f"/api/v1/projects/{pid}/diagnosis-context-preview", json={})
    assert preview.status_code == 200 and secret not in preview.text
    assert preview.json()["context"]["previous_experiments"][0]["hypothesis_effect"] == "inconclusive"


def test_new_serial_evidence_allows_a_followup_observation(client, project):
    from app.db.models.entities import SerialEntry, SerialSession
    from app.db.session import get_session_factory

    pid = project["id"]
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "Synthetic mismatch"})
    first = client.post(f"/api/v1/projects/{pid}/diagnoses", json={}).json()
    eid = first["proposed_experiment_id"]
    client.post(f"/api/v1/experiments/{eid}/start", json={"confirm_caution": True})
    client.post(f"/api/v1/experiments/{eid}/complete", json={"outcome": "Initial output inconclusive", "hypothesis_effect": "inconclusive"})
    with get_session_factory()() as db:
        session = SerialSession(project_id=pid, port="synthetic-port", baud_rate=115200)
        db.add(session)
        db.flush()
        db.add(SerialEntry(session_id=session.id, content="A new synthetic diagnostic line"))
        db.commit()
    second = client.post(f"/api/v1/projects/{pid}/diagnoses", json={})
    assert second.status_code == 201, second.text
    assert second.json()["proposed_experiment_id"] is not None


def test_model_cannot_confirm_its_own_hypothesis(client, project):
    pid = project["id"]
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "Synthetic mismatch"})
    service.set_provider_for_tests(GroundingProvider([], status="confirmed"))
    try:
        response = client.post(f"/api/v1/projects/{pid}/diagnoses", json={})
    finally:
        service.set_provider_for_tests(None)
    assert response.status_code == 201, response.text
    assert response.json()["hypotheses"][0]["status"] == "unconfirmed"
