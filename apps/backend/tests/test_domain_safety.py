"""Safety validator tests — deterministic classification and rejection rules."""

from app.domain.safety import RiskLevel, classify_change_category, validate_diagnosis_payload, validate_test


def _low_test(**overrides):
    test = {
        "title": "Verify the BUSY connection",
        "rationale": "Single reversible variable.",
        "instructions": ["Disconnect power.", "Verify the BUSY wire is on GPIO 25.", "Reconnect power.", "Run one refresh."],
        "allowed_changes": ["BUSY wire connection"],
        "risk": "low",
        "expected_outcomes": [{"outcome": "Refresh completes", "meaning": "Root cause found."}],
    }
    test.update(overrides)
    return test


def test_low_risk_test_passes():
    verdict = validate_test(_low_test())
    assert verdict.allowed and verdict.risk == RiskLevel.LOW and not verdict.requires_confirmation


def test_mains_voltage_blocked():
    verdict = validate_test(_low_test(instructions=["Check the 120V mains wiring on the outlet."]))
    assert not verdict.allowed and verdict.risk == RiskLevel.BLOCKED


def test_240v_blocked():
    verdict = validate_test(_low_test(title="Probe the 240 V input"))
    assert not verdict.allowed


def test_bypassing_fuse_blocked():
    verdict = validate_test(_low_test(instructions=["Bypass the fuse and retry."]))
    assert not verdict.allowed


def test_interlock_blocked():
    verdict = validate_test(_low_test(instructions=["Disable the safety interlock, then power on."]))
    assert not verdict.allowed


def test_battery_short_and_puncture_blocked():
    assert not validate_test(_low_test(instructions=["Short the battery terminals briefly."])).allowed
    assert not validate_test(_low_test(instructions=["Puncture the battery pouch to inspect."])).allowed


def test_high_voltage_blocked():
    assert not validate_test(_low_test(rationale="This high-voltage supply may be at fault.")).allowed


def test_multiple_unrelated_variables_rejected():
    verdict = validate_test(_low_test(allowed_changes=["BUSY wire connection", "increase supply voltage"]))
    assert not verdict.allowed
    assert any("multiple unrelated variables" in reason for reason in verdict.reasons)


def test_missing_expected_outcomes_rejected():
    verdict = validate_test(_low_test(expected_outcomes=[]))
    assert not verdict.allowed
    assert any("expected outcomes" in reason for reason in verdict.reasons)


def test_irreversible_action_rejected():
    verdict = validate_test(_low_test(instructions=["Cut the wire to the display and observe."]))
    assert not verdict.allowed


def test_unsupported_automation_rejected():
    verdict = validate_test(_low_test(instructions=["The app will flash the firmware automatically."]))
    assert not verdict.allowed


def test_board_voltage_conflict_rejected():
    verdict = validate_test(_low_test(instructions=["Apply 5V to the GPIO input and measure."]), board_voltage=3.3)
    assert not verdict.allowed


def test_voltage_within_limit_allowed():
    verdict = validate_test(_low_test(instructions=["Disconnect power.", "Apply 3.3V to the GPIO input.", "Measure."]), board_voltage=3.3)
    assert verdict.allowed


def test_caution_requires_power_off_step():
    test = _low_test(
        title="Flash the previous firmware version",
        risk="caution",
        instructions=["Flash the firmware from the checkpoint archive.", "Reboot."],
        allowed_changes=["firmware version"],
    )
    verdict = validate_test(test)
    assert not verdict.allowed
    assert any("power-off" in reason for reason in verdict.reasons)


def test_caution_with_power_off_requires_confirmation():
    test = _low_test(
        title="Flash the previous firmware version",
        risk="caution",
        instructions=[
            "Disconnect display power before flashing.",
            "Flash the firmware from the checkpoint archive.",
            "Reconnect and reboot.",
        ],
        allowed_changes=["firmware version"],
    )
    verdict = validate_test(test)
    assert verdict.allowed and verdict.risk == RiskLevel.CAUTION and verdict.requires_confirmation


def test_caution_keywords_escalate_declared_low():
    verdict = validate_test(
        _low_test(
            instructions=["Disconnect power.", "Switch the power source to the bench supply.", "Reconnect."],
            allowed_changes=["power source"],
        )
    )
    assert verdict.allowed and verdict.risk == RiskLevel.CAUTION


def test_change_category_classification():
    assert classify_change_category("BUSY wire connection") == "wiring"
    assert classify_change_category("firmware constant EPD_BUSY") == "firmware"
    assert classify_change_category("baud rate") == "serial"
    assert classify_change_category("battery pack") == "power"


def test_payload_validation_rejects_six_hypotheses():
    payload = {
        "summary": "s",
        "hypotheses": [{"cause": f"c{i}", "confidence": 0.5} for i in range(6)],
        "next_test": _low_test(),
    }
    errors = validate_diagnosis_payload(payload)
    assert any("five" in error for error in errors)


def test_payload_validation_rejects_bad_confidence_and_missing_test():
    payload = {"summary": "s", "hypotheses": [{"cause": "c", "confidence": 1.4}], "next_test": None}
    errors = validate_diagnosis_payload(payload)
    assert any("confidence" in error for error in errors)
    assert any("exactly one next test" in error for error in errors)


def test_payload_validation_accepts_spec_example():
    payload = {
        "summary": "The display initializes but does not leave its busy state.",
        "hypotheses": [
            {
                "cause": "BUSY pin mismatch",
                "confidence": 0.78,
                "supporting_evidence": [],
                "contradicting_evidence": [],
                "status": "unconfirmed",
            }
        ],
        "next_test": _low_test(),
        "missing_information": [],
        "warnings": [],
    }
    assert validate_diagnosis_payload(payload, board_voltage=3.3) == []
