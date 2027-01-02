"""Configuration changes must never leave runnable obsolete diagnostic tests."""

from __future__ import annotations

import sqlite3

import pytest


def _proposal(client, pid):
    assert client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "Display frozen"}).status_code == 201
    result = client.post(f"/api/v1/projects/{pid}/diagnoses", json={})
    assert result.status_code == 201, result.text
    return result.json()["proposed_experiment_id"]


def test_configuration_cancels_proposals_and_records_revision(client, project):
    pid = project["id"]
    proposal = _proposal(client, pid)
    before = client.get(f"/api/v1/projects/{pid}").json()["revision"]
    changed = client.patch(f"/api/v1/projects/{pid}", json={"power_source": "Regulated USB"})
    assert changed.status_code == 200
    assert changed.json()["revision"] == before + 1
    assert client.get(f"/api/v1/experiments/{proposal}").json()["status"] == "cancelled"
    assert client.post(f"/api/v1/experiments/{proposal}/start", json={}).status_code == 409
    timeline = client.get(f"/api/v1/projects/{pid}/timeline").json()
    assert any(e["event_type"] == "project_revised" for e in timeline)
    assert client.post(f"/api/v1/projects/{pid}/diagnoses", json={}).status_code == 201


def test_invalid_patch_rolls_back_revision_and_timeline(client, project):
    pid = project["id"]
    before = client.get(f"/api/v1/projects/{pid}").json()
    timeline = client.get(f"/api/v1/projects/{pid}/timeline").json()
    assert client.patch(f"/api/v1/projects/{pid}", json={"board_profile_id": 999999}).status_code == 422
    after = client.get(f"/api/v1/projects/{pid}").json()
    assert after["revision"] == before["revision"]
    assert client.get(f"/api/v1/projects/{pid}/timeline").json() == timeline


def test_cross_project_pin_component_is_rejected(client, project):
    other = client.post("/api/v1/projects", json={"name": "Other"}).json()
    component = client.post(f"/api/v1/projects/{other['id']}/components", json={"type": "sensor"}).json()
    response = client.post(
        f"/api/v1/projects/{project['id']}/pins", json={"signal_name": "DATA", "board_pin": "1", "component_id": component["id"]}
    )
    assert response.status_code == 422
    assert client.get(f"/api/v1/projects/{project['id']}/pins").json() == []


def test_hardware_crud_revisions_and_duplicate_signals(client, project):
    pid = project["id"]
    component = client.post(f"/api/v1/projects/{pid}/components", json={"type": "sensor", "quantity": 2}).json()
    pin = client.post(
        f"/api/v1/projects/{pid}/pins", json={"signal_name": "DATA", "board_pin": "1", "component_id": component["id"]}
    ).json()
    assert client.post(f"/api/v1/projects/{pid}/pins", json={"signal_name": "DATA", "board_pin": "2"}).status_code == 409
    assert client.patch(f"/api/v1/pins/{pin['id']}", json={"board_pin": "3", "verified": True}).status_code == 200
    assert client.patch(f"/api/v1/components/{component['id']}", json={"quantity": None}).status_code == 422
    assert client.delete(f"/api/v1/components/{component['id']}").status_code == 204
    assert client.get(f"/api/v1/projects/{pid}/pins").json()[0]["component_id"] is None


def test_firmware_change_after_diagnosis_requires_fresh_proposal(client, project, tmp_path):
    folder = tmp_path / "firmware"
    folder.mkdir()
    source = folder / "main.ino"
    source.write_text("void setup() {}")
    pid = project["id"]
    assert client.patch(f"/api/v1/projects/{pid}", json={"firmware_path": str(folder)}).status_code == 200
    proposal = _proposal(client, pid)
    source.write_text("void setup() { delay(100); }")
    response = client.post(f"/api/v1/experiments/{proposal}/start", json={})
    assert response.status_code == 409
    assert "changed" in response.json()["detail"]


def test_database_constraint_rejects_second_active_test(client, project):
    from app.core.config import get_settings
    from app.db.migrations import database_path

    pid = project["id"]
    first = _proposal(client, pid)
    assert client.post(f"/api/v1/experiments/{first}/start", json={}).status_code == 200
    with sqlite3.connect(database_path(get_settings())) as db, pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO experiments (project_id, title, instructions_json, allowed_changes_json, "
            "risk_level, requires_confirmation, expected_outcomes_json, status) "
            "VALUES (?, 'Second', '[]', '[]', 'low', 0, '[]', 'running')",
            (pid,),
        )


def test_provider_model_and_settings_change_invalidates_approval(client, project):
    from app.core.config import get_settings

    pid = project["id"]
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "Frozen"})
    settings = get_settings()
    settings.ai_provider = "openai"
    first = client.post(f"/api/v1/projects/{pid}/diagnosis-context-preview", json={}).json()["preview_digest"]
    settings.openai_model = "different-model"
    second = client.post(f"/api/v1/projects/{pid}/diagnosis-context-preview", json={}).json()["preview_digest"]
    assert first != second
    response = client.post(f"/api/v1/projects/{pid}/diagnoses", json={"approved_for_cloud": True, "preview_digest": first})
    assert response.status_code == 409
    settings.ai_provider = "mock"


def test_result_rejects_foreign_evidence(client, project):
    pid = project["id"]
    proposal = _proposal(client, pid)
    client.post(f"/api/v1/experiments/{proposal}/start", json={})
    response = client.post(
        f"/api/v1/experiments/{proposal}/complete", json={"outcome": "Done", "hypothesis_effect": "inconclusive", "evidence_ids": [999999]}
    )
    assert response.status_code == 422
    assert client.get(f"/api/v1/experiments/{proposal}").json()["status"] == "running"
