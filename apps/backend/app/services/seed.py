"""Board profiles and the Frozen E-Ink Display demo project (spec section 21)."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.paths import project_dir
from app.db.models.entities import BoardProfile, Component, Evidence, Observation, PinAssignment, Project, SerialEntry, SerialSession
from app.services.timeline import record_event

BOARDS = [
    {
        "key": "esp32",
        "name": "ESP32",
        "manufacturer": "Espressif",
        "architecture": "xtensa",
        "default_baud_rate": 115200,
        "voltage_level": 3.3,
        "common_usb_identifiers": json.dumps(["10c4:ea60", "1a86:7523"]),
    },
    {
        "key": "esp32-s3",
        "name": "ESP32-S3",
        "manufacturer": "Espressif",
        "architecture": "xtensa",
        "default_baud_rate": 115200,
        "voltage_level": 3.3,
        "common_usb_identifiers": json.dumps(["303a:1001"]),
    },
    {
        "key": "arduino-uno",
        "name": "Arduino Uno",
        "manufacturer": "Arduino",
        "architecture": "avr",
        "default_baud_rate": 9600,
        "voltage_level": 5.0,
        "common_usb_identifiers": json.dumps(["2341:0043"]),
    },
    {
        "key": "arduino-nano",
        "name": "Arduino Nano",
        "manufacturer": "Arduino",
        "architecture": "avr",
        "default_baud_rate": 9600,
        "voltage_level": 5.0,
        "common_usb_identifiers": json.dumps(["1a86:7523"]),
    },
]

DEMO_SERIAL = ["Boot OK", "init display", "refresh start", "BUSY = HIGH", "BUSY = HIGH", "BUSY = HIGH"]


def seed_board_profiles(db: Session) -> None:
    existing = {row.key for row in db.query(BoardProfile.key).all()}
    for board in BOARDS:
        if board["key"] not in existing:
            db.add(BoardProfile(**board))
    db.flush()


def seed_demo_project(db: Session, sample_firmware_source: Path | None = None, *, data_root: Path | None = None) -> Project | None:
    if db.query(Project).filter(Project.name == "Frozen E-Ink Display").first() is not None:
        return None
    board = db.query(BoardProfile).filter(BoardProfile.key == "esp32-s3").first()
    project = Project(
        name="Frozen E-Ink Display",
        description=(
            "Built-in demo: a Waveshare e-ink panel that freezes after the first refresh. "
            "Connect the FAKE-ESP32 serial port and request a diagnosis to walk the full "
            "workflow without hardware or an API key."
        ),
        status="broken",
        workflow_state="observing",
        board_profile_id=board.id if board else None,
        baud_rate=115200,
        power_source="USB",
    )
    db.add(project)
    db.flush()

    if data_root is None:
        firmware_dir = project_dir(project.id) / "demo-firmware"
    else:
        project_root = data_root / "projects" / str(project.id)
        project_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        firmware_dir = project_root / "demo-firmware"
    if sample_firmware_source and sample_firmware_source.is_dir():
        shutil.copytree(sample_firmware_source, firmware_dir, dirs_exist_ok=True)
    else:
        firmware_dir.mkdir(parents=True, exist_ok=True)
        (firmware_dir / "eink_display.ino").write_text(
            "// Frozen E-Ink demo firmware\n"
            "#define EPD_BUSY 25  // changed from 26 in the last edit\n"
            "#define EPD_RST 26\n#define EPD_DC 27\n#define EPD_CS 15\n\n"
            'void setup() { Serial.begin(115200); Serial.println("Boot OK"); }\n'
            "void loop() { /* refresh loop */ }\n",
            encoding="utf-8",
        )
    project.firmware_path = str(firmware_dir)

    display = Component(project_id=project.id, type="display", manufacturer="Waveshare", model="7.5-inch e-ink", quantity=1, voltage=3.3)
    db.add(display)
    db.flush()
    for signal, pin in (("BUSY", "25"), ("RST", "26"), ("DC", "27"), ("CS", "15")):
        db.add(
            PinAssignment(
                project_id=project.id,
                component_id=display.id,
                signal_name=signal,
                board_pin=pin,
                direction="input" if signal == "BUSY" else "output",
                voltage=3.3,
            )
        )

    session = SerialSession(project_id=project.id, port="FAKE-ESP32", baud_rate=115200, status="closed", ended_at=datetime.now(UTC))
    db.add(session)
    db.flush()
    for line in DEMO_SERIAL:
        db.add(SerialEntry(session_id=session.id, content=line, direction="output"))

    symptom = Observation(project_id=project.id, type="symptom", content="Display freezes after first refresh.")
    db.add(symptom)
    db.add(Evidence(project_id=project.id, type="serial_log", title="Boot log showing BUSY stuck HIGH", source="serial"))

    record_event(db, project.id, "project_created", "Demo project created")
    record_event(db, project.id, "recent_change_noted", "BUSY pin changed from GPIO 26 to GPIO 25", metadata={"category": "firmware"})
    record_event(db, project.id, "symptom_recorded", "Symptom recorded: Display freezes after first refresh.")
    db.flush()
    return project
