"""Firmware directory watcher (watchdog). Filters to supported source files,
hashes changes, records timeline events, and broadcasts over the WS hub.

Files are only ever read and hashed — never executed or imported.

Lifecycle contract (spec Stage 1.3):

* Every observer that is started is later stopped **and joined**.
* ``unwatch`` and ``shutdown`` are idempotent and safe to call concurrently.
* After ``shutdown`` the manager is closed: a late filesystem callback that is
  already in flight becomes a no-op instead of writing through a session
  factory whose engine may already be disposed.
* No watcher thread outlives ``shutdown``; if one refuses to stop we log a
  warning rather than hanging the process.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from sqlalchemy.orm import Session, sessionmaker

from app.domain.hashing import is_tracked_firmware_file, sha256_file
from app.services.timeline import record_event

if TYPE_CHECKING:  # pragma: no cover - typing only
    from watchdog.observers.api import BaseObserver

logger = logging.getLogger(__name__)

_DEBOUNCE_SECONDS = 1.0
_JOIN_TIMEOUT_SECONDS = 5.0


class PublishCallback(Protocol):
    """Fan-out sink for watcher notifications (the WebSocket hub in practice)."""

    def __call__(self, project_id: int, message: dict[str, Any]) -> None: ...


class WatcherStatus:
    """Immutable snapshot of one watched directory, for health reporting."""

    __slots__ = ("alive", "firmware_path", "project_id")

    def __init__(self, project_id: int, firmware_path: str, alive: bool) -> None:
        self.project_id = project_id
        self.firmware_path = firmware_path
        self.alive = alive

    def as_dict(self) -> dict[str, Any]:
        return {"project_id": self.project_id, "firmware_path": self.firmware_path, "alive": self.alive}


class _Watch:
    __slots__ = ("observer", "root")

    def __init__(self, observer: BaseObserver, root: Path) -> None:
        self.observer = observer
        self.root = root


class FirmwareWatchManager:
    def __init__(self, session_factory: sessionmaker[Session], publish: PublishCallback) -> None:
        self._session_factory = session_factory
        self._publish = publish
        self._watches: dict[int, _Watch] = {}
        self._last_seen: dict[tuple[int, str], tuple[float, str]] = {}
        self._lock = threading.Lock()
        self._closed = False

    # -- queries -------------------------------------------------------------

    def is_watching(self, project_id: int) -> bool:
        with self._lock:
            return project_id in self._watches

    def status(self) -> list[WatcherStatus]:
        """Health snapshot of every active watcher."""
        with self._lock:
            items = list(self._watches.items())
        return [WatcherStatus(project_id, str(watch.root), bool(watch.observer.is_alive())) for project_id, watch in items]

    def live_thread_count(self) -> int:
        """Number of observer threads still alive. Must be 0 after shutdown."""
        return sum(1 for status in self.status() if status.alive)

    # -- lifecycle -----------------------------------------------------------

    def watch(self, project_id: int, firmware_path: str) -> bool:
        """Start watching ``firmware_path`` for ``project_id``.

        Replaces any existing watch for the project. Returns False (without
        raising) when watching is impossible, so callers can surface a
        recoverable message instead of failing the request.
        """
        with self._lock:
            if self._closed:
                logger.debug("Watch manager is closed; ignoring watch request for project %s", project_id)
                return False

        try:
            from watchdog.events import FileSystemEvent, FileSystemEventHandler

            if sys.platform == "darwin":
                # watchdog's native FSEvents extension can segfault while
                # invalidating a stream during otherwise-correct stop/join
                # teardown. Reliability matters more than sub-second native
                # events here, so macOS uses watchdog's portable backend.
                from watchdog.observers.polling import PollingObserver as Observer
            else:
                from watchdog.observers import Observer
        except ImportError:  # pragma: no cover - watchdog is a declared dependency
            logger.warning("watchdog is not installed; firmware watching disabled.")
            return False

        root = Path(firmware_path)
        if not root.is_dir():
            logger.warning("Firmware path for project %s is not an accessible directory: %s", project_id, root)
            return False

        # Drop any previous watch first so we never leak an observer here.
        self.unwatch(project_id)
        manager = self

        class Handler(FileSystemEventHandler):
            def on_modified(self, event: FileSystemEvent) -> None:
                if not event.is_directory:
                    manager._on_change(project_id, root, Path(str(event.src_path)), "modified")

            def on_created(self, event: FileSystemEvent) -> None:
                if not event.is_directory:
                    manager._on_change(project_id, root, Path(str(event.src_path)), "created")

            def on_deleted(self, event: FileSystemEvent) -> None:
                if not event.is_directory:
                    manager._on_change(project_id, root, Path(str(event.src_path)), "deleted")

        observer: BaseObserver = Observer(timeout=0.25)
        observer.schedule(Handler(), str(root), recursive=True)
        observer.daemon = True
        try:
            observer.start()
        except OSError as error:
            logger.warning("Could not start firmware watcher for project %s at %s: %s", project_id, root, error)
            return False

        register = False
        with self._lock:
            if not self._closed:
                self._watches[project_id] = _Watch(observer, root)
                register = True
        if not register:
            # Raced with shutdown: stop what we just started rather than leak it.
            self._stop_observer(observer, project_id)
            return False
        return True

    def unwatch(self, project_id: int) -> None:
        """Stop and join the observer for ``project_id``. Idempotent."""
        with self._lock:
            watch = self._watches.pop(project_id, None)
            self._last_seen = {key: value for key, value in self._last_seen.items() if key[0] != project_id}
        if watch is not None:
            self._stop_observer(watch.observer, project_id)

    def shutdown(self) -> None:
        """Stop and join every observer. Idempotent; safe to call twice.

        Called during application shutdown *before* database resources are
        disposed, so that no watcher thread can write through a dead engine.
        """
        with self._lock:
            already_closed = self._closed
            self._closed = True
            watches = list(self._watches.items())
            self._watches.clear()
            self._last_seen.clear()
        for project_id, watch in watches:
            self._stop_observer(watch.observer, project_id)
        if not already_closed and watches:
            logger.info("Stopped %d firmware watcher(s).", len(watches))

    def reopen(self) -> None:
        """Re-arm a closed manager. Used by tests and by watcher restoration."""
        with self._lock:
            self._closed = False

    @staticmethod
    def _stop_observer(observer: BaseObserver, project_id: int) -> None:
        try:
            observer.stop()
        except Exception:  # pragma: no cover - defensive: stop must never raise upward
            logger.exception("Error stopping firmware watcher for project %s", project_id)
        try:
            observer.join(timeout=_JOIN_TIMEOUT_SECONDS)
        except RuntimeError:  # pragma: no cover - never started
            return
        finally:
            if observer.is_alive():
                logger.warning(
                    "Firmware watcher for project %s did not stop cleanly within %.0fs",
                    project_id,
                    _JOIN_TIMEOUT_SECONDS,
                )

    # -- change handling -----------------------------------------------------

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
            # A callback already in flight when shutdown ran must not touch the
            # database — the engine behind our session factory may be disposed.
            if self._closed or project_id not in self._watches:
                return
            previous = self._last_seen.get(key)
            if previous and now - previous[0] < _DEBOUNCE_SECONDS and previous[1] == digest:
                return
            self._last_seen[key] = (now, digest)

        try:
            with self._session_factory() as db:
                record_event(
                    db,
                    project_id,
                    "firmware_changed",
                    f"Firmware file {kind}: {relative}",
                    metadata={"path": relative, "sha256": digest, "kind": kind},
                )
                db.commit()
        except Exception:
            # Never let a watcher thread die with an unhandled exception: that
            # is what previously corrupted unrelated tests.
            logger.exception("Could not record firmware change for project %s (%s)", project_id, relative)
            return
        self._publish(project_id, {"type": "firmware_changed", "path": relative, "kind": kind, "sha256": digest})


# --- Process-wide instance -------------------------------------------------
#
# Ownership belongs to the application bootstrap; this holder exists so route
# handlers can reach the live manager without threading it through every call.
# It is explicitly clearable, which is what makes test isolation possible.

_watch_manager: FirmwareWatchManager | None = None
_holder_lock = threading.Lock()


def get_watch_manager() -> FirmwareWatchManager:
    global _watch_manager
    with _holder_lock:
        if _watch_manager is None:
            from app.db.session import get_session_factory
            from app.services.serial.manager import hub

            _watch_manager = FirmwareWatchManager(get_session_factory(), hub.publish)
        return _watch_manager


def set_watch_manager(manager: FirmwareWatchManager | None) -> None:
    """Install an explicitly constructed manager (application bootstrap)."""
    global _watch_manager
    with _holder_lock:
        _watch_manager = manager


def shutdown_watch_manager() -> None:
    """Shut down and discard the process-wide manager. Idempotent.

    Shutting down before discarding is the point: dropping the reference alone
    would leave the observer threads running against a stale session factory.
    Called from application shutdown and from test teardown alike, so both
    paths exercise identical logic.
    """
    global _watch_manager
    with _holder_lock:
        manager, _watch_manager = _watch_manager, None
    if manager is not None:
        manager.shutdown()


# Mirrors app.services.serial.manager.reset_manager_for_tests naming.
reset_watch_manager_for_tests = shutdown_watch_manager
