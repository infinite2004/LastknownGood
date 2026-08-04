"""Firmware watcher lifecycle (spec Stage 1.3).

The defect these tests lock down: `Observer.stop()` was called without
`join()`, so an observer thread survived its owner's teardown and wrote a
`firmware_changed` timeline event into a *later* test's database, raising
`FOREIGN KEY constraint failed` from a background thread while the suite still
reported green.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

import pytest

from app.services.firmware.watcher import (
    FirmwareWatchManager,
    get_watch_manager,
    reset_watch_manager_for_tests,
    set_watch_manager,
)

from .conftest import live_watchdog_threads

_SETTLE_SECONDS = 2.0


def _collect(sink: list[tuple[int, dict[str, Any]]]) -> Any:
    def publish(project_id: int, message: dict[str, Any]) -> None:
        sink.append((project_id, message))

    return publish


def _wait_until(predicate: Any, timeout: float = _SETTLE_SECONDS) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


@pytest.fixture()
def firmware_dir(tmp_path: Path) -> Path:
    root = tmp_path / "firmware"
    root.mkdir()
    (root / "main.ino").write_text("void setup() {}\n", encoding="utf-8")
    return root


def _manager(session_factory: Any, sink: list[tuple[int, dict[str, Any]]]) -> FirmwareWatchManager:
    manager = FirmwareWatchManager(session_factory, _collect(sink))
    set_watch_manager(manager)
    return manager


def _explode(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("the watch manager must not open a database session after shutdown")


# --- stop and join ---------------------------------------------------------


def test_unwatch_joins_the_observer_thread(firmware_dir: Path) -> None:
    manager = _manager(_explode, [])
    assert manager.watch(1, str(firmware_dir)) is True
    assert manager.live_thread_count() == 1

    manager.unwatch(1)

    assert manager.is_watching(1) is False
    # The point of join(): the thread is already gone when unwatch returns.
    assert manager.live_thread_count() == 0
    assert live_watchdog_threads() == []


def test_shutdown_stops_and_joins_every_observer(tmp_path: Path) -> None:
    roots = []
    for index in range(3):
        root = tmp_path / f"fw{index}"
        root.mkdir()
        roots.append(root)

    manager = _manager(_explode, [])
    for index, root in enumerate(roots, start=1):
        assert manager.watch(index, str(root)) is True
    assert manager.live_thread_count() == 3

    manager.shutdown()

    assert manager.live_thread_count() == 0
    assert manager.status() == []
    assert live_watchdog_threads() == []


def test_shutdown_is_idempotent(firmware_dir: Path) -> None:
    manager = _manager(_explode, [])
    manager.watch(1, str(firmware_dir))

    manager.shutdown()
    manager.shutdown()  # must not raise
    manager.shutdown()

    assert manager.live_thread_count() == 0


def test_unwatch_is_idempotent_and_safe_for_unknown_projects() -> None:
    manager = _manager(_explode, [])
    manager.unwatch(999)  # never watched
    manager.unwatch(999)
    assert manager.status() == []


# --- no writes after shutdown ----------------------------------------------


def test_closed_manager_refuses_new_watches(firmware_dir: Path) -> None:
    manager = _manager(_explode, [])
    manager.shutdown()

    assert manager.watch(1, str(firmware_dir)) is False
    assert manager.live_thread_count() == 0


def test_change_after_shutdown_never_touches_the_database(firmware_dir: Path) -> None:
    """A late in-flight callback must be a no-op, not a write through a dead engine.

    `_explode` stands in for a session factory whose engine has been disposed:
    if the manager opens a session after shutdown, the test fails loudly.
    """
    manager = _manager(_explode, [])
    manager.watch(1, str(firmware_dir))
    manager.shutdown()

    # Drive the handler directly — this is exactly the race that a stopped-but-
    # not-joined observer used to lose.
    manager._on_change(1, firmware_dir, firmware_dir / "main.ino", "modified")


def test_change_after_unwatch_never_touches_the_database(firmware_dir: Path) -> None:
    manager = _manager(_explode, [])
    manager.watch(1, str(firmware_dir))
    manager.unwatch(1)

    manager._on_change(1, firmware_dir, firmware_dir / "main.ino", "modified")


# --- the watcher still does its job ---------------------------------------


def test_watching_records_and_publishes_a_tracked_change(client: Any, project: Any, firmware_dir: Path) -> None:
    """End-to-end: a real filesystem edit produces a timeline event.

    Uses the `client` fixture so a real project row exists — the original bug
    was precisely a write for a project_id that did not exist.
    """
    from app.db.session import get_session_factory

    sink: list[tuple[int, dict[str, Any]]] = []
    manager = _manager(get_session_factory(), sink)
    project_id = int(project["id"])
    assert manager.watch(project_id, str(firmware_dir)) is True
    try:
        (firmware_dir / "main.ino").write_text("void setup() { /* edited */ }\n", encoding="utf-8")
        assert _wait_until(lambda: any(m["path"] == "main.ino" for _, m in sink)), f"no publish observed: {sink}"
    finally:
        manager.shutdown()

    timeline = client.get(f"/api/v1/projects/{project_id}/timeline").json()
    assert any(event["event_type"] == "firmware_changed" for event in timeline)


def test_untracked_files_are_ignored(firmware_dir: Path) -> None:
    manager = _manager(_explode, [])
    manager.watch(1, str(firmware_dir))
    try:
        # `_explode` would fire if a .log file were treated as firmware.
        manager._on_change(1, firmware_dir, firmware_dir / "build.log", "created")
    finally:
        manager.shutdown()


def test_watch_rejects_a_path_that_is_not_a_directory(tmp_path: Path) -> None:
    manager = _manager(_explode, [])
    missing = tmp_path / "nope"
    assert manager.watch(1, str(missing)) is False

    plain_file = tmp_path / "file.txt"
    plain_file.write_text("x", encoding="utf-8")
    assert manager.watch(1, str(plain_file)) is False
    assert manager.live_thread_count() == 0


def test_rewatching_replaces_rather_than_leaks(tmp_path: Path) -> None:
    first, second = tmp_path / "a", tmp_path / "b"
    first.mkdir()
    second.mkdir()

    manager = _manager(_explode, [])
    manager.watch(1, str(first))
    manager.watch(1, str(second))
    try:
        assert manager.live_thread_count() == 1
        statuses = manager.status()
        assert len(statuses) == 1
        assert statuses[0].firmware_path == str(second)
    finally:
        manager.shutdown()


# --- the process-wide holder ----------------------------------------------


def test_reset_helper_shuts_the_manager_down_rather_than_dropping_it(firmware_dir: Path) -> None:
    """Dropping the reference alone would leave observer threads running."""
    manager = _manager(_explode, [])
    manager.watch(1, str(firmware_dir))
    assert manager.live_thread_count() == 1

    reset_watch_manager_for_tests()

    assert manager.live_thread_count() == 0
    assert live_watchdog_threads() == []


def test_get_watch_manager_returns_a_single_instance(client: Any) -> None:
    reset_watch_manager_for_tests()
    assert get_watch_manager() is get_watch_manager()


def test_status_reports_watcher_health(tmp_path: Path) -> None:
    root = tmp_path / "fw"
    root.mkdir()
    manager = _manager(_explode, [])
    manager.watch(7, str(root))
    try:
        statuses = manager.status()
        assert len(statuses) == 1
        assert statuses[0].as_dict() == {"project_id": 7, "firmware_path": str(root), "alive": True}
    finally:
        manager.shutdown()


def test_concurrent_watch_and_shutdown_leaks_nothing(tmp_path: Path) -> None:
    """Race watch() against shutdown(); either outcome is fine, a leak is not."""
    roots = []
    for index in range(8):
        root = tmp_path / f"r{index}"
        root.mkdir()
        roots.append(root)

    manager = _manager(_explode, [])
    errors: list[BaseException] = []

    def watcher(index: int, root: Path) -> None:
        try:
            manager.watch(index, str(root))
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=watcher, args=(i, r)) for i, r in enumerate(roots, start=1)]
    for thread in threads:
        thread.start()
    manager.shutdown()
    for thread in threads:
        thread.join(timeout=10)

    manager.shutdown()
    assert errors == []
    assert manager.live_thread_count() == 0
    assert live_watchdog_threads() == []
