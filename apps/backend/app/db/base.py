"""Declarative base, plus the SQLite pragmas every connection must carry."""

from __future__ import annotations

import logging
import sqlite3
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


# Applied to every new connection rather than once on the engine, because SQLite
# scopes all three settings per connection — and the app opens connections from
# request handlers, watcher threads, and serial pumps alike.
#
#   foreign_keys  referential integrity is off by default in SQLite
#   journal_mode  WAL lets readers proceed during a write
#   busy_timeout  wait instead of failing instantly on a locked database
_SQLITE_PRAGMAS = (
    "PRAGMA foreign_keys=ON",
    "PRAGMA journal_mode=WAL",
    "PRAGMA busy_timeout=5000",
)


@event.listens_for(Engine, "connect")
def _apply_sqlite_pragmas(dbapi_connection: Any, connection_record: Any) -> None:
    if not isinstance(dbapi_connection, sqlite3.Connection):
        return  # not SQLite: nothing to configure
    cursor = dbapi_connection.cursor()
    try:
        for pragma in _SQLITE_PRAGMAS:
            cursor.execute(pragma)
    except sqlite3.Error:
        # Never swallow this silently: without foreign_keys the database will
        # happily accept orphaned rows, and the failure must be diagnosable.
        logger.exception("Could not apply SQLite pragmas; database integrity is not guaranteed.")
        raise
    finally:
        cursor.close()
