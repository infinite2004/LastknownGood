"""Observable startup state shared by bootstrap and readiness endpoints."""

from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any


class StartupPhase(StrEnum):
    CREATED = "created"
    PREPARING_DIRECTORIES = "preparing_directories"
    ACQUIRING_INSTANCE_LOCK = "acquiring_instance_lock"
    CHECKING_DATABASE = "checking_database"
    BACKING_UP = "backing_up"
    MIGRATING_DATABASE = "migrating_database"
    SEEDING_REFERENCE_DATA = "seeding_reference_data"
    RESTORING_WATCHERS = "restoring_watchers"
    READY = "ready"
    FAILED = "failed"
    STOPPED = "stopped"


@dataclass(frozen=True)
class StartupSnapshot:
    phase: StartupPhase
    message: str
    updated_at: str
    error_code: str | None = None
    backup_path: str | None = None
    database_revision: str | None = None
    target_revision: str | None = None
    restored_watchers: int = 0
    unavailable_watchers: int = 0

    def as_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["phase"] = self.phase.value
        result["ready"] = self.phase is StartupPhase.READY
        return result


class StartupStatusStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._snapshot = self._new_snapshot(StartupPhase.CREATED, "Startup has not begun.")
        self._status_file: Path | None = None

    @staticmethod
    def _new_snapshot(phase: StartupPhase, message: str, **values: Any) -> StartupSnapshot:
        return StartupSnapshot(phase=phase, message=message, updated_at=datetime.now(UTC).isoformat(), **values)

    def update(self, phase: StartupPhase, message: str, **values: Any) -> StartupSnapshot:
        snapshot = self._new_snapshot(phase, message, **values)
        with self._lock:
            self._snapshot = snapshot
            status_file = self._status_file
        if status_file is not None:
            try:
                staging = status_file.with_suffix(".tmp")
                staging.write_text(json.dumps(snapshot.as_dict(), sort_keys=True) + "\n", encoding="utf-8")
                staging.chmod(0o600)
                staging.replace(status_file)
            except OSError:
                pass
        return snapshot

    def configure_status_file(self, path: Path) -> None:
        with self._lock:
            self._status_file = path

    def snapshot(self) -> StartupSnapshot:
        with self._lock:
            return self._snapshot


startup_status = StartupStatusStore()
