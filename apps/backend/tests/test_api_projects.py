"""Project CRUD, persistence, and timeline."""

from pathlib import Path


def test_health(client):
    assert client.get("/api/v1/health").json()["status"] == "ok"


def test_create_and_reopen_project(client, project):
    fetched = client.get(f"/api/v1/projects/{project['id']}").json()
    assert fetched["name"] == "Test Rig"
    assert fetched["workflow_state"] == "project_ready"
    assert any(p["id"] == project["id"] for p in client.get("/api/v1/projects").json())


def test_project_timeline_records_creation(client, project):
    events = client.get(f"/api/v1/projects/{project['id']}/timeline").json()
    assert events and events[-1]["event_type"] == "project_created"


def test_update_and_archive(client, project):
    updated = client.patch(f"/api/v1/projects/{project['id']}", json={"description": "bench rig"}).json()
    assert updated["description"] == "bench rig"
    assert client.delete(f"/api/v1/projects/{project['id']}").status_code == 204
    assert client.get(f"/api/v1/projects/{project['id']}").status_code == 404


def test_pin_and_component_crud_with_timeline(client, project):
    pid = project["id"]
    component = client.post(
        f"/api/v1/projects/{pid}/components", json={"type": "display", "manufacturer": "Waveshare", "model": "7.5"}
    ).json()
    pin = client.post(
        f"/api/v1/projects/{pid}/pins",
        json={"signal_name": "BUSY", "board_pin": "25", "component_id": component["id"], "direction": "input"},
    ).json()
    assert pin["board_pin"] == "25"
    client.patch(f"/api/v1/pins/{pin['id']}", json={"board_pin": "26"})
    events = [e["event_type"] for e in client.get(f"/api/v1/projects/{pid}/timeline").json()]
    assert "pin_changed" in events and "component_changed" in events


def test_project_state_endpoint(client, project):
    state = client.get(f"/api/v1/projects/{project['id']}/state").json()
    assert state["project"]["id"] == project["id"]
    assert state["serial_connected"] is False
    assert "symptom_recorded" in state["allowed_workflow_events"]


def test_project_directory_paths_must_exist_and_be_narrowly_scoped(client):
    boards = client.get("/api/v1/boards").json()
    board_id = boards[0]["id"]
    missing = client.post(
        "/api/v1/projects",
        json={"name": "Missing path", "board_profile_id": board_id, "firmware_path": "/path/that/does/not/exist"},
    )
    assert missing.status_code == 422
    too_broad = client.post(
        "/api/v1/projects",
        json={"name": "Broad path", "board_profile_id": board_id, "firmware_path": str(Path.home())},
    )
    assert too_broad.status_code == 422


def test_guided_context_revision_preconditions(client, project):
    pid = project["id"]
    path = f"/api/v1/projects/{pid}"
    original = client.get(f"{path}/state").json()
    rev = original["project"]["revision"]
    assert client.patch(path, json={"expected_revision": rev, "power_source": "Owner recorded USB"}).status_code == 200
    assert client.patch(path, json={"expected_revision": rev, "power_source": "stale replacement"}).status_code == 409
    assert client.post(f"{path}/components", json={"type": "Display", "expected_revision": rev}).status_code == 409
    assert client.post(f"{path}/pins", json={"signal_name": "SDA", "board_pin": "17", "expected_revision": rev}).status_code == 409
    latest = client.get(f"{path}/state").json()
    assert latest["project"]["power_source"] == "Owner recorded USB"
    assert latest["components"] == [] and latest["pins"] == []
    rev = latest["project"]["revision"]
    component = client.post(f"{path}/components", json={"type": "Display", "expected_revision": rev})
    assert component.status_code == 201, component.text
    assert component.json()["voltage"] is None
    assert client.post(f"{path}/pins", json={"signal_name": "SDA", "board_pin": "17", "expected_revision": rev}).status_code == 409
    rev = client.get(f"{path}/state").json()["project"]["revision"]
    pin = client.post(
        f"{path}/pins", json={"signal_name": "SDA", "board_pin": "17", "component_id": component.json()["id"], "expected_revision": rev}
    )
    assert pin.status_code == 201, pin.text
    assert pin.json()["verified"] is False and pin.json()["voltage"] is None and pin.json()["direction"] is None
    final = client.get(f"{path}/state").json()
    assert len(final["components"]) == len(final["pins"]) == 1
    assert final["project"]["revision"] == rev + 1
    assert final["evidence_count"] == 0 and final["latest_diagnosis"] is None
    # Older clients and simple settings edits remain compatible.
    assert client.patch(path, json={"description": "Unrelated description"}).status_code == 200
