"""Deterministic reset of the disposable Frozen E-Ink research scenario."""

from __future__ import annotations

import shutil
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.instance_lock import InstanceLock
from app.core.paths import ensure_data_dirs
from app.db.migrations import prepare_database
from app.db.models.entities import Observation, PinAssignment, Project, SerialEntry, SerialSession
from app.db.session import configure_engine, dispose_engine
from app.services.seed import seed_board_profiles, seed_demo_project
from app.services.timeline import record_event

SCENARIOS = ("incorrect-gpio", "wrong-baud", "missing-ground", "wrong-driver", "servo-power")


def reset_demo_scenario(settings: Settings, scenario: str = "incorrect-gpio") -> Project:
    """Replace only the named demo project, preserving every user project."""
    if scenario not in SCENARIOS:
        raise ValueError("Unknown simulated research scenario.")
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
            if scenario != "incorrect-gpio":
                _configure_fault(db, seeded, scenario)
            db.commit()
            db.refresh(seeded)
            return seeded
    finally:
        dispose_engine()
        lock.release()


def _configure_fault(db: Session, project: Project, scenario: str) -> None:
    """Only modifies app-owned synthetic records/firmware, never real hardware."""
    descriptions = {
        "wrong-baud": ("Readable boot output", "Garbled serial output", "Baud changed from 115200 to 9600"),
        "missing-ground": ("Display refresh", "Display does not respond", "Shared ground recorded disconnected"),
        "wrong-driver": ("Display initialization", "Driver initialization error", "Configured driver is a different display model"),
        "servo-power": ("Stable controller boot", "Simulated brownout under load", "Servo documented on USB-only supply"),
    }
    expected, observed, change = descriptions[scenario]
    project.description = f"Simulated research fault: {scenario}. Expected: {expected}."
    if scenario == "wrong-baud":
        project.baud_rate = 9600
    elif scenario == "missing-ground":
        db.add(PinAssignment(project_id=project.id, signal_name="GND", board_pin="disconnected", verified=False))
    elif scenario == "wrong-driver":
        assert project.firmware_path is not None
        (Path(project.firmware_path) / "driver.json").write_text('{"display_driver":"wrong-model"}\n')
    elif scenario == "servo-power":
        project.power_source = "USB-only supply; servo load (simulated, no physical device)"
    for session in db.query(SerialSession).filter(SerialSession.project_id == project.id).all():
        db.query(SerialEntry).filter(SerialEntry.session_id == session.id).delete(synchronize_session=False)
        db.add(SerialEntry(session_id=session.id, content=observed, direction="output"))
    db.add(
        Observation(
            project_id=project.id,
            type="symptom",
            content=f"Simulated fault [{scenario}]\nExpected: {expected}\nObserved: {observed}\nRecent change: {change}",
        )
    )
    record_event(db, project.id, "recent_change_noted", change)
    db.flush()
