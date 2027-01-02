"""Serial state, reconnect, batching, rotation, retention, and error contracts."""

from __future__ import annotations

import asyncio
import errno
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.db.models.entities import SerialEntry, SerialSession, TimelineEvent
from app.db.session import get_session_factory
from app.schemas.contracts import SerialPortInfo
from app.services.serial.manager import SerialManager, WebSocketHub, _RotatingLogWriter
from app.services.serial.pyserial_adapter import SerialConnectionError, classify_serial_error


class InterruptingAdapter:
    async def connect(self, port: str, baud_rate: int) -> None:
        return None

    async def disconnect(self) -> None:
        return None

    def list_ports(self) -> list[SerialPortInfo]:
        return []

    async def read_lines(self) -> AsyncIterator[str]:
        yield "before unplug"
        raise SerialConnectionError("SERIAL_DEVICE_REMOVED", "test unplug")


class StableAdapter:
    def __init__(self, lines: int = 1) -> None:
        self.connected = False
        self.lines = lines
        self.disconnected = asyncio.Event()
        self.emitted = asyncio.Event()

    async def connect(self, port: str, baud_rate: int) -> None:
        self.connected = True
        self.disconnected.clear()
        self.emitted.clear()

    async def disconnect(self) -> None:
        self.connected = False
        self.disconnected.set()

    def list_ports(self) -> list[SerialPortInfo]:
        return []

    async def read_lines(self) -> AsyncIterator[str]:
        for index in range(self.lines):
            if not self.connected:
                return
            yield f"line {index}"
        self.emitted.set()
        if self.connected:
            await self.disconnected.wait()


async def no_delay(_: float) -> None:
    await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_unplug_reconnects_same_identity_on_changed_path_and_preserves_session(client, project, monkeypatch):
    adapters = iter([InterruptingAdapter(), StableAdapter()])
    settings = get_settings().model_copy(update={"serial_reconnect_attempts": 1, "serial_batch_interval_seconds": 0.01})
    manager = SerialManager(
        get_session_factory(), WebSocketHub(), adapter_factory=lambda _: next(adapters), sleep=no_delay, settings=settings
    )
    calls = 0

    def ports() -> list[SerialPortInfo]:
        nonlocal calls
        calls += 1
        path = "/dev/cu.old" if calls == 1 else "/dev/cu.new"
        return [SerialPortInfo(device=path, serial_number="stable-123", vid=1, pid=2)]

    monkeypatch.setattr(manager, "list_ports", ports)
    session_id = await manager.connect(project["id"], "/dev/cu.old", 115200)
    for _ in range(100):
        if manager.status(project["id"]).selected_port == "/dev/cu.new":
            break
        await asyncio.sleep(0.005)
    state = manager.status(project["id"])
    assert state.state == "connected"
    assert state.selected_port == "/dev/cu.new"
    assert state.active_session_id == session_id
    await manager.disconnect(project["id"])
    with get_session_factory()() as db:
        record = db.get(SerialSession, session_id)
        assert record is not None and record.port == "/dev/cu.new" and record.status == "closed"
        assert db.query(SerialEntry).filter(SerialEntry.session_id == session_id).count() >= 2


@pytest.mark.asyncio
async def test_failed_reconnect_is_bounded_and_actionable(client, project, monkeypatch):
    class FailingAdapter(StableAdapter):
        async def connect(self, port: str, baud_rate: int) -> None:
            raise SerialConnectionError("SERIAL_OPEN_FAILED", "test failure")

    adapters = iter([InterruptingAdapter(), FailingAdapter(), FailingAdapter()])
    settings = get_settings().model_copy(update={"serial_reconnect_attempts": 2, "serial_batch_interval_seconds": 0.01})
    manager = SerialManager(
        get_session_factory(), WebSocketHub(), adapter_factory=lambda _: next(adapters), sleep=no_delay, settings=settings
    )
    monkeypatch.setattr(manager, "list_ports", lambda: [SerialPortInfo(device="/dev/cu.test", serial_number="stable")])
    await manager.connect(project["id"], "/dev/cu.test", 115200)
    for _ in range(100):
        if manager.status(project["id"]).last_error_code == "SERIAL_RECONNECT_FAILED":
            break
        await asyncio.sleep(0.005)
    state = manager.status(project["id"])
    assert state.state == "error"
    assert state.reconnect_attempts_max == 2
    assert state.last_error_code == "SERIAL_RECONNECT_FAILED"
    assert "select_another_port" in state.available_actions
    await manager.shutdown()


@pytest.mark.asyncio
async def test_high_volume_output_uses_batched_persistence(client, project, monkeypatch):
    adapter = StableAdapter(lines=105)
    settings = get_settings().model_copy(update={"serial_batch_lines": 10, "serial_batch_interval_seconds": 5.0})
    manager = SerialManager(get_session_factory(), WebSocketHub(), adapter_factory=lambda _: adapter, settings=settings)
    monkeypatch.setattr(manager, "list_ports", lambda: [SerialPortInfo(device="FAST", serial_number="fast")])
    flushes = 0
    original = manager._flush

    async def counted(connection):
        nonlocal flushes
        if connection.pending:
            flushes += 1
        await original(connection)

    monkeypatch.setattr(manager, "_flush", counted)
    session_id = await manager.connect(project["id"], "FAST", 115200)
    await asyncio.wait_for(adapter.emitted.wait(), timeout=1)
    await manager.disconnect(project["id"])
    with get_session_factory()() as db:
        assert db.query(SerialEntry).filter(SerialEntry.session_id == session_id).count() == 105
    assert flushes <= 12


def test_rotating_writer_never_exceeds_unbounded_single_file(tmp_path: Path):
    path = tmp_path / "session.log"
    writer = _RotatingLogWriter(path, max_bytes=20)
    for _ in range(8):
        writer.write("1234567890\n")
    writer.close()
    files = sorted(tmp_path.glob("session*.log"))
    assert len(files) >= 4
    assert all(item.stat().st_size <= 20 for item in files)


@pytest.mark.asyncio
async def test_retention_removes_old_sessions_and_records_reason(client, project, monkeypatch):
    settings = get_settings().model_copy(update={"serial_max_retained_sessions": 2, "serial_batch_interval_seconds": 0.01})
    manager = SerialManager(get_session_factory(), WebSocketHub(), adapter_factory=lambda _: StableAdapter(), settings=settings)
    monkeypatch.setattr(manager, "list_ports", lambda: [SerialPortInfo(device="R", serial_number="retained")])
    for _ in range(3):
        await manager.connect(project["id"], "R", 115200)
        await asyncio.sleep(0.01)
        await manager.disconnect(project["id"])
    with get_session_factory()() as db:
        assert db.query(SerialSession).filter(SerialSession.project_id == project["id"]).count() == 2
        assert (
            db.query(TimelineEvent)
            .filter(TimelineEvent.project_id == project["id"], TimelineEvent.event_type == "serial_retention_applied")
            .count()
            == 1
        )


def test_error_classification_is_stable():
    assert classify_serial_error(PermissionError(errno.EACCES, "denied")).code == "SERIAL_PERMISSION_DENIED"
    assert classify_serial_error(OSError(errno.EBUSY, "busy")).code == "SERIAL_PORT_BUSY"
    assert classify_serial_error(OSError(errno.ENODEV, "removed"), reading=True).code == "SERIAL_DEVICE_REMOVED"
    assert classify_serial_error(ValueError("invalid baud")).code == "SERIAL_INVALID_BAUD"
    assert classify_serial_error(RuntimeError("boom"), reading=True).code == "SERIAL_READ_FAILED"


def test_websocket_subscriber_queue_is_bounded(monkeypatch):
    monkeypatch.setattr(get_settings(), "serial_websocket_queue_messages", 100)
    hub = WebSocketHub()
    queue = hub.subscribe(1)
    for index in range(150):
        hub.publish(1, {"index": index})
    assert queue.qsize() == 100
    assert queue.get_nowait()["index"] == 50


def test_serial_disconnect_does_not_change_active_experiment(client, project):
    pid = project["id"]
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "screen stuck"})
    preview = client.post(f"/api/v1/projects/{pid}/diagnosis-context-preview", json={}).json()
    diagnosis = client.post(
        f"/api/v1/projects/{pid}/diagnoses",
        json={
            "included_evidence_ids": [],
            "include_serial": False,
            "preview_digest": preview["preview_digest"],
            "approved_for_cloud": False,
        },
    ).json()
    experiment = client.post(f"/api/v1/experiments/{diagnosis['proposed_experiment_id']}/start", json={"confirm_caution": False}).json()
    client.post(f"/api/v1/projects/{pid}/serial/connect", json={"port": "FAKE-ESP32", "baud_rate": 115200})
    client.post(f"/api/v1/projects/{pid}/serial/disconnect")
    after = client.get(f"/api/v1/experiments/{experiment['id']}").json()
    assert after["status"] == "running"


@pytest.mark.asyncio
@pytest.mark.parametrize("ambiguous", [False, True])
async def test_reconnect_refuses_unverified_or_duplicate_identity(client, project, monkeypatch, ambiguous):
    attempted = []

    def factory(port):
        attempted.append(port)
        return InterruptingAdapter()

    identity = "shared" if ambiguous else None
    old = SerialPortInfo(device="OLD", serial_number=identity, vid=1, pid=2)
    replacements = [SerialPortInfo(device="NEW", serial_number=identity, vid=1, pid=2)]
    if ambiguous:
        replacements.append(SerialPortInfo(device="OTHER", serial_number=identity, vid=1, pid=2))
    manager = SerialManager(get_session_factory(), WebSocketHub(), adapter_factory=factory, sleep=no_delay)
    listed = iter([[old], replacements])
    monkeypatch.setattr(manager, "list_ports", lambda: next(listed, replacements))
    sid = await manager.connect(project["id"], "OLD", 115200)
    for _ in range(100):
        if manager.status(project["id"]).active_session_id is None:
            break
        await asyncio.sleep(0.005)
    state = manager.status(project["id"])
    assert state.state == "error"
    assert state.last_error_code == ("SERIAL_AMBIGUOUS_DEVICE" if ambiguous else "SERIAL_IDENTITY_UNVERIFIED")
    assert "reconnect_now" not in state.available_actions
    assert state.active_session_id is None
    with pytest.raises(SerialConnectionError) as rejected:
        await manager.reconnect(project["id"])
    assert rejected.value.code == state.last_error_code
    assert attempted == ["OLD"]
    with get_session_factory()() as db:
        assert db.get(SerialSession, sid).status == "error"
        assert db.query(SerialEntry).filter(SerialEntry.session_id == sid).count() == 1


@pytest.mark.asyncio
async def test_busy_recovery_cannot_open_replacement_at_same_path(client, project, monkeypatch):
    attempted = []

    class Busy(StableAdapter):
        async def connect(self, port, baud_rate):
            raise SerialConnectionError("SERIAL_PORT_BUSY")

    def factory(port):
        attempted.append(port)
        return Busy() if len(attempted) == 1 else StableAdapter()

    manager = SerialManager(get_session_factory(), WebSocketHub(), adapter_factory=factory)
    devices = [SerialPortInfo(device="PORT", serial_number="expected", vid=1, pid=2)]
    monkeypatch.setattr(manager, "list_ports", lambda: devices)
    with pytest.raises(SerialConnectionError) as busy:
        await manager.connect(project["id"], "PORT", 115200)
    assert busy.value.code == "SERIAL_PORT_BUSY"
    assert manager.status(project["id"]).state == "port_busy"
    devices[:] = [SerialPortInfo(device="PORT", serial_number="wrong", vid=1, pid=2)]
    with pytest.raises(SerialConnectionError):
        await manager.reconnect(project["id"])
    assert attempted == ["PORT"]
    devices.append(SerialPortInfo(device="RETURNED", serial_number="expected", vid=1, pid=2))
    sid = await manager.reconnect(project["id"])
    assert attempted == ["PORT", "RETURNED"]
    assert manager.status(project["id"]).selected_port == "RETURNED"
    assert manager.status(project["id"]).active_session_id == sid
    await manager.disconnect(project["id"])
    with pytest.raises(SerialConnectionError):
        await manager.reconnect(project["id"])
    assert attempted == ["PORT", "RETURNED"]


@pytest.mark.asyncio
async def test_explicit_reconnect_does_not_race_automatic_recovery(client, project, monkeypatch):
    waiting = asyncio.Event()

    async def blocked_delay(_):
        waiting.set()
        await asyncio.Event().wait()

    manager = SerialManager(get_session_factory(), WebSocketHub(), adapter_factory=lambda _: InterruptingAdapter(), sleep=blocked_delay)
    monkeypatch.setattr(manager, "list_ports", lambda: [SerialPortInfo(device="P", serial_number="s")])
    sid = await manager.connect(project["id"], "P", 115200)
    await asyncio.wait_for(waiting.wait(), timeout=1)
    for _ in range(100):
        if manager.status(project["id"]).state == "reconnecting":
            break
        await asyncio.sleep(0.005)
    assert manager.status(project["id"]).state == "reconnecting"
    with pytest.raises(SerialConnectionError) as rejected:
        await manager.reconnect(project["id"])
    assert rejected.value.code == "SERIAL_RECONNECT_IN_PROGRESS"
    await manager.disconnect(project["id"])
    assert manager.status(project["id"]).state == "disconnected"
    with get_session_factory()() as db:
        assert db.get(SerialSession, sid).status == "closed"
