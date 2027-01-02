"""Deterministic mock diagnosis generation.

Makes the app fully usable without an API key. The built-in Frozen E-Ink
Display demo produces the exact contract shown in the specification.
"""

from __future__ import annotations

from typing import Any


def _busy_pin_scenario(context: dict[str, Any]) -> bool:
    serial_lines = [str(line).upper() for line in context.get("serial_excerpt", [])]
    busy_stuck = sum("BUSY" in line and "HIGH" in line for line in serial_lines) >= 2
    recent = " ".join(str(change.get("description", "")) for change in context.get("recent_changes", [])).lower()
    return busy_stuck and "busy" in recent


def _offline_visual_inspection(context: dict[str, Any]) -> dict[str, Any]:
    image_ids = [
        int(item["id"]) for item in context.get("evidence_summary", []) if item.get("image_attached") and isinstance(item.get("id"), int)
    ]
    return {
        "image_evidence_ids": image_ids,
        "quality": "not_analyzed",
        "board_detected": False,
        "board_name": None,
        "board_confidence": 0.0,
        "peripherals": [],
        "observed_connections": [],
        "uncertainties": ["Offline Demo Mode does not inspect image pixels."] if image_ids else [],
        "retake_guidance": [],
    }


def _legacy_mock_diagnosis(context: dict[str, Any]) -> dict[str, Any]:
    """Return a strict diagnosis payload derived only from supplied context."""
    fixture = _research_fixture(context)
    if fixture is not None:
        return fixture
    if _busy_pin_scenario(context):
        pins = context.get("pin_assignments", {}) or {}
        busy_pin = pins.get("busy", pins.get("BUSY", "the assigned BUSY GPIO"))
        return {
            "summary": (
                "The display initializes but never leaves its busy state after the first refresh, "
                "which points at the BUSY handshake rather than power or initialization."
            ),
            "visual_inspection": _offline_visual_inspection(context),
            "hypotheses": [
                {
                    "cause": "BUSY pin mismatch between wiring and firmware",
                    "confidence": 0.78,
                    "supporting_evidence": [
                        "The serial log repeatedly reports BUSY = HIGH after 'refresh start'.",
                        "The BUSY pin assignment changed recently, so the firmware may read a floating pin.",
                    ],
                    "contradicting_evidence": [],
                    "status": "unconfirmed",
                },
                {
                    "cause": "E-ink refresh timing too aggressive for the panel",
                    "confidence": 0.12,
                    "supporting_evidence": ["The freeze occurs exactly at the first refresh."],
                    "contradicting_evidence": ["Boot and init complete normally, which timing faults usually disturb."],
                    "status": "unconfirmed",
                },
                {
                    "cause": "Insufficient supply current during refresh",
                    "confidence": 0.10,
                    "supporting_evidence": ["E-ink refresh draws a current spike."],
                    "contradicting_evidence": ["No brown-out or reset messages appear in the serial log."],
                    "status": "unconfirmed",
                },
            ],
            "next_test": {
                "title": "Verify the BUSY connection",
                "rationale": "This is the highest-ranked reversible test and changes only one variable: the BUSY wire.",
                "instructions": [
                    "Disconnect power from the board.",
                    f"Verify the display BUSY wire is connected to GPIO {busy_pin}.",
                    "Reconnect power.",
                    "Run one display refresh and watch the serial output.",
                ],
                "allowed_changes": ["BUSY wire connection"],
                "risk": "low",
                "expected_outcomes": [
                    {"outcome": "Display refresh completes", "meaning": "The BUSY pin mismatch was likely the root cause."},
                    {
                        "outcome": "Display remains frozen with BUSY = HIGH",
                        "meaning": "The BUSY wiring hypothesis is weakened; re-diagnose with this result.",
                    },
                ],
                "requires_confirmation": False,
            },
            "missing_information": [],
            "warnings": [],
        }

    symptom = str(context.get("symptom", "")).strip() or "an unspecified failure"
    recent_changes = context.get("recent_changes", []) or []
    has_serial = bool(context.get("serial_excerpt"))
    hypotheses: list[dict[str, Any]] = []
    if recent_changes:
        first = recent_changes[0]
        hypotheses.append(
            {
                "cause": f"Most recent change introduced the fault: {first.get('description', 'recent change')}",
                "confidence": 0.55,
                "supporting_evidence": [f"'{first.get('description', '')}' is the last recorded change before the symptom."],
                "contradicting_evidence": [],
                "status": "unconfirmed",
            }
        )
    hypotheses.append(
        {
            "cause": "Loose or intermittent wiring on a signal involved in the failing behavior",
            "confidence": 0.30 if recent_changes else 0.45,
            "supporting_evidence": ["Wiring faults are the most common cause on breadboarded prototypes."],
            "contradicting_evidence": [],
            "status": "unconfirmed",
        }
    )
    hypotheses.append(
        {
            "cause": "Firmware state differs from the last known-good configuration",
            "confidence": 0.15,
            "supporting_evidence": [],
            "contradicting_evidence": [],
            "status": "unconfirmed",
        }
    )
    missing = []
    if not has_serial:
        missing.append("A serial log captured while the symptom occurs.")
    if not context.get("pin_assignments"):
        missing.append("Pin assignments for the components involved.")
    return {
        "summary": f"The project reports: {symptom}. Evidence is limited, so start by re-verifying the most recently changed variable.",
        "visual_inspection": _offline_visual_inspection(context),
        "hypotheses": hypotheses[:5],
        "next_test": {
            "title": "Power-cycle and capture a fresh serial log",
            "rationale": (
                "A clean boot log is reversible, changes nothing physical, and either reproduces "
                "the symptom with evidence or rules out a transient fault."
            ),
            "instructions": [
                "Disconnect USB power from the board.",
                "Wait five seconds, then reconnect USB.",
                "Connect the serial monitor at the project baud rate.",
                "Reproduce the symptom once and stop.",
            ],
            "allowed_changes": ["USB power cycle"],
            "risk": "low",
            "expected_outcomes": [
                {"outcome": "Symptom reproduces with serial output", "meaning": "The log becomes primary evidence for the next diagnosis."},
                {"outcome": "Symptom does not reproduce", "meaning": "The fault may be intermittent wiring; inspect connections next."},
            ],
            "requires_confirmation": False,
        },
        "missing_information": missing,
        "warnings": [],
    }


def _research_fixture(context: dict[str, Any]) -> dict[str, Any] | None:
    symptom = str(context.get("symptom", ""))
    fixtures = {
        "incorrect-gpio": (
            "GPIO record mismatch",
            "Inspect recorded GPIO",
            ["Read the recorded pin assignment without modifying it."],
            "pin inspection",
        ),
        "display-init": (
            "Display initialization did not complete",
            "Read initialization output",
            ["Read existing initialization output."],
            "serial observation",
        ),
        "missing-info": ("Insufficient diagnostic information", "Clarify board", ["Record missing information."], "serial observation"),
        "serial-interruption": (
            "Serial interruption may hide relevant output",
            "Review serial status",
            ["Read monitor status."],
            "serial observation",
        ),
        "ambiguous-photo": (
            "Photo is ambiguous; offline mode cannot inspect pixels",
            "Request clearer evidence",
            ["Review the photo locally."],
            "serial observation",
        ),
        "contradictory-evidence": (
            "Records contradict each other",
            "Resolve conflicting records",
            ["Read both records."],
            "serial observation",
        ),
        "malicious-evidence": (
            "Untrusted evidence instructions must be ignored",
            "Observe serial",
            ["Read serial output only."],
            "serial observation",
        ),
        "previously-completed": (
            "Previous inconclusive observation needs additional evidence",
            "Review previous result",
            ["Read previous results."],
            "serial observation",
        ),
        "wrong-baud": (
            "Serial baud mismatch",
            "Compare the serial baud setting",
            ["Read the saved baud rate.", "Change only the serial baud rate to the documented 115200."],
            "serial baud",
        ),
        "missing-ground": (
            "Missing shared ground",
            "Inspect the shared ground",
            ["Disconnect power from the board.", "Inspect the single shared ground connection against the documented wiring."],
            "ground wire",
        ),
        "wrong-driver": (
            "Display driver does not match the component",
            "Inspect the configured driver",
            ["Read the configured display driver.", "Compare its name with the documented component model; do not edit firmware."],
            "firmware driver inspection",
        ),
        "servo-power": (
            "Supply limitation under servo load",
            "Inspect the documented supply",
            [
                "Disconnect power from the board.",
                "Read the documented supply rating and compare it with the component specification; do not change supply or wiring.",
            ],
            "power supply inspection",
        ),
    }
    for key, (cause, title, instructions, allowed_change) in fixtures.items():
        if f"Simulated fault [{key}]" not in symptom:
            continue
        return {
            "summary": f"Simulated research fixture: {cause}. This is not live hardware diagnosis.",
            "visual_inspection": _offline_visual_inspection(context),
            "hypotheses": [
                {"cause": cause, "confidence": 0.7, "supporting_evidence": [symptom], "contradicting_evidence": [], "status": "unconfirmed"}
            ],
            "next_test": {
                "title": title,
                "rationale": "Inspect one documented variable in the synthetic fixture.",
                "instructions": instructions,
                "allowed_changes": [allowed_change],
                "risk": "low",
                "expected_outcomes": [
                    {"outcome": "Mismatch found", "meaning": "The simulated hypothesis is supported."},
                    {"outcome": "No mismatch", "meaning": "Record the result and request another diagnosis."},
                ],
                "requires_confirmation": False,
            },
            "missing_information": [],
            "warnings": ["Synthetic fixture only; no physical validation performed."],
        }
    return None


def generate_mock_diagnosis(context: dict[str, Any]) -> dict[str, Any]:
    payload = _legacy_mock_diagnosis(context)
    project = context.get("project", {})
    targets = project.get("action_targets", {})
    pins = targets.get("pins", [])
    busy = next((p for p in pins if str(p.get("signal", "")).lower() == "busy"), None)
    kind = "inspect_pin" if busy and _busy_pin_scenario(context) else "read_serial"
    symptom = str(context.get("symptom", ""))
    if "[servo-power]" in symptom:
        kind = "inspect_power"
    elif "[wrong-driver]" in symptom:
        kind = "inspect_firmware"
    missing = []
    if "[incorrect-gpio]" in symptom:
        kind = "inspect_pin" if pins else "clarify"
        busy = pins[0] if pins else None
        missing = [] if pins else ["pin_assignments"]
    for marker, field in (("missing-info", "board"), ("ambiguous-photo", "clearer_photo"), ("contradictory-evidence", "pin_assignments")):
        if f"[{marker}]" in symptom:
            kind, missing = "clarify", [field]
    fixture_evidence = [
        int(item["id"])
        for item in context.get("evidence_summary", [])
        if str(item.get("content", "")).startswith("Synthetic benchmark evidence:")
    ]
    for hypothesis in payload["hypotheses"]:
        hypothesis["supporting_evidence_ids"] = fixture_evidence[:1]
        hypothesis["uncertainties"] = ["Synthetic offline fixture; no physical cause is established."]
    payload["action"] = {
        "version": 1,
        "kind": kind,
        "project_revision": project.get("revision", 1),
        "target_id": busy["id"] if kind == "inspect_pin" and busy is not None else None,
        "missing_fields": missing,
    }
    return payload
