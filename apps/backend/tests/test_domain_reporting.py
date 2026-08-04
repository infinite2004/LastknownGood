"""Report generation tests."""

import json

from app.domain.reporting import build_json_report, build_markdown_report

PAYLOAD = {
    "generated_at": "2026-08-04T12:00:00Z",
    "project": {
        "name": "Frozen E-Ink Display",
        "status": "working",
        "workflow_state": "checkpoint_saved",
        "power_source": "USB",
        "baud_rate": 115200,
        "active_serial_port": "FAKE-ESP32",
        "firmware_path": "/fw",
    },
    "board": {"name": "ESP32-S3", "architecture": "xtensa", "voltage_level": 3.3},
    "components": [{"type": "display", "manufacturer": "Waveshare", "model": "7.5-inch e-ink", "quantity": 1, "voltage": 3.3}],
    "pins": [{"signal_name": "BUSY", "board_pin": 25, "direction": "input", "verified": True}],
    "observations": [{"created_at": "t", "type": "symptom", "content": "Display freezes after first refresh."}],
    "evidence": [{"type": "serial_log", "title": "boot log", "file_path": "serial/1.log"}],
    "diagnoses": [
        {
            "created_at": "t",
            "model_provider": "mock",
            "model_name": "mock-1",
            "summary": "BUSY stuck",
            "hypotheses": [
                {
                    "rank": 1,
                    "cause": "BUSY pin mismatch",
                    "confidence": 0.78,
                    "status": "confirmed",
                    "supporting_evidence": ["BUSY = HIGH repeats"],
                    "contradicting_evidence": [],
                }
            ],
        }
    ],
    "experiments": [
        {
            "title": "Verify the BUSY connection",
            "status": "completed",
            "risk_level": "low",
            "instructions": ["Disconnect power.", "Check wire."],
            "result": {"outcome": "Display refresh completes", "hypothesis_effect": "supports", "notes": "wire was on 26"},
        }
    ],
    "root_cause": "BUSY wire moved to GPIO 26 while firmware expected GPIO 25.",
    "checkpoint": {"name": "Known good v1", "created_at": "t", "firmware_hash": "deadbeef", "git_commit": "abc123"},
    "timeline": [{"created_at": "t", "event_type": "checkpoint_saved", "title": "Checkpoint saved"}],
}


def test_markdown_contains_all_major_sections():
    markdown = build_markdown_report(PAYLOAD)
    for heading in [
        "Hardware Configuration",
        "Symptom History",
        "Evidence",
        "Diagnoses and Hypotheses",
        "Experiments",
        "Root Cause",
        "Known-Good Checkpoint",
        "Restoration Instructions",
        "Timeline",
    ]:
        assert f"## {heading}" in markdown
    assert "BUSY pin mismatch" in markdown and "78%" in markdown
    assert "never flashes automatically" in markdown


def test_json_report_round_trips():
    parsed = json.loads(build_json_report(PAYLOAD))
    assert parsed["project"]["name"] == "Frozen E-Ink Display"
    assert parsed["experiments"][0]["result"]["hypothesis_effect"] == "supports"
