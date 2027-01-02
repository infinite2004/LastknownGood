"""Unified backend bootstrap and graceful shutdown lifecycle."""

from __future__ import annotations

import json
import logging
import os
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.instance_lock import InstanceAlreadyRunningError, InstanceLock
from app.core.logging import configure_logging
from app.core.paths import ensure_data_dirs
from app.core.startup import StartupPhase, startup_status
from app.db.migrations import DatabasePreparation, DatabaseStartupError, prepare_database, recover_pending_database_restore
from app.db.models.entities import Project, SerialSession
from app.db.session import configure_engine, dispose_engine, get_engine
from app.services.firmware.watcher import FirmwareWatchManager, set_watch_manager, shutdown_watch_manager
from app.services.preferences import load_preferences
from app.services.serial.manager import SerialManager, WebSocketHub, get_serial_manager, hub, shutdown_serial_manager
from app.services.timeline import record_event

logger = logging.getLogger(__name__)


@dataclass
class ApplicationContext:
    settings: Settings
    data_root: Path
    instance_lock: InstanceLock
    database: DatabasePreparation
    engine: Engine
    session_factory: sessionmaker[Session]
    watch_manager: FirmwareWatchManager
    serial_manager: SerialManager
    websocket_hub: WebSocketHub
    restored_watchers: int
    unavailable_watchers: int
    _shutdown_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _shutdown_started: bool = field(default=False, repr=False)

    def begin_shutdown(self) -> bool:
        with self._shutdown_lock:
            if self._shutdown_started:
                return False
            self._shutdown_started = True
            return True


def _restore_project_watchers(manager: FirmwareWatchManager, session_factory: sessionmaker[Session]) -> tuple[int, int]:
    restored = 0
    unavailable = 0
    with session_factory() as db:
        projects = db.query(Project).filter(Project.archived_at.is_(None), Project.firmware_path.isnot(None)).order_by(Project.id).all()
        for project in projects:
            if project.firmware_path and manager.watch(project.id, project.firmware_path):
                restored += 1
            else:
                unavailable += 1
    return restored, unavailable


def _reconcile_interrupted_serial(db: Session) -> None:
    """A previous process's open session is historical, never a live connection."""
    # Called inside the exclusive application lock, before the serial manager
    # is available. No physical port enumeration or automatic reconnect.
    rows = db.query(SerialSession).filter(SerialSession.ended_at.is_(None)).all()
    for session in rows:
        session.ended_at = datetime.now(UTC)
        session.status = "error"
        record_event(
            db,
            session.project_id,
            "serial_disconnected",
            "Serial session interrupted before shutdown",
            description=(
                "Retained history recovered; exact disconnect time and unrecorded data are unknown. Select a port to start a new session."
            ),
            related_entity_type="serial_session",
            related_entity_id=session.id,
        )


def bootstrap_application(settings: Settings | None = None) -> ApplicationContext:
    """Prepare every dependency before the API is considered ready."""
    resolved = settings or get_settings()
    from app.core.native_testing import validate_native_test

    validate_native_test(resolved)
    startup_status.update(StartupPhase.PREPARING_DIRECTORIES, "Preparing private application directories.")
    data_root = ensure_data_dirs(resolved)
    load_preferences(resolved)
    startup_status.configure_status_file(data_root / "settings" / "startup-status.json")
    startup_status.update(StartupPhase.PREPARING_DIRECTORIES, "Private application directories are ready.")
    configure_logging(resolved.log_level, data_root / "logs")

    instance_lock = InstanceLock(data_root / "settings" / "application.lock")

    def report_database_status(phase: str, message: str) -> None:
        startup_status.update(StartupPhase(phase), message)

    try:
        startup_status.update(StartupPhase.ACQUIRING_INSTANCE_LOCK, "Checking for another running backend.")
        instance_lock.acquire()
        from app.services.full_recovery import recover_pending_import

        recover_pending_database_restore(resolved)
        recover_pending_import(resolved)
        startup_status.update(StartupPhase.CHECKING_DATABASE, "Checking database integrity and migration state.")
        database = prepare_database(resolved, report_database_status)
        session_factory = configure_engine(resolved)
        engine = get_engine(resolved)

        from app.services.seed import seed_board_profiles, seed_demo_project

        startup_status.update(
            StartupPhase.SEEDING_REFERENCE_DATA,
            "Seeding versioned reference data.",
            backup_path=str(database.backup_path) if database.backup_path else None,
            database_revision=database.current_revision,
            target_revision=database.target_revision,
        )
        with session_factory() as db:
            seed_board_profiles(db)
            _reconcile_interrupted_serial(db)
            if resolved.seed_demo_project:
                sample = Path(__file__).resolve().parents[4] / "sample-data" / "frozen-eink-display" / "firmware"
                seed_demo_project(db, sample if sample.is_dir() else None)
            db.commit()

        startup_status.update(
            StartupPhase.RESTORING_WATCHERS,
            "Restoring firmware watchers for persisted projects.",
            backup_path=str(database.backup_path) if database.backup_path else None,
            database_revision=database.current_revision,
            target_revision=database.target_revision,
        )
        manager = FirmwareWatchManager(session_factory, hub.publish)
        set_watch_manager(manager)
        serial_manager = get_serial_manager()
        restored, unavailable = _restore_project_watchers(manager, session_factory)
        process_record = data_root / "settings" / "backend-process.json"
        process_record.write_text(json.dumps({"pid": os.getpid(), "desktop_pid": resolved.parent_pid}), encoding="utf-8")
        process_record.chmod(0o600)
        context = ApplicationContext(
            settings=resolved,
            data_root=data_root,
            instance_lock=instance_lock,
            database=database,
            engine=engine,
            session_factory=session_factory,
            watch_manager=manager,
            serial_manager=serial_manager,
            websocket_hub=hub,
            restored_watchers=restored,
            unavailable_watchers=unavailable,
        )
        startup_status.update(
            StartupPhase.READY,
            "LastKnownGood backend is ready.",
            backup_path=str(database.backup_path) if database.backup_path else None,
            database_revision=database.current_revision,
            target_revision=database.target_revision,
            restored_watchers=restored,
            unavailable_watchers=unavailable,
        )
        logger.info(
            "LastKnownGood backend ready on %s:%s (data: %s, revision: %s, watchers: %d restored/%d unavailable)",
            resolved.host,
            resolved.port,
            data_root,
            database.current_revision,
            restored,
            unavailable,
        )
        return context
    except InstanceAlreadyRunningError as error:
        startup_status.update(StartupPhase.FAILED, str(error), error_code=error.code)
        instance_lock.release()
        raise
    except DatabaseStartupError as error:
        startup_status.update(
            StartupPhase.FAILED,
            str(error),
            error_code=error.code,
            backup_path=str(error.backup_path) if error.backup_path else None,
        )
        shutdown_watch_manager()
        dispose_engine()
        instance_lock.release()
        raise
    except Exception:
        startup_status.update(StartupPhase.FAILED, "Unexpected startup failure.", error_code="startup_failed")
        shutdown_watch_manager()
        dispose_engine()
        instance_lock.release()
        raise


async def shutdown_application(context: ApplicationContext) -> None:
    """Release resources in dependency order. Safe to call repeatedly."""
    if not context.begin_shutdown():
        return
    try:
        await shutdown_serial_manager()
        shutdown_watch_manager()
        dispose_engine()
    finally:
        context.instance_lock.release()
        context.settings.launch_token = None
        for handler in logging.getLogger().handlers:
            handler.flush()
        startup_status.update(StartupPhase.STOPPED, "LastKnownGood backend stopped cleanly.")
        logger.info("LastKnownGood backend shut down cleanly.")
