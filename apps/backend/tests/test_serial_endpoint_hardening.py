from __future__ import annotations

import time

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings
from app.db.models.entities import Project
from app.services.serial.manager import hub


def protocols():
    return ["lkg-auth", get_settings().launch_token.get_secret_value()]


@pytest.mark.parametrize("limit,status", [(0, 422), (-1, 422), (10001, 422), (1, 200), (10000, 200)])
def test_serial_history_bounds(client, project, limit, status):
    pid = project["id"]
    session = client.post(f"/api/v1/projects/{pid}/serial/connect", json={"port": "FAKE-ESP32", "baud_rate": 115200}).json()
    client.post(f"/api/v1/projects/{pid}/serial/disconnect")
    response = client.get(f"/api/v1/serial/sessions/{session['id']}?limit={limit}")
    assert response.status_code == status
    if status == 200:
        assert len(response.json()) <= limit
    assert client.get(f"/api/v1/serial/sessions/{session['id']}?after_id=-1").status_code == 422


def test_websocket_requires_live_project_and_cleans_idle_subscriber(client, project):
    with (
        pytest.raises(WebSocketDisconnect) as missing,
        client.websocket_connect("/api/v1/ws/projects/999999/serial", subprotocols=protocols()),
    ):
        pass
    assert missing.value.code == 4404
    pid = project["id"]
    with client.websocket_connect(f"/api/v1/ws/projects/{pid}/serial", subprotocols=protocols()) as socket:
        socket.receive_json()
        assert len(hub._subscribers[pid]) == 1
    deadline = time.monotonic() + 2
    while pid in hub._subscribers and time.monotonic() < deadline:
        time.sleep(0.01)
    assert pid not in hub._subscribers
    client.delete(f"/api/v1/projects/{pid}")
    with (
        pytest.raises(WebSocketDisconnect) as archived,
        client.websocket_connect(f"/api/v1/ws/projects/{pid}/serial", subprotocols=protocols()),
    ):
        pass
    assert archived.value.code == 4404


def test_subscriber_limit(client, project, monkeypatch):
    monkeypatch.setattr(get_settings(), "serial_websocket_max_subscribers", 1)
    pid = project["id"]
    with client.websocket_connect(f"/api/v1/ws/projects/{pid}/serial", subprotocols=protocols()) as first:
        first.receive_json()
        with (
            pytest.raises(WebSocketDisconnect) as rejected,
            client.websocket_connect(f"/api/v1/ws/projects/{pid}/serial", subprotocols=protocols()),
        ):
            pass
        assert rejected.value.code == 4429


def test_metadata_failure_closes_connected_adapter(client, project):
    fired = False

    def fail_project_commit(session):
        nonlocal fired
        if not fired and any(isinstance(item, Project) for item in session.dirty):
            fired = True
            raise RuntimeError("Synthetic metadata failure")

    event.listen(Session, "before_commit", fail_project_commit)
    try:
        response = client.post(f"/api/v1/projects/{project['id']}/serial/connect", json={"port": "FAKE-ESP32", "baud_rate": 115200})
    finally:
        event.remove(Session, "before_commit", fail_project_commit)
    assert response.status_code == 500 and "disconnected" in response.json()["detail"]
    assert client.get(f"/api/v1/projects/{project['id']}/serial/status").json()["state"] == "disconnected"


def test_total_subscriber_cap_is_cross_project(client, monkeypatch):
    from app.services.serial.manager import WebSocketHub

    monkeypatch.setattr(get_settings(), "serial_websocket_max_total_subscribers", 1)
    local = WebSocketHub()
    queue = local.subscribe(1)
    with pytest.raises(ValueError):
        local.subscribe(2)
    local.unsubscribe(1, queue)
    local.subscribe(2)
