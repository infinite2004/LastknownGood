"""Serial connection manager.

One connection per project, streamed to WebSocket subscribers and persisted
as SerialSession/SerialEntry rows plus an on-disk log file. Duplicate
connections are rejected; disconnects (graceful or error) always close the
session and emit a timeline event.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.paths import project_dir
from app.db.models.entities import SerialEntry, SerialSession
from app.schemas.contracts import SerialPortInfo
from app.services.serial.fake_adapter import FAKE_PORT, FakeSerialAdapter
from app.services.serial.pyserial_adapter import PySerialAdapter, SerialConnectionError
from app.services.timeline import record_event

logger = logging.getLogger(__name__)


class WebSocketHub:
    """Fan-out of JSON messages to per-project subscriber queues."""

    def __init__(self) -> None:
        self._subscribers: dict[int, set[asyncio.Queue[dict[str, Any]]]] = {}

    def subscribe(self, project_id: int) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=1000)
        self._subscribers.setdefault(project_id, set()).add(queue)
        return queue

    def unsubscribe(self, project_id: int, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.get(project_id, set()).discard(queue)

    def publish(self, project_id: int, message: dict[str, Any]) -> None:
        for queue in list(self._subscribers.get(project_id, ())):
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                pass  # slow consumer; drop rather than block hardware reads


class _Connection:
    def __init__(self, adapter: Any, session_id: int, port: str, baud_rate: int) -> None:
        self.adapter = adapter
        self.session_id = session_id
        self.port = port
        self.baud_rate = baud_rate
        self.task: asyncio.Task[None] | None = None


class SerialManager:
    def __init__(self, session_factory: sessionmaker[Session], hub: WebSocketHub) -> None:
        self._session_factory = session_factory
        self._hub = hub
        self._connections: dict[int, _Connection] = {}
        self._lock = asyncio.Lock()

    # -- discovery ---------------------------------------------------------

    def list_ports(self) -> list[SerialPortInfo]:
        ports = PySerialAdapter().list_ports()
        if get_settings().enable_fake_serial:
            ports.extend(FakeSerialAdapter().list_ports())
        return ports

    def is_connected(self, project_id: int) -> bool:
        return project_id in self._connections

    # -- lifecycle -----------------------------------------------------------

    async def connect(self, project_id: int, port: str, baud_rate: int) -> int:
        async with self._lock:
            if project_id in self._connections:
                raise SerialConnectionError("A serial connection is already active for this project. Disconnect first.")
            adapter = FakeSerialAdapter() if port == FAKE_PORT else PySerialAdapter()
            await adapter.connect(port, baud_rate)

            metadata = next((p.model_dump() for p in self.list_ports() if p.device == port), {"device": port})
            with self._session_factory() as db:
                log_path = project_dir(project_id, "serial") / f"session-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.log"
                session = SerialSession(
                    project_id=project_id,
                    port=port,
                    baud_rate=baud_rate,
                    device_metadata_json=json.dumps(metadata),
                    log_file_path=str(log_path),
                )
                db.add(session)
                db.flush()
                session_id = session.id
                record_event(db, project_id, "serial_connected", f"Serial connected: {port} @ {baud_rate}",
                             related_entity_type="serial_session", related_entity_id=session_id)
                db.commit()

            connection = _Connection(adapter, session_id, port, baud_rate)
            connection.task = asyncio.create_task(self._pump(project_id, connection))
            self._connections[project_id] = connection
            self._hub.publish(project_id, {"type": "serial_status", "connected": True, "port": port, "baud_rate": baud_rate})
            return session_id

    async def disconnect(self, project_id: int, *, reason: str = "user") -> None:
        connection = self._connections.pop(project_id, None)
        if connection is None:
            return
        await connection.adapter.disconnect()
        if connection.task is not None:
            connection.task.cancel()
            try:
                await connection.task
            except (asyncio.CancelledError, Exception):
                pass
        self._close_session(project_id, connection.session_id, status="closed" if reason == "user" else "error", reason=reason)

    async def shutdown(self) -> None:
        for project_id in list(self._connections):
            await self.disconnect(project_id, reason="shutdown")

    # -- internals -------------------------------------------------------------

    def _close_session(self, project_id: int, session_id: int, *, status: str, reason: str) -> None:
        with self._session_factory() as db:
            session = db.get(SerialSession, session_id)
            if session is not None and session.ended_at is None:
                session.ended_at = datetime.now(timezone.utc)
                session.status = status
                db.add(session)
                record_event(db, project_id, "serial_disconnected", f"Serial disconnected ({reason})",
                             related_entity_type="serial_session", related_entity_id=session_id)
                db.commit()
        self._hub.publish(project_id, {"type": "serial_status", "connected": False, "reason": reason})

    async def _pump(self, project_id: int, connection: _Connection) -> None:
        log_path = None
        with self._session_factory() as db:
            record = db.get(SerialSession, connection.session_id)
            if record is not None:
                log_path = record.log_file_path
        log_handle = open(log_path, "a", encoding="utf-8") if log_path else None
        try:
            async for line in connection.adapter.read_lines():
                timestamp = datetime.now(timezone.utc)
                with self._session_factory() as db:
                    db.add(SerialEntry(session_id=connection.session_id, timestamp=timestamp, direction="output", content=line))
                    db.commit()
                if log_handle:
                    log_handle.write(f"{timestamp.isoformat()} {line}\n")
                    log_handle.flush()
                self._hub.publish(project_id, {
                    "type": "serial_line",
                    "session_id": connection.session_id,
                    "timestamp": timestamp.isoformat(),
                    "content": line,
                })
        except SerialConnectionError as error:
            logger.warning("Serial connection lost for project %s: %s", project_id, error)
            self._connections.pop(project_id, None)
            self._close_session(project_id, connection.session_id, status="error", reason=str(error))
        except asyncio.CancelledError:
            raise
        finally:
            if log_handle:
                log_handle.close()


# Singletons wired by app.main at startup.
hub = WebSocketHub()
_manager: SerialManager | None = None


def get_serial_manager() -> SerialManager:
    global _manager
    if _manager is None:
        from app.db.session import get_session_factory

        _manager = SerialManager(get_session_factory(), hub)
    return _manager


def reset_manager_for_tests() -> None:
    global _manager
    _manager = None
