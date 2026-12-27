"""Serial adapters, port discovery, sessions, persistence."""

import time

import pytest

from app.services.serial.fake_adapter import BOOT_SCRIPT, FAKE_PORT, FakeSerialAdapter
from app.services.serial.pyserial_adapter import PySerialAdapter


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


@pytest.mark.asyncio
async def test_real_adapter_releases_control_lines_without_resetting_or_discarding_input(monkeypatch):
    events: list[tuple[str, object]] = []

    class Handle:
        port = None
        dtr = True
        rts = True

        def __setattr__(self, name, value):
            object.__setattr__(self, name, value)
            if name in {"port", "dtr", "rts"}:
                events.append((name, value))

        def open(self):
            events.append(("open", self.port))

        def reset_input_buffer(self):
            events.append(("reset_input_buffer", True))

        def close(self):
            return None

    monkeypatch.setattr("serial.Serial", lambda **kwargs: Handle())
    monkeypatch.setattr(time, "sleep", lambda _: None)

    adapter = PySerialAdapter()
    await adapter.connect("/dev/cu.esp32", 115200)

    open_index = events.index(("open", "/dev/cu.esp32"))
    assert ("dtr", False) in events[:open_index]
    assert ("rts", False) in events[:open_index]
    assert events[open_index + 1 :] == []
    await adapter.disconnect()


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


def test_websocket_replays_current_connected_status(client, project):
    from app.core.config import get_settings

    pid = project["id"]
    connected = client.post(f"/api/v1/projects/{pid}/serial/connect", json={"port": FAKE_PORT, "baud_rate": 115200})
    assert connected.status_code == 200, connected.text
    token = get_settings().launch_token
    assert token is not None
    with client.websocket_connect(
        f"/api/v1/ws/projects/{pid}/serial",
        subprotocols=["lkg-auth", token.get_secret_value()],
    ) as ws:
        status = ws.receive_json()
    client.post(f"/api/v1/projects/{pid}/serial/disconnect")
    assert status["type"] == "serial_status"
    assert status["state"] == "connected"
    assert status["connected"] is True


def test_serial_export_retains_full_closed_session(client, project):
    pid = project["id"]
    session = client.post(f"/api/v1/projects/{pid}/serial/connect", json={"port": FAKE_PORT, "baud_rate": 115200})
    assert session.status_code == 200
    sid = session.json()["id"]
    time.sleep(0.5)
    assert client.post(f"/api/v1/projects/{pid}/serial/disconnect").status_code == 204
    rows = client.get(f"/api/v1/serial/sessions/{sid}").json()
    exported = client.get(f"/api/v1/serial/sessions/{sid}/export")
    assert exported.status_code == 200, exported.text
    assert "Boot OK" in exported.text
    assert len(exported.text.splitlines()) == len(rows)
    assert f"serial-session-{sid}.txt" in exported.headers["Content-Disposition"]
