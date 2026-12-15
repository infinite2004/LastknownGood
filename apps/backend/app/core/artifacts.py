"""Per-data-root snapshot barrier for ORM transactions and artifact writers.

Writers can overlap; an export sees a quiescent committed generation. This is
process-local because the application data-directory lock excludes other owners.
No lock is held across provider I/O after its database transaction is rolled back.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.orm import Session, SessionTransaction

from app.core.config import get_settings
from app.core.errors import ApplicationError


class ArtifactBarrier:
    def __init__(self) -> None:
        self.condition = threading.Condition()
        self.writers = 0
        self.owners: dict[int, int] = {}
        self.snapshot_owner: int | None = None
        self.depth = 0

    def enter_writer(self) -> int:
        owner = threading.get_ident()
        with self.condition:
            self.condition.wait_for(lambda: self.snapshot_owner in (None, owner))
            self.writers += 1
            self.owners[owner] = self.owners.get(owner, 0) + 1
        return owner

    def leave_writer(self, owner: int) -> None:
        with self.condition:
            self.writers -= 1
            self.owners[owner] -= 1
            if not self.owners[owner]:
                del self.owners[owner]
            self.condition.notify_all()

    @contextmanager
    def writer(self) -> Iterator[None]:
        owner = self.enter_writer()
        try:
            yield
        finally:
            self.leave_writer(owner)

    @contextmanager
    def snapshot(self) -> Iterator[None]:
        owner = threading.get_ident()
        with self.condition:
            if self.owners.get(owner) and self.snapshot_owner != owner:
                raise ApplicationError(status_code=409, detail="Finish the active data transaction before exporting.")
            if self.snapshot_owner == owner:
                self.depth += 1
            else:
                self.condition.wait_for(lambda: self.snapshot_owner is None and self.writers == 0)
                self.snapshot_owner = owner
                self.depth = 1
        try:
            yield
        finally:
            with self.condition:
                self.depth -= 1
                if not self.depth:
                    self.snapshot_owner = None
                    self.condition.notify_all()


logger = logging.getLogger(__name__)


_barriers: dict[Path, ArtifactBarrier] = {}
_registry_lock = threading.Lock()


def artifact_barrier(root: Path | None = None) -> ArtifactBarrier:
    key = (root or get_settings().data_dir).resolve()
    with _registry_lock:
        return _barriers.setdefault(key, ArtifactBarrier())


@event.listens_for(Session, "after_transaction_create")
def _transaction_started(session: Session, transaction: SessionTransaction) -> None:
    if transaction.parent is None:
        barrier = artifact_barrier(Path(session.info.get("lkg_data_root", get_settings().data_dir)))
        session.info["artifact_lease"] = (barrier, barrier.enter_writer())


@event.listens_for(Session, "after_transaction_end")
def _transaction_finished(session: Session, transaction: SessionTransaction) -> None:
    if transaction.parent is None:
        lease = session.info.pop("artifact_lease", None)
        if lease is not None:
            barrier, owner = lease
            # Session.close without an explicit commit also rolls back files.
            _cleanup_files(session.info.pop("created_artifacts", []))
            session.info.pop("deleted_artifacts", None)
            barrier.leave_writer(owner)


def register_created_file(session: Session, path: Path) -> None:
    session.info.setdefault("created_artifacts", []).append(path)


def delete_after_commit(session: Session, path: Path) -> None:
    session.info.setdefault("deleted_artifacts", []).append(path)


@event.listens_for(Session, "after_commit")
def _artifacts_committed(session: Session) -> None:
    session.info.pop("created_artifacts", None)
    _cleanup_files(session.info.pop("deleted_artifacts", []))


@event.listens_for(Session, "after_rollback")
def _artifacts_rolled_back(session: Session) -> None:
    session.info.pop("deleted_artifacts", None)
    _cleanup_files(session.info.pop("created_artifacts", []))


def _cleanup_files(paths: list[Path]) -> None:
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.warning("An unreferenced artifact could not be removed; retained for safe cleanup.")
