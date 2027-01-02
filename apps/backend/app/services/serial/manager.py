"""Backend-authoritative, bounded, reconnecting serial session manager."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.core.artifacts import artifact_barrier, delete_after_commit, register_created_file
from app.core.config import Settings, get_settings
from app.core.paths import project_dir
from app.db.models.entities import SerialEntry, SerialSession
from app.schemas.contracts import SerialConnectionStateOut, SerialPortInfo
from app.services.serial.adapter import SerialAdapter
from app.services.serial.fake_adapter import FAKE_PORT, FakeSerialAdapter
from app.services.serial.pyserial_adapter import PySerialAdapter, SerialConnectionError
from app.services.timeline import record_event

logger = logging.getLogger(__name__)
RECONNECT_DELAYS = (1.0, 2.0, 5.0, 10.0)
RECOVERY_ACTIONS = ["reconnect_now", "select_another_port", "end_session", "continue_without_serial", "preserve_and_retry_later"]


class WebSocketHub:
    """Fan-out to bounded queues; slow subscribers never block device reads."""

    def __init__(self) -> None:
        self.dropped: dict[int, int] = {}
        self._subscribers: dict[int, set[asyncio.Queue[dict[str, Any]]]] = {}

    def subscribe(self, project_id: int) -> asyncio.Queue[dict[str, Any]]:
        if (
            len(self._subscribers.get(project_id, ())) >= get_settings().serial_websocket_max_subscribers
            or sum(map(len, self._subscribers.values())) >= get_settings().serial_websocket_max_total_subscribers
        ):
            raise ValueError("Serial subscriber limit reached")
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=get_settings().serial_websocket_queue_messages)
        self._subscribers.setdefault(project_id, set()).add(queue)
        return queue

    def unsubscribe(self, project_id: int, queue: asyncio.Queue[dict[str, Any]]) -> None:
        subscribers = self._subscribers.get(project_id)
        if subscribers is not None:
            subscribers.discard(queue)
            if not subscribers:
                self._subscribers.pop(project_id, None)

    def publish(self, project_id: int, message: dict[str, Any]) -> None:
        for queue in list(self._subscribers.get(project_id, ())):
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
                    self.dropped[project_id] = self.dropped.get(project_id, 0) + 1
            with contextlib.suppress(asyncio.QueueFull):
                queue.put_nowait(message)

    def clear(self) -> None:
        self._subscribers.clear()
        self.dropped.clear()


class _RotatingLogWriter:
    def __init__(self, path: Path, max_bytes: int) -> None:
        self.path = path
        self.max_bytes = max_bytes
        self.index = 0
        self.handle = path.open("a", encoding="utf-8")
        self.size = path.stat().st_size

    def write(self, text: str) -> None:
        with artifact_barrier().writer():
            self._write(text)

    def _write(self, text: str) -> None:
        encoded_size = len(text.encode("utf-8"))
        if self.size and self.size + encoded_size > self.max_bytes:
            self.handle.close()
            self.index += 1
            rotated = self.path.with_name(f"{self.path.stem}.{self.index}{self.path.suffix}")
            self.handle = rotated.open("a", encoding="utf-8")
            self.size = rotated.stat().st_size
        self.handle.write(text)
        self.handle.flush()
        self.size += encoded_size

    def close(self) -> None:
        self.handle.close()


class _Connection:
    def __init__(
        self,
        adapter: SerialAdapter,
        session_id: int,
        port: str,
        baud_rate: int,
        identity: dict[str, Any],
    ) -> None:
        self.adapter = adapter
        self.session_id = session_id
        self.port = port
        self.baud_rate = baud_rate
        self.identity = identity
        self.task: asyncio.Task[None] | None = None
        self.flush_task: asyncio.Task[None] | None = None
        self.pending: list[tuple[datetime, str]] = []
        self.flush_lock = asyncio.Lock()
        self.stopping = False


AdapterFactory = Callable[[str], SerialAdapter]
Sleep = Callable[[float], Awaitable[None]]


def _default_adapter_factory(port: str) -> SerialAdapter:
    return FakeSerialAdapter() if port == FAKE_PORT else PySerialAdapter()


class SerialManager:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        hub: WebSocketHub,
        *,
        adapter_factory: AdapterFactory = _default_adapter_factory,
        sleep: Sleep = asyncio.sleep,
        settings: Settings | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._hub = hub
        self._adapter_factory = adapter_factory
        self._sleep = sleep
        self._settings = settings or get_settings()
        self._connections: dict[int, _Connection] = {}
        self._states: dict[int, SerialConnectionStateOut] = {}
        self._lock = asyncio.Lock()

    def list_ports(self) -> list[SerialPortInfo]:
        ports = PySerialAdapter().list_ports()
        if self._settings.enable_fake_serial:
            ports.extend(FakeSerialAdapter().list_ports())
        return ports

    def status(self, project_id: int) -> SerialConnectionStateOut:
        state = self._states.get(
            project_id, SerialConnectionStateOut(state="disconnected", reconnect_attempts_max=self._settings.serial_reconnect_attempts)
        )

        return state.model_copy(update={"websocket_messages_dropped": self._hub.dropped.get(project_id, 0)})

    def is_connected(self, project_id: int) -> bool:
        return self.status(project_id).state == "connected"

    def _set_state(self, project_id: int, **changes: Any) -> SerialConnectionStateOut:
        payload = self.status(project_id).model_dump()
        payload.update(changes)
        state = SerialConnectionStateOut.model_validate(payload)
        self._states[project_id] = state
        self._hub.publish(project_id, {"type": "serial_status", "connected": state.state == "connected", **state.model_dump(mode="json")})
        return state

    @staticmethod
    def _identity(port: SerialPortInfo) -> dict[str, Any]:
        return {
            "vid": port.vid,
            "pid": port.pid,
            "serial_number": port.serial_number,
            "manufacturer": port.manufacturer,
            "product": port.product,
            "previous_path": port.device,
        }

    @staticmethod
    def _matches(identity: dict[str, Any], candidate: SerialPortInfo) -> bool:
        # Without a serial number, two identical boards are indistinguishable.
        # A matching path or product alone is not proof of identity after unplug.
        serial_number = identity.get("serial_number")
        if not serial_number or candidate.serial_number != serial_number:
            return False
        return all(identity.get(key) is None or identity[key] == value for key, value in (("vid", candidate.vid), ("pid", candidate.pid)))

    def _reconnect_target(self, identity: dict[str, Any]) -> SerialPortInfo | None:
        if not identity.get("serial_number"):
            raise SerialConnectionError("SERIAL_IDENTITY_UNVERIFIED")
        matches = [item for item in self.list_ports() if self._matches(identity, item)]
        if len(matches) > 1:
            raise SerialConnectionError("SERIAL_AMBIGUOUS_DEVICE")
        return matches[0] if matches else None

    async def connect(self, project_id: int, port: str, baud_rate: int, *, expected_identity: dict[str, Any] | None = None) -> int:
        async with self._lock:
            if project_id in self._connections:
                raise SerialConnectionError("SERIAL_PORT_BUSY", "A connection is already active for this project")
            if expected_identity is not None:
                current = self.status(project_id)
                if current.state == "disconnected" or current.device_identity != expected_identity:
                    raise SerialConnectionError("SERIAL_RECONNECT_FAILED", "The saved selection changed")
                try:
                    match = self._reconnect_target(expected_identity)
                    if match is None:
                        raise SerialConnectionError("SERIAL_RECONNECT_FAILED")
                except SerialConnectionError as error:
                    self._set_error(project_id, error, state="error")
                    raise
                port = match.device
                info = match
            else:
                info = next((item for item in self.list_ports() if item.device == port), SerialPortInfo(device=port))
            identity = self._identity(info)
            self._set_state(
                project_id,
                state="connecting",
                selected_port=port,
                device_identity=identity,
                baud_rate=baud_rate,
                last_error_code=None,
                last_error=None,
                recovery_action=None,
                reconnect_attempt=0,
                active_session_id=None,
                available_actions=[],
            )
            adapter = self._adapter_factory(port)
            try:
                await adapter.connect(port, baud_rate)
            except SerialConnectionError as error:
                terminal = {
                    "SERIAL_PERMISSION_DENIED": "permission_denied",
                    "SERIAL_PORT_BUSY": "port_busy",
                    "SERIAL_DEVICE_REMOVED": "device_removed",
                }.get(error.code, "error")
                self._set_error(project_id, error, state=terminal)
                raise

            try:
                with self._session_factory() as db:
                    log_path = project_dir(project_id, "serial") / f"session-{datetime.now(UTC):%Y%m%d-%H%M%S-%f}.log"
                    record = SerialSession(
                        project_id=project_id,
                        port=port,
                        baud_rate=baud_rate,
                        device_metadata_json=json.dumps(identity),
                        log_file_path=str(log_path),
                    )
                    db.add(record)
                    register_created_file(db, log_path)
                    log_path.touch(mode=0o600, exist_ok=False)
                    db.flush()
                    session_id = record.id
                    record_event(
                        db,
                        project_id,
                        "serial_connected",
                        f"Serial connected: {port} @ {baud_rate}",
                        related_entity_type="serial_session",
                        related_entity_id=session_id,
                    )
                    db.commit()
            except Exception as error:
                await adapter.disconnect()
                self._set_error(project_id, SerialConnectionError("SERIAL_SESSION_SAVE_FAILED"), state="error")
                raise SerialConnectionError("SERIAL_SESSION_SAVE_FAILED") from error

            connection = _Connection(adapter, session_id, port, baud_rate, identity)
            self._connections[project_id] = connection
            connection.task = asyncio.create_task(self._pump(project_id, connection), name=f"serial-pump-{project_id}")
            connection.flush_task = asyncio.create_task(self._periodic_flush(connection), name=f"serial-flush-{project_id}")
            self._set_state(
                project_id,
                state="connected",
                active_session_id=session_id,
                last_successful_connection=datetime.now(UTC),
                available_actions=["end_session"],
                reconnect_attempt=0,
            )
            return session_id

    def _set_error(self, project_id: int, error: SerialConnectionError, *, state: str) -> None:
        logger.warning("%s for project %s (%s)", error.code, project_id, error.technical_detail or "no technical detail")
        actions = RECOVERY_ACTIONS
        if error.code in {"SERIAL_AMBIGUOUS_DEVICE", "SERIAL_IDENTITY_UNVERIFIED"}:
            actions = [action for action in RECOVERY_ACTIONS if action != "reconnect_now"]
        self._set_state(
            project_id,
            state=state,
            last_error_code=error.code,
            last_error=error.explanation,
            recovery_action=error.recovery_action,
            available_actions=actions,
        )

    async def reconnect(self, project_id: int) -> int:
        state = self.status(project_id)
        if project_id in self._connections:
            connection = self._connections[project_id]
            if state.state == "connected":
                return connection.session_id
            # The pump owns the reconnect loop; a second attempt would race it.
            raise SerialConnectionError("SERIAL_RECONNECT_IN_PROGRESS")
        if not state.selected_port or not state.baud_rate or state.state == "disconnected":
            raise SerialConnectionError("SERIAL_RECONNECT_FAILED", "No interrupted session is available")
        return await self.connect(project_id, state.selected_port, state.baud_rate, expected_identity=state.device_identity or {})

    async def disconnect(self, project_id: int, *, reason: str = "user") -> None:
        async with self._lock:
            await self._disconnect(project_id, reason=reason)

    async def _disconnect(self, project_id: int, *, reason: str) -> None:
        connection = self._connections.pop(project_id, None)
        if connection is None:
            self._set_state(
                project_id,
                state="disconnected",
                active_session_id=None,
                reconnect_attempt=0,
                available_actions=[],
                last_error_code=None,
                last_error=None,
                recovery_action=None,
            )
            return
        connection.stopping = True
        await connection.adapter.disconnect()
        for task in (connection.task, connection.flush_task):
            if task is not None and task is not asyncio.current_task():
                task.cancel()
        for task in (connection.task, connection.flush_task):
            if task is not None and task is not asyncio.current_task():
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        await self._flush(connection)
        self._close_session(
            project_id, connection.session_id, status="closed" if reason in {"user", "shutdown"} else "error", reason=reason
        )
        self._set_state(
            project_id,
            state="disconnected",
            active_session_id=None,
            reconnect_attempt=0,
            available_actions=[],
            last_error_code=None,
            last_error=None,
            recovery_action=None,
        )

    async def shutdown(self) -> None:
        for project_id in list(self._connections):
            await self.disconnect(project_id, reason="shutdown")

    async def _periodic_flush(self, connection: _Connection) -> None:
        while not connection.stopping:
            await self._sleep(self._settings.serial_batch_interval_seconds)
            await self._flush(connection)

    async def _append(self, connection: _Connection, timestamp: datetime, line: str) -> None:
        should_flush = False
        async with connection.flush_lock:
            connection.pending.append((timestamp, line))
            should_flush = len(connection.pending) >= self._settings.serial_batch_lines
        if should_flush:
            await self._flush(connection)

    async def _flush(self, connection: _Connection) -> None:
        async with connection.flush_lock:
            if not connection.pending:
                return
            batch, connection.pending = connection.pending, []
        try:
            with self._session_factory() as db:
                db.add_all(
                    SerialEntry(session_id=connection.session_id, timestamp=timestamp, direction="output", content=line)
                    for timestamp, line in batch
                )
                db.commit()
        except Exception:
            for project_id, active in self._connections.items():
                if active is connection:
                    current = self.status(project_id)
                    self._set_state(
                        project_id,
                        persistence_failed_lines=current.persistence_failed_lines + len(batch),
                        state="error",
                        last_error_code="SERIAL_PERSISTENCE_FAILED",
                        last_error="Serial database persistence failed; inspect exported logs before continuing.",
                    )
            raise

    async def _pump(self, project_id: int, connection: _Connection) -> None:
        log_path: Path | None = None
        with self._session_factory() as db:
            record = db.get(SerialSession, connection.session_id)
            if record and record.log_file_path:
                log_path = Path(record.log_file_path)
        writer = _RotatingLogWriter(log_path, self._settings.serial_log_rotate_bytes) if log_path else None
        try:
            while not connection.stopping:
                try:
                    async for line in connection.adapter.read_lines():
                        if connection.stopping:
                            break
                        current = self.status(project_id)
                        self._states[project_id] = current.model_copy(update={"acquired_lines": current.acquired_lines + 1})
                        timestamp = datetime.now(UTC)
                        await self._append(connection, timestamp, line)
                        if writer:
                            await asyncio.to_thread(writer.write, f"{timestamp.isoformat()} {line}\n")
                        self._hub.publish(
                            project_id,
                            {
                                "type": "serial_line",
                                "session_id": connection.session_id,
                                "timestamp": timestamp.isoformat(),
                                "content": line,
                            },
                        )
                    if connection.stopping:
                        break
                    raise SerialConnectionError("SERIAL_DEVICE_REMOVED", "The adapter stream ended unexpectedly")
                except SerialConnectionError as error:
                    await self._flush(connection)
                    self._set_error(project_id, error, state="device_removed" if error.code == "SERIAL_DEVICE_REMOVED" else "error")
                    if not await self._attempt_reconnect(project_id, connection):
                        if connection.stopping:
                            break
                        self._connections.pop(project_id, None)
                        self._close_session(project_id, connection.session_id, status="error", reason="reconnect_failed")
                        current = self.status(project_id)
                        if current.last_error_code not in {"SERIAL_AMBIGUOUS_DEVICE", "SERIAL_IDENTITY_UNVERIFIED"}:
                            self._set_error(
                                project_id, SerialConnectionError("SERIAL_RECONNECT_FAILED", error.technical_detail), state="error"
                            )
                        self._set_state(project_id, active_session_id=None)
                        break
        except asyncio.CancelledError:
            raise
        finally:
            await self._flush(connection)
            if connection.flush_task is not None and connection.flush_task is not asyncio.current_task():
                connection.flush_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await connection.flush_task
            if writer:
                await asyncio.to_thread(writer.close)

    async def _attempt_reconnect(self, project_id: int, connection: _Connection) -> bool:
        await connection.adapter.disconnect()
        attempts = self._settings.serial_reconnect_attempts
        for index in range(attempts):
            if connection.stopping:
                return False
            attempt = index + 1
            self._set_state(
                project_id,
                state="reconnecting",
                reconnect_attempt=attempt,
                recovery_action="Reconnect the cable or select another port.",
                available_actions=RECOVERY_ACTIONS,
            )
            await self._sleep(RECONNECT_DELAYS[index])
            if connection.stopping:
                return False
            try:
                match = self._reconnect_target(connection.identity)
            except SerialConnectionError as error:
                self._set_error(project_id, error, state="error")
                return False
            if match is None:
                continue
            target_port = match.device
            adapter = self._adapter_factory(target_port)
            try:
                await adapter.connect(target_port, connection.baud_rate)
            except SerialConnectionError as error:
                logger.info("Reconnect attempt %s for project %s failed (%s)", attempt, project_id, error.code)
                continue
            connection.adapter = adapter
            connection.port = target_port
            connection.identity["previous_path"] = target_port
            with self._session_factory() as db:
                record = db.get(SerialSession, connection.session_id)
                if record:
                    record.port = target_port
                    record.device_metadata_json = json.dumps(connection.identity)
                    record_event(
                        db,
                        project_id,
                        "serial_reconnected",
                        f"Serial reconnected: {target_port} @ {connection.baud_rate}",
                        related_entity_type="serial_session",
                        related_entity_id=connection.session_id,
                    )
                    db.commit()
            self._set_state(
                project_id,
                state="connected",
                selected_port=target_port,
                device_identity=connection.identity,
                active_session_id=connection.session_id,
                last_successful_connection=datetime.now(UTC),
                last_error_code=None,
                last_error=None,
                recovery_action=None,
                reconnect_attempt=0,
                available_actions=["end_session"],
            )
            return True
        return False

    def _close_session(self, project_id: int, session_id: int, *, status: str, reason: str) -> None:
        with self._session_factory() as db:
            record = db.get(SerialSession, session_id)
            if record is not None and record.ended_at is None:
                record.ended_at = datetime.now(UTC)
                record.status = status
                record_event(
                    db,
                    project_id,
                    "serial_disconnected",
                    f"Serial disconnected ({reason})",
                    related_entity_type="serial_session",
                    related_entity_id=session_id,
                )
                db.commit()
        self._enforce_retention(project_id)

    def _enforce_retention(self, project_id: int) -> None:
        removed: list[int] = []
        with self._session_factory() as db:
            rows = db.query(SerialSession).filter(SerialSession.project_id == project_id).order_by(SerialSession.started_at.desc()).all()
            total = sum(self._session_file_bytes(row) for row in rows)
            keep_count = self._settings.serial_max_retained_sessions
            keep_bytes = self._settings.serial_max_retained_bytes
            for index, row in enumerate(rows):
                size = self._session_file_bytes(row)
                if index >= keep_count or total > keep_bytes:
                    for file in self._session_files(row):
                        delete_after_commit(db, file)
                    total -= size
                    removed.append(row.id)
                    db.delete(row)
            if removed:
                record_event(
                    db,
                    project_id,
                    "serial_retention_applied",
                    f"Removed {len(removed)} old serial session(s) to enforce {keep_count} sessions / {keep_bytes} bytes.",
                    metadata={"removed_session_ids": removed, "max_sessions": keep_count, "max_bytes": keep_bytes},
                )
                db.commit()
        if removed:
            self._hub.publish(
                project_id,
                {"type": "serial_retention", "removed_session_ids": removed, "max_sessions": keep_count, "max_bytes": keep_bytes},
            )

    @staticmethod
    def _session_files(record: SerialSession) -> list[Path]:
        if not record.log_file_path:
            return []
        path = Path(record.log_file_path)
        return [candidate for candidate in path.parent.glob(f"{path.stem}*{path.suffix}") if candidate.is_file()]

    @classmethod
    def _session_file_bytes(cls, record: SerialSession) -> int:
        return sum(path.stat().st_size for path in cls._session_files(record))

    @classmethod
    def _delete_session_files(cls, record: SerialSession) -> None:
        for path in cls._session_files(record):
            path.unlink(missing_ok=True)

    def export_session(self, session_id: int) -> Path:
        with self._session_factory() as db:
            record = db.get(SerialSession, session_id)
            if record is None:
                raise LookupError("Serial session not found")
            export_path = project_dir(record.project_id, "exports") / f"serial-session-{session_id}.txt"
            entries = db.query(SerialEntry).filter(SerialEntry.session_id == session_id).order_by(SerialEntry.id).all()
            export_path.write_text("".join(f"{entry.timestamp.isoformat()} {entry.content}\n" for entry in entries), encoding="utf-8")
            return export_path


hub = WebSocketHub()
_manager: SerialManager | None = None


def get_serial_manager() -> SerialManager:
    global _manager
    if _manager is None:
        from app.db.session import get_session_factory

        _manager = SerialManager(get_session_factory(), hub)
    return _manager


async def shutdown_serial_manager() -> None:
    global _manager
    manager, _manager = _manager, None
    if manager is not None:
        await manager.shutdown()
    hub.clear()


def reset_manager_for_tests() -> None:
    global _manager
    _manager = None
    hub.clear()
