"""Single-instance lock for one LastKnownGood data directory."""

from __future__ import annotations

import fcntl
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO


class InstanceAlreadyRunningError(RuntimeError):
    """Raised when another backend owns the data directory lock."""

    code = "instance_already_running"


class InstanceLock:
    """Advisory process lock whose open descriptor owns the lock lifetime.

    The lock file is intentionally retained after shutdown. Deleting it can
    create an inode race in which two processes each believe they own a lock.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self._handle: TextIO | None = None

    @property
    def acquired(self) -> bool:
        return self._handle is not None

    def acquire(self) -> None:
        if self._handle is not None:
            return
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        handle = self.path.open("a+", encoding="utf-8")
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            handle.close()
            raise InstanceAlreadyRunningError(f"Another LastKnownGood backend is already using {self.path.parent.parent}") from error
        handle.seek(0)
        handle.truncate()
        json.dump({"pid": os.getpid(), "acquired_at": datetime.now(UTC).isoformat()}, handle)
        handle.flush()
        os.fsync(handle.fileno())
        self._handle = handle

    def release(self) -> None:
        handle, self._handle = self._handle, None
        if handle is None:
            return
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()

    def __enter__(self) -> InstanceLock:
        self.acquire()
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.release()
