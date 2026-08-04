"""Serial adapters, port discovery, sessions, persistence."""

import time

import pytest

from app.services.serial.fake_adapter import BOOT_SCRIPT, FAKE_PORT, FakeSerialAdapter


@pytest.mark.asyncio
async def test_fake_adapter_emits_boot_script():
    adapter = FakeSerialAdapter(interval_seconds=0)
    await adapter.connect(FAKE_PORT, 115200)
    lines = []
    async for line in adapter.read_lines():
        lines.append(line)
        if len(lines) == len(BOOT_SCRIPT):
            await adapter.disconnect()
    assert lines == list(BOOT_SCRIPT)


def test_port_discovery_includes_fake_port(client):
    ports = client.get("/api/v1/devices/serial-ports").json()
    assert any(p["device"] == FAKE_PORT and p["is_fake"] for p in ports)


def test_connect_persists_session_and_blocks_duplicates(client, project):
    pid = project["id"]
    session = client.post(f"/api/v1/projects/{pid}/serial/connect", json={"port": FAKE_PORT, "baud_rate": 115200})
    assert session.status_code == 200, session.text
    duplicate = client.post(f"/api/v1/projects/{pid}/serial/connect", json={"port": FAKE_PORT, "baud_rate": 115200})
    assert duplicate.status_code == 409
    time.sleep(0.5)  # let the pump persist a few lines
    client.post(f"/api/v1/projects/{pid}/serial/disconnect")
    sessions = client.get(f"/api/v1/projects/{pid}/serial/sessions").json()
    assert sessions and sessions[0]["status"] in ("closed", "error")
    entries = client.get(f"/api/v1/serial/sessions/{sessions[0]['id']}").json()
    assert entries and entries[0]["content"] == "Boot OK"


def test_websocket_streams_lines(client, project):
    from app.core.config import get_settings

    pid = project["id"]
    token = get_settings().launch_token
    assert token is not None
    with client.websocket_connect(f"/api/v1/ws/projects/{pid}/serial", subprotocols=["lkg-auth", token.get_secret_value()]) as ws:
        client.post(f"/api/v1/projects/{pid}/serial/connect", json={"port": FAKE_PORT, "baud_rate": 115200})
        messages = [ws.receive_json() for _ in range(3)]
    client.post(f"/api/v1/projects/{pid}/serial/disconnect")
    contents = [m.get("content") for m in messages if m["type"] == "serial_line"]
    assert "Boot OK" in contents or any(m["type"] == "serial_status" for m in messages)
