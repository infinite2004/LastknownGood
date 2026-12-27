"""Phase 2 startup, migration, backup, recovery, and shutdown acceptance tests."""

from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import stat
from contextlib import closing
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
    with closing(sqlite3.connect(path)) as connection:
        row = connection.execute(sql).fetchone()
    return row[0] if row is not None else None


def test_new_install_creates_private_layout_and_migrated_database(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "application-data")
    root = ensure_data_dirs(settings)
    result = prepare_database(settings)

    assert result.created is True
    assert result.migrated is True
    assert result.current_revision == result.target_revision == "0010"
    assert _query(database_path(settings), "SELECT version_num FROM alembic_version") == "0010"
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
    assert manifest.source_revision == "0010"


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
    assert result.current_revision == "0010"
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
        assert persisted_status["database_revision"] == "0010"
    finally:
        asyncio.run(shutdown_application(second))
        asyncio.run(shutdown_application(second))
    assert second.watch_manager.live_thread_count() == 0
    assert second.instance_lock.acquired is False


def test_restore_corrupt_database_preserves_raw_bytes_and_excludes_quarantine(tmp_path: Path) -> None:
    from app.recovery_cli import restore_latest

    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    prepare_database(settings)
    path = database_path(settings)
    with closing(sqlite3.connect(path)) as sql, sql:
        sql.execute("INSERT INTO board_profiles (key,name,default_baud_rate,supported) VALUES ('recoverable','Synthetic',115200,1)")
    backup = create_database_backup(settings, "app-start", source_revision="0010", target_revision="0010")
    assert backup is not None
    damaged = b"not a database -- synthetic damage"
    path.write_bytes(damaged)
    result = restore_latest(settings)
    preserved = Path(result["safety_backup"])
    assert preserved.parent.name == "damaged-pre-restore"
    assert (preserved / "source.sqlite3").read_bytes() == damaged
    manifest = json.loads((preserved / "manifest.json").read_text())
    assert manifest["recoverable"] is False
    assert manifest["files"]["source.sqlite3"] == hashlib.sha256(damaged).hexdigest()
    assert stat.S_IMODE(preserved.stat().st_mode) == 0o700
    assert stat.S_IMODE((preserved / "source.sqlite3").stat().st_mode) == 0o600
    assert _query(path, "SELECT COUNT(*) FROM board_profiles WHERE key='recoverable'") == 1
    # Quarantine must never become the next restore candidate.
    assert Path(restore_latest(settings)["restored_from"]) == backup


def test_corrupt_backup_refuses_before_touching_damaged_database(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    ready = prepare_database(settings)
    backup = create_database_backup(settings, "app-start", source_revision=ready.current_revision, target_revision=ready.target_revision)
    assert backup is not None
    path = database_path(settings)
    damaged = b"synthetic database damage"
    path.write_bytes(damaged)
    source = backup / "database.sqlite3"
    source.write_bytes(b"not SQLite")
    manifest_path = backup / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["files"]["database.sqlite3"] = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(DatabaseStartupError):
        restore_database_backup(settings, backup)
    assert path.read_bytes() == damaged
    assert not (tmp_path / "backups" / "damaged-pre-restore").exists()


def test_damaged_database_preservation_failure_never_overwrites_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    ready = prepare_database(settings)
    backup = create_database_backup(settings, "app-start", source_revision=ready.current_revision, target_revision=ready.target_revision)
    assert backup is not None
    path = database_path(settings)
    original = b"damage to preserve"
    path.write_bytes(original)

    def fail_copy(*args: Any, **kwargs: Any) -> None:
        raise OSError("synthetic disk failure")

    monkeypatch.setattr("app.db.migrations.shutil.copyfileobj", fail_copy)
    with pytest.raises(OSError):
        restore_database_backup(settings, backup)
    assert path.read_bytes() == original


def test_manifest_rejects_unbound_recovery_file_and_symlink(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    ready = prepare_database(settings)
    backup = create_database_backup(settings, "app-start", source_revision=ready.current_revision, target_revision=ready.target_revision)
    assert backup is not None
    manifest_path = backup / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["recovery_file"] = "unbound.sqlite3"
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(DatabaseStartupError, match="unsupported recovery"):
        restore_database_backup(settings, backup)
    manifest["recovery_file"] = "database.sqlite3"
    manifest_path.write_text(json.dumps(manifest))
    source = backup / "database.sqlite3"
    alias = tmp_path / "synthetic-copy.sqlite3"
    source.rename(alias)
    source.symlink_to(alias)
    with pytest.raises(DatabaseStartupError, match="checksum"):
        restore_database_backup(settings, backup)


def test_interrupted_serial_closes_once_at_startup_without_reconnect(tmp_path: Path) -> None:
    from app.db.models.entities import Project, SerialEntry, SerialSession, TimelineEvent

    settings = _settings(tmp_path)
    first = bootstrap_application(settings)
    try:
        with first.session_factory() as db:
            project = Project(name="Interrupted synthetic session")
            db.add(project)
            db.flush()
            session = SerialSession(project_id=project.id, port="FAKE-ESP32", baud_rate=115200, status="active")
            db.add(session)
            db.flush()
            db.add(SerialEntry(session_id=session.id, direction="rx", content="Retained synthetic line"))
            pid, sid = project.id, session.id
            db.commit()
    finally:
        asyncio.run(shutdown_application(first))
    for _ in range(2):
        reopened = bootstrap_application(settings)
        try:
            assert reopened.serial_manager.status(pid).state == "disconnected"
            with reopened.session_factory() as db:
                record = db.get(SerialSession, sid)
                assert record is not None and record.status == "error" and record.ended_at is not None
                assert db.query(SerialEntry).filter_by(session_id=sid).one().content == "Retained synthetic line"
                events = (
                    db.query(TimelineEvent).filter_by(project_id=pid, related_entity_type="serial_session", related_entity_id=sid).all()
                )
                assert len(events) == 1 and "interrupted" in events[0].title
        finally:
            asyncio.run(shutdown_application(reopened))


def test_interrupted_restore_finishes_before_sqlite_open_and_preserves_sidecars(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.db.migrations import database_restore_pending

    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    prepare_database(settings)
    destination = database_path(settings)
    with closing(sqlite3.connect(destination)) as sql, sql:
        sql.execute("INSERT INTO board_profiles(key,name,default_baud_rate,supported) VALUES ('recoverable','Synthetic',115200,1)")
    backup = create_database_backup(settings, "app-start", source_revision="0010", target_revision="0010")
    assert backup is not None
    original = {"source.sqlite3": b"damaged db", "source-wal": b"old WAL pages", "source-shm": b"old SHM", "source-journal": b"old journal"}
    for suffix in ("", "-wal", "-shm", "-journal"):
        Path(f"{destination}{suffix}").write_bytes(original[f"source{suffix or '.sqlite3'}"])
    replace_file = Path.replace

    def interrupt_at_activation(self: Path, target: Path) -> Path:
        if Path(target) == destination and self.parent.name.startswith(".activate-"):
            raise OSError("synthetic interruption after sidecar removal")
        return replace_file(self, target)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", interrupt_at_activation)
        with pytest.raises(DatabaseStartupError, match="Pending database restore"):
            restore_database_backup(settings, backup)
    assert database_restore_pending(settings)
    assert destination.read_bytes() == original["source.sqlite3"]
    saved = next((tmp_path / "backups" / "damaged-pre-restore").iterdir())
    assert all((saved / name).read_bytes() == data for name, data in original.items())
    assert not any(Path(f"{destination}{suffix}").exists() for suffix in ("-wal", "-shm", "-journal"))
    # Previously approved restore is completed before prepare_database opens SQLite.
    prepare_database(settings)
    assert not database_restore_pending(settings)
    assert _query(destination, "SELECT COUNT(*) FROM board_profiles WHERE key='recoverable'") == 1


def test_changed_raw_evidence_blocks_pending_restore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.db.migrations import database_restore_pending

    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    prepare_database(settings)
    destination = database_path(settings)
    backup = create_database_backup(settings, "app-start", source_revision="0010", target_revision="0010")
    assert backup is not None
    destination.write_bytes(b"damaged")
    replace_file = Path.replace

    def interrupt(self: Path, target: Path) -> Path:
        if Path(target) == destination and self.parent.name.startswith(".activate-"):
            raise OSError("synthetic interruption")
        return replace_file(self, target)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", interrupt)
        with pytest.raises(DatabaseStartupError):
            restore_database_backup(settings, backup)
    saved = next((tmp_path / "backups" / "damaged-pre-restore").iterdir())
    (saved / "source.sqlite3").write_bytes(b"altered evidence")
    with pytest.raises(DatabaseStartupError, match="Pending database restore"):
        prepare_database(settings)
    assert database_restore_pending(settings) and destination.read_bytes() == b"damaged"


def test_restore_rejects_manifest_revision_mismatch(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    ensure_data_dirs(settings)
    prepare_database(settings)
    destination = database_path(settings)
    backup = create_database_backup(settings, "app-start", source_revision="0010", target_revision="0010")
    assert backup is not None
    before = destination.read_bytes()
    manifest_path = backup / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["source_revision"] = "0009"
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(DatabaseStartupError, match="revision"):
        restore_database_backup(settings, backup)
    assert destination.read_bytes() == before
