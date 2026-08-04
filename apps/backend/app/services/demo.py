"""Deterministic reset of the disposable Frozen E-Ink research scenario."""

from __future__ import annotations

import shutil
from pathlib import Path

from app.core.config import Settings
from app.core.instance_lock import InstanceLock
from app.core.paths import ensure_data_dirs
from app.db.migrations import prepare_database
from app.db.models.entities import Project
from app.db.session import configure_engine, dispose_engine
from app.services.seed import seed_board_profiles, seed_demo_project


def reset_demo_scenario(settings: Settings) -> Project:
    """Replace only the named demo project, preserving every user project."""
    root = ensure_data_dirs(settings)
    lock = InstanceLock(root / "settings" / "application.lock")
    lock.acquire()
    try:
        prepare_database(settings)
        session_factory = configure_engine(settings)
        with session_factory() as db:
            seed_board_profiles(db)
            existing = db.query(Project).filter(Project.name == "Frozen E-Ink Display").all()
            demo_directories: list[Path] = []
            for project in existing:
                demo_directory = root / "projects" / str(project.id)
                if demo_directory.is_relative_to(root / "projects"):
                    demo_directories.append(demo_directory)
                db.delete(project)
            db.commit()
            for demo_directory in demo_directories:
                shutil.rmtree(demo_directory, ignore_errors=True)
            seeded = seed_demo_project(db, data_root=root)
            if seeded is None:  # pragma: no cover - rows were removed above
                raise RuntimeError("The demo scenario could not be recreated.")
            db.commit()
            db.refresh(seeded)
            return seeded
    finally:
        dispose_engine()
        lock.release()
