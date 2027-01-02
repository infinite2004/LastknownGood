"""Engine and session factory."""

from __future__ import annotations

import threading
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.orm.exc import StaleDataError

from app.core.artifacts import artifact_barrier  # noqa: F401 - registers transaction barrier hooks
from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.db.base import Base

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None
_lock = threading.Lock()


def get_engine(settings: Settings | None = None) -> Engine:
    global _engine, _session_factory
    with _lock:
        if _engine is None:
            resolved = settings or get_settings()
            _engine = create_engine(resolved.resolved_database_url, connect_args={"check_same_thread": False})
            _session_factory = sessionmaker(bind=_engine, expire_on_commit=False, info={"lkg_data_root": str(resolved.data_dir)})
        elif settings is not None and str(_engine.url) != settings.resolved_database_url:
            raise RuntimeError("The database engine is already configured for a different application data directory.")
        return _engine


def get_session_factory(settings: Settings | None = None) -> sessionmaker[Session]:
    get_engine(settings)
    factory = _session_factory
    if factory is None:  # pragma: no cover - get_engine always sets it
        raise RuntimeError("Database session factory is not initialised.")
    return factory


def configure_engine(settings: Settings) -> sessionmaker[Session]:
    """Install the bootstrap-selected database as the process-wide engine."""
    dispose_engine()
    return get_session_factory(settings)


def init_db() -> None:
    """Create tables if migrations haven't run (tests / first boot fallback).

    Production packaging runs `alembic upgrade head` at sidecar startup; this
    is idempotent alongside it.
    """
    from app.db.models import entities  # noqa: F401 - register models

    Base.metadata.create_all(get_engine())


def get_db() -> Iterator[Session]:
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except (IntegrityError, StaleDataError) as error:
        session.rollback()
        raise ApplicationError(status_code=409, detail="This change conflicts with current project data. Refresh and retry.") from error
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def dispose_engine() -> None:
    """Close every pooled connection and drop the engine. Idempotent.

    Callers must stop background threads first — see
    ``app.main.shutdown_resources`` for the required ordering.
    """
    global _engine, _session_factory
    with _lock:
        engine, _engine = _engine, None
        _session_factory = None
    if engine is not None:
        engine.dispose()


# Test teardown uses the same code path as application shutdown.
reset_engine_for_tests = dispose_engine
