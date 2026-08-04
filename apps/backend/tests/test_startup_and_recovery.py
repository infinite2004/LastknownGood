"""Phase 2 startup, migration, backup, recovery, and shutdown acceptance tests."""

from __future__ import annotations

import asyncio
import json
import sqlite3
import stat
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import create_engine, text

from app.core.bootstrap import bootstrap_application, shutdown_application
from app.core.config import Settings
from app.core.instance_lock import InstanceAlreadyRunningError, InstanceLock
from app.core.paths import ensure_data_dirs
from app.core.startup import StartupPhase, StartupStatusStore, startup_status
from app.db import base as db_base
from app.db.base import Base
from app.db.migrations import (
    DatabaseStartupError,
    create_database_backup,
    database_path,
    prepare_database,
    read_backup_manifest,
    restore_database_backup,
)
from app.db.models import entities  # noqa: F401 - register metadata


def _settings(root: Path) -> Settings:
    return Settings(data_dir=root, seed_demo_project=False, enable_fake_serial=True)


def _query(path: Path, sql: str) -> Any:
    with sqlite3.connect(path) as connection:
        row = connection.execute(sql).fetchone()
    return row[0] if row is not None else None


def test_new_install_creates_private_layout_and_migrated_database(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "application-data")
    root = ensure_data_dirs(settings)
    result = prepare_database(settings)

    assert result.created is True
    assert result.migrated is True
    assert result.current_revision == result.target_revision == "0003"
    assert _query(database_path(settings), "SELECT version_num FROM alembic_version") == "0003"
    assert stat.S_IMODE(root.stat().st_mode) == 0o700
    assert stat.S_IMODE((root / "settings").stat().st_mode) == 0o700


def test_existing_current_database_gets_startup_backup_without_data_loss(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    prepare_database(settings)
    path = database_path(settings)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO board_profiles (key, name, default_baud_rate, supported) VALUES (?, ?, ?, ?)",
            ("preserved", "Preserved Board", 115200, 1),
        )

    result = prepare_database(settings)

    assert result.migrated is False
    assert result.backup_path is not None
    assert result.backup_path.parent.name == "app-start"
    assert _query(path, "SELECT COUNT(*) FROM board_profiles WHERE key='preserved'") == 1
    manifest = read_backup_manifest(result.backup_path)
    assert manifest.kind == "app-start"
    assert manifest.source_revision == "0003"


def test_unversioned_existing_database_is_backed_up_then_migrated(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    path = database_path(settings)
    engine = create_engine(settings.resolved_database_url)
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(
            text("INSERT INTO board_profiles (key, name, default_baud_rate, supported) VALUES ('legacy', 'Legacy Board', 9600, 1)")
        )
    engine.dispose()

    result = prepare_database(settings)

    assert result.previous_revision is None
    assert result.current_revision == "0003"
    assert result.backup_path is not None
    assert result.backup_path.parent.name == "pre-migration"
    assert _query(path, "SELECT COUNT(*) FROM board_profiles WHERE key='legacy'") == 1


def test_backup_checksums_and_restore_round_trip(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    prepared = prepare_database(settings)
    path = database_path(settings)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO board_profiles (key, name, default_baud_rate, supported) VALUES (?, ?, ?, ?)",
            ("recover-me", "Recovery Board", 57600, 1),
        )
    backup = create_database_backup(
        settings,
        "app-start",
        source_revision=prepared.current_revision,
        target_revision=prepared.target_revision,
    )
    assert backup is not None
    manifest = read_backup_manifest(backup)
    assert manifest.recovery_file in manifest.files
    assert len(manifest.files[manifest.recovery_file]) == 64

    with sqlite3.connect(path) as connection:
        connection.execute("DELETE FROM board_profiles WHERE key='recover-me'")
    restore_database_backup(settings, backup)

    assert _query(path, "SELECT COUNT(*) FROM board_profiles WHERE key='recover-me'") == 1


def test_invalid_backup_is_rejected_before_restore(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    prepared = prepare_database(settings)
    backup = create_database_backup(
        settings,
        "app-start",
        source_revision=prepared.current_revision,
        target_revision=prepared.target_revision,
    )
    assert backup is not None
    manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
    (backup / manifest["recovery_file"]).write_bytes(b"tampered")

    with pytest.raises(DatabaseStartupError, match="checksum") as raised:
        restore_database_backup(settings, backup)
    assert raised.value.code == "backup_invalid"


def test_failed_migration_preserves_recovery_backup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    engine = create_engine(settings.resolved_database_url)
    Base.metadata.create_all(engine)
    engine.dispose()

    def fail_upgrade(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("simulated migration failure")

    monkeypatch.setattr("app.db.migrations.command.upgrade", fail_upgrade)
    with pytest.raises(DatabaseStartupError) as raised:
        prepare_database(settings)

    assert raised.value.code == "migration_failed"
    assert raised.value.backup_path is not None
    read_backup_manifest(raised.value.backup_path)


def test_corrupt_database_fails_closed_and_releases_instance_lock(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    database_path(settings).write_bytes(b"not a sqlite database")

    with pytest.raises(DatabaseStartupError) as raised:
        bootstrap_application(settings)
    assert raised.value.code == "database_corrupt"
    assert startup_status.snapshot().phase is StartupPhase.FAILED

    lock = InstanceLock(tmp_path / "settings" / "application.lock")
    lock.acquire()
    lock.release()


def test_duplicate_instance_is_rejected_and_lock_release_is_idempotent(tmp_path: Path) -> None:
    lock_path = tmp_path / "settings" / "application.lock"
    first = InstanceLock(lock_path)
    second = InstanceLock(lock_path)
    first.acquire()
    try:
        with pytest.raises(InstanceAlreadyRunningError):
            second.acquire()
    finally:
        first.release()
        first.release()

    second.acquire()
    second.release()


def test_sqlite_connections_receive_required_pragmas(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    engine = create_engine(settings.resolved_database_url)
    try:
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert connection.exec_driver_sql("PRAGMA journal_mode").scalar_one().lower() == "wal"
            assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 5000
    finally:
        engine.dispose()


def test_sqlite_pragma_failure_aborts_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    connection = sqlite3.connect(":memory:")
    monkeypatch.setattr(db_base, "_SQLITE_PRAGMAS", ("INVALID SQL",))
    try:
        with pytest.raises(sqlite3.Error):
            db_base._apply_sqlite_pragmas(connection, None)
    finally:
        connection.close()


def test_startup_status_write_failure_is_not_silenced(tmp_path: Path) -> None:
    store = StartupStatusStore()
    store.configure_status_file(tmp_path / "missing" / "startup-status.json")

    with pytest.raises(OSError):
        store.update(StartupPhase.CHECKING_DATABASE, "Checking the database.")


def test_bootstrap_restores_persisted_watcher_and_shutdown_is_repeatable(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "data")
    firmware = tmp_path / "firmware"
    firmware.mkdir()
    first = bootstrap_application(settings)
    path = database_path(settings)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO projects (name, status, workflow_state, firmware_path, created_at, updated_at) "
            "VALUES (?, 'setup', 'project_ready', ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
            ("Persisted Project", str(firmware)),
        )
    asyncio.run(shutdown_application(first))
    asyncio.run(shutdown_application(first))

    second = bootstrap_application(settings)
    try:
        assert second.restored_watchers == 1
        assert second.unavailable_watchers == 0
        assert second.watch_manager.live_thread_count() == 1
        assert startup_status.snapshot().phase is StartupPhase.READY
        persisted_status = json.loads((settings.data_dir / "settings" / "startup-status.json").read_text(encoding="utf-8"))
        assert persisted_status["phase"] == "ready"
        assert persisted_status["database_revision"] == "0003"
    finally:
        asyncio.run(shutdown_application(second))
        asyncio.run(shutdown_application(second))
    assert second.watch_manager.live_thread_count() == 0
    assert second.instance_lock.acquired is False
