"""Phase 5 repeatable Frozen E-Ink research scenario."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select

from app.core.config import Settings
from app.db.models.entities import PinAssignment, Project, SerialEntry, SerialSession
from app.db.session import configure_engine, dispose_engine
from app.services.demo import reset_demo_scenario


def _settings(root: Path) -> Settings:
    return Settings(data_dir=root, seed_demo_project=False)


def _snapshot(settings: Settings) -> dict[str, object]:
    factory = configure_engine(settings)
    try:
        with factory() as db:
            project = db.scalar(select(Project).where(Project.name == "Frozen E-Ink Display"))
            assert project is not None
            pins = db.scalars(select(PinAssignment).where(PinAssignment.project_id == project.id).order_by(PinAssignment.signal_name)).all()
            session = db.scalar(select(SerialSession).where(SerialSession.project_id == project.id))
            assert session is not None
            serial = db.scalars(select(SerialEntry.content).where(SerialEntry.session_id == session.id).order_by(SerialEntry.id)).all()
            return {
                "project_id": project.id,
                "status": project.status,
                "workflow_state": project.workflow_state,
                "baud_rate": project.baud_rate,
                "pins": [(pin.signal_name, pin.board_pin) for pin in pins],
                "serial": list(serial),
                "firmware": Path(project.firmware_path or "").read_text(encoding="utf-8")
                if Path(project.firmware_path or "").is_file()
                else sorted(path.name for path in Path(project.firmware_path or "").glob("*")),
            }
    finally:
        dispose_engine()


def test_demo_reset_is_repeatable_and_preserves_user_projects(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "research-data")
    first = reset_demo_scenario(settings)
    first_snapshot = _snapshot(settings)

    factory = configure_engine(settings)
    with factory() as db:
        demo = db.get(Project, first.id)
        assert demo is not None
        demo.status = "working"
        db.add(Project(name="Participant Project", status="setup", workflow_state="project_ready"))
        db.commit()
    dispose_engine()

    reset_demo_scenario(settings)
    second_snapshot = _snapshot(settings)

    comparable_first = {key: value for key, value in first_snapshot.items() if key != "project_id"}
    comparable_second = {key: value for key, value in second_snapshot.items() if key != "project_id"}
    assert json.dumps(comparable_second, sort_keys=True) == json.dumps(comparable_first, sort_keys=True)
    factory = configure_engine(settings)
    try:
        with factory() as db:
            assert db.scalar(select(Project).where(Project.name == "Participant Project")) is not None
            assert len(db.scalars(select(Project).where(Project.name == "Frozen E-Ink Display")).all()) == 1
    finally:
        dispose_engine()
