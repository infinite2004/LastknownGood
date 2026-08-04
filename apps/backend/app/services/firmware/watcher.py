"""Firmware directory watcher (watchdog). Filters to supported source files,
hashes changes, records timeline events, and broadcasts over the WS hub.

Files are only ever read and hashed — never executed or imported.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.domain.hashing import is_tracked_firmware_file, sha256_file
from app.services.timeline import record_event

logger = logging.getLogger(__name__)
_DEBOUNCE_SECONDS = 1.0


class FirmwareWatchManager:
    def __init__(self, session_factory: sessionmaker[Session], publish) -> None:
        self._session_factory = session_factory
        self._publish = publish  # callable(project_id, message)
        self._observers: dict[int, Any] = {}
        self._last_seen: dict[tuple[int, str], tuple[float, str]] = {}
        self._lock = threading.Lock()

    def watch(self, project_id: int, firmware_path: str) -> bool:
        try:
            from watchdog.observers import Observer
            from watchdog.events import FileSystemEventHandler
        except ImportError:
            logger.warning("watchdog is not installed; firmware watching disabled.")
            return False
        root = Path(firmware_path)
        if not root.is_dir():
            return False
        self.unwatch(project_id)
        manager = self

        class Handler(FileSystemEventHandler):
            def on_modified(self, event):  # noqa: ANN001
                if not event.is_directory:
                    manager._on_change(project_id, root, Path(event.src_path), "modified")

            def on_created(self, event):  # noqa: ANN001
                if not event.is_directory:
                    manager._on_change(project_id, root, Path(event.src_path), "created")

            def on_deleted(self, event):  # noqa: ANN001
                if not event.is_directory:
                    manager._on_change(project_id, root, Path(event.src_path), "deleted")

        observer = Observer()
        observer.schedule(Handler(), str(root), recursive=True)
        observer.daemon = True
        observer.start()
        with self._lock:
            self._observers[project_id] = observer
        return True

    def unwatch(self, project_id: int) -> None:
        with self._lock:
            observer = self._observers.pop(project_id, None)
        if observer is not None:
            observer.stop()

    def shutdown(self) -> None:
        for project_id in list(self._observers):
            self.unwatch(project_id)

    def _on_change(self, project_id: int, root: Path, path: Path, kind: str) -> None:
        try:
            relative = path.relative_to(root).as_posix()
        except ValueError:
            return
        if not is_tracked_firmware_file(relative):
            return
        digest = ""
        if kind != "deleted" and path.is_file():
            try:
                digest = sha256_file(path)
            except OSError:
                return
        key = (project_id, relative)
        now = time.monotonic()
        with self._lock:
            previous = self._last_seen.get(key)
            if previous and now - previous[0] < _DEBOUNCE_SECONDS and previous[1] == digest:
                return
            self._last_seen[key] = (now, digest)
        with self._session_factory() as db:
            record_event(
                db, project_id, "firmware_changed",
                f"Firmware file {kind}: {relative}",
                metadata={"path": relative, "sha256": digest, "kind": kind},
            )
            db.commit()
        self._publish(project_id, {"type": "firmware_changed", "path": relative, "kind": kind, "sha256": digest})


_watch_manager: FirmwareWatchManager | None = None


def get_watch_manager() -> FirmwareWatchManager:
    global _watch_manager
    if _watch_manager is None:
        from app.db.session import get_session_factory
        from app.services.serial.manager import hub

        _watch_manager = FirmwareWatchManager(get_session_factory(), hub.publish)
    return _watch_manager
