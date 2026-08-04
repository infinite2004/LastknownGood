"""Mock provider produces the spec's Frozen E-Ink diagnosis and always passes safety."""

from app.domain.mock_diagnosis import generate_mock_diagnosis
from app.domain.safety import validate_diagnosis_payload

FROZEN_EINK_CONTEXT = {
    "project": {"name": "Frozen E-Ink Display", "status": "broken", "board": "ESP32-S3", "power_source": "USB"},
    "symptom": "Display freezes after first refresh.",
    "pin_assignments": {"busy": 25, "reset": 26, "dc": 27, "cs": 15},
    "recent_changes": [{"category": "firmware", "description": "BUSY pin changed from GPIO 26 to GPIO 25"}],
    "serial_excerpt": ["Boot OK", "init display", "refresh start", "BUSY = HIGH", "BUSY = HIGH"],
    "evidence_summary": [],
    "previous_experiments": [],
    "last_known_good": None,
}


def test_frozen_eink_top_hypothesis_is_busy_pin_mismatch():
    payload = generate_mock_diagnosis(FROZEN_EINK_CONTEXT)
    assert "BUSY pin mismatch" in payload["hypotheses"][0]["cause"]
    assert payload["hypotheses"][0]["confidence"] == 0.78
    assert payload["next_test"]["risk"] == "low"
    assert payload["next_test"]["allowed_changes"] == ["BUSY wire connection"]
    assert "GPIO 25" in payload["next_test"]["instructions"][1]


def test_frozen_eink_payload_passes_safety_and_schema_rules():
    payload = generate_mock_diagnosis(FROZEN_EINK_CONTEXT)
    assert len(payload["hypotheses"]) <= 5
    assert validate_diagnosis_payload(payload, board_voltage=3.3) == []


def test_generic_context_still_yields_valid_single_test():
    payload = generate_mock_diagnosis({"symptom": "LED never turns on", "recent_changes": [], "serial_excerpt": []})
    assert validate_diagnosis_payload(payload) == []
    assert payload["missing_information"], "should request the missing serial log"
