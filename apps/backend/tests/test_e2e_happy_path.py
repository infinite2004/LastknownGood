"""End-to-end happy path (spec section 19): the full eleven-step flow."""

import time

from app.services.serial.fake_adapter import FAKE_PORT


def test_full_debugging_flow(client, tmp_path):
    # 1. Create project
    boards = client.get("/api/v1/boards").json()
    esp32s3 = next(b for b in boards if b["key"] == "esp32-s3")
    firmware = tmp_path / "firmware"
    firmware.mkdir()
    (firmware / "eink.ino").write_text("#define EPD_BUSY 25\n")
    project = client.post(
        "/api/v1/projects",
        json={
            "name": "Frozen E-Ink Display",
            "board_profile_id": esp32s3["id"],
            "power_source": "USB",
            "baud_rate": 115200,
            "firmware_path": str(firmware),
        },
    ).json()
    pid = project["id"]
    for signal, pin in (("BUSY", "25"), ("RST", "26"), ("DC", "27"), ("CS", "15")):
        client.post(f"/api/v1/projects/{pid}/pins", json={"signal_name": signal, "board_pin": pin})

    # 2. Connect fake serial source and capture the boot script
    assert client.post(f"/api/v1/projects/{pid}/serial/connect", json={"port": FAKE_PORT, "baud_rate": 115200}).status_code == 200
    time.sleep(2.2)
    client.post(f"/api/v1/projects/{pid}/serial/disconnect")
    session = client.get(f"/api/v1/projects/{pid}/serial/sessions").json()[0]
    lines = [e["content"] for e in client.get(f"/api/v1/serial/sessions/{session['id']}").json()]
    assert lines[:3] == ["Boot OK", "init display", "refresh start"]
    assert lines.count("BUSY = HIGH") >= 2

    # 3. Record symptom (and the recent change the demo describes)
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "note", "content": "BUSY pin changed from GPIO 26 to GPIO 25"})
    # Note events feed recent_changes via the timeline; record it explicitly:
    from app.db.session import get_session_factory
    from app.services.timeline import record_event

    with get_session_factory()() as db:
        record_event(db, pid, "recent_change_noted", "BUSY pin changed from GPIO 26 to GPIO 25", metadata={"category": "firmware"})
        db.commit()
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "Display freezes after first refresh."})

    # 4-5. Request diagnosis; receive exactly one proposed test
    diagnosis = client.post(f"/api/v1/projects/{pid}/diagnoses", json={})
    assert diagnosis.status_code == 201, diagnosis.text
    body = diagnosis.json()
    assert "BUSY pin mismatch" in body["hypotheses"][0]["cause"]
    experiment_id = body["proposed_experiment_id"]
    assert experiment_id is not None
    proposed = [x for x in client.get(f"/api/v1/projects/{pid}/experiments").json() if x["status"] == "proposed"]
    assert len(proposed) == 1 and proposed[0]["risk_level"] == "caution"

    # 6. Start test — before-state snapshot is captured
    started = client.post(f"/api/v1/experiments/{experiment_id}/start", json={"confirm_caution": True}).json()
    assert started["status"] == "running" and started["started_at"]
    state = client.get(f"/api/v1/projects/{pid}/state").json()
    assert state["project"]["workflow_state"] == "test_running"

    # 7-8. Record result and complete
    completed = client.post(
        f"/api/v1/experiments/{experiment_id}/complete",
        json={
            "outcome": "Display refresh completes after moving the BUSY wire to GPIO 25.",
            "notes": "Wire was on GPIO 26.",
            "hypothesis_effect": "supports",
        },
    ).json()
    assert completed["status"] == "completed"

    # 9. Mark project working
    assert client.patch(f"/api/v1/projects/{pid}", json={"status": "working"}).status_code == 200

    # 10. Save checkpoint
    checkpoint = client.post(f"/api/v1/projects/{pid}/checkpoints", json={"name": "E-ink refresh fixed"})
    assert checkpoint.status_code == 201, checkpoint.text
    assert checkpoint.json()["immutable"]

    # 11. Export report
    reports = client.post(f"/api/v1/projects/{pid}/reports", json={"format": "both"}).json()
    assert len(reports) == 2
    from pathlib import Path

    markdown = Path(next(r["file_path"] for r in reports if r["format"] == "markdown")).read_text()
    assert "BUSY pin mismatch" in markdown and "Known-Good Checkpoint" in markdown

    # Timeline captured every significant step
    events = {e["event_type"] for e in client.get(f"/api/v1/projects/{pid}/timeline").json()}
    assert {
        "project_created",
        "serial_connected",
        "serial_disconnected",
        "symptom_recorded",
        "diagnosis_completed",
        "test_proposed",
        "test_started",
        "result_recorded",
        "test_completed",
        "project_marked_working",
        "checkpoint_saved",
        "report_exported",
    } <= events
