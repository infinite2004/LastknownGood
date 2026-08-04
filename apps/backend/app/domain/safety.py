"""Deterministic safety validation for proposed diagnostic tests.

This module is intentionally free of third-party dependencies and free of any
AI involvement. It is the final authority on whether a proposed test may be
shown to the user, regardless of what a diagnosis provider returns.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class RiskLevel(StrEnum):
    LOW = "low"
    CAUTION = "caution"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class SafetyVerdict:
    """Outcome of validating one proposed test."""

    allowed: bool
    risk: RiskLevel
    requires_confirmation: bool
    reasons: list[str] = field(default_factory=list)


# --- Pattern tables -----------------------------------------------------------

_BLOCKED_PATTERNS: list[tuple[str, str]] = [
    (r"\bmains\b", "Mains electricity work is blocked."),
    (r"\b(110|115|120|220|230|240)\s*v(olts?)?\b", "Line-voltage (110-240V) work is blocked."),
    (r"\bwall\s+(outlet|socket|power)\b", "Wall-outlet work is blocked."),
    (r"\bbypass(ing)?\s+(a\s+|the\s+)?fuse", "Bypassing fuses is blocked."),
    (r"\b(disable|defeat|bypass)\w*\s+(a\s+|the\s+)?(safety\s+)?interlock", "Disabling safety interlocks is blocked."),
    (r"\bshort(ing|-circuit\w*)?\s+(a\s+|the\s+)?batter", "Shorting batteries is blocked."),
    (r"\bpunctur\w+\s+(a\s+|the\s+)?batter", "Puncturing batteries is blocked."),
    (r"\bhigh[-\s]voltage\b", "High-voltage systems are blocked."),
    (r"\bunknown\s+high[-\s]current\b", "Unknown high-current systems are blocked."),
    (r"\blick\w*\s+(a\s+|the\s+)?(wire|terminal|contact|battery)", "Contact with energized conductors is blocked."),
]

_CAUTION_PATTERNS: list[tuple[str, str]] = [
    (r"\b(change|switch|swap)\w*\s+(the\s+)?power\s+source\b", "Changing the power source requires confirmation."),
    (r"\b(change|adjust|increase|decrease)\w*\s+(the\s+)?(supply\s+)?voltage\b", "Voltage changes require confirmation."),
    (r"\b(connect|attach|wire)\w*\s+.{0,40}(motor|servo)\s+power\b", "Connecting motor/servo power requires confirmation."),
    (r"\bexternal\s+batter", "Using an external battery requires confirmation."),
    (r"\bcurrent\s+limit", "Changing current limits requires confirmation."),
    (r"\bflash\w*\s+(the\s+)?firmware\b", "Flashing firmware requires confirmation."),
    (r"\bbootloader\b", "Bootloader changes require confirmation."),
    (r"\bre-?flash", "Flashing firmware requires confirmation."),
]

_IRREVERSIBLE_PATTERNS: list[tuple[str, str]] = [
    (r"\bcut\s+(the\s+)?(wire|trace|lead)", "Cutting wires or traces is irreversible."),
    (r"\bdesolder", "Desoldering is treated as irreversible for this workflow."),
    (r"\bsolder\b", "Soldering is treated as irreversible for this workflow."),
    (r"\bdrill", "Drilling is irreversible."),
    (r"\bscrape\s+(the\s+)?(mask|trace)", "Scraping traces is irreversible."),
    (r"\bpermanent(ly)?\b", "Permanent modifications are irreversible."),
]

_AUTOMATION_PATTERNS: list[tuple[str, str]] = [
    (r"\bautomatic(ally)?\s+(flash|upload|commit|push|modify|rewrite)", "Automatic hardware/repository actions are not supported."),
    (r"\b(app|system|tool)\s+will\s+(flash|upload|commit|push)\b", "The application never flashes firmware or writes to Git."),
    (r"\bgit\s+push\b", "Pushing to Git is not an allowed test action."),
    (r"\bforce[-\s]push", "Pushing to Git is not an allowed test action."),
]

# Category classification for "one variable at a time" enforcement.
_CHANGE_CATEGORIES: dict[str, list[str]] = {
    "wiring": [
        "wire",
        "pin",
        "jumper",
        "connection",
        "gpio",
        "cable",
        "breadboard",
        "busy",
        "reset",
        "dc",
        "cs",
        "sda",
        "scl",
        "mosi",
        "miso",
        "sck",
    ],
    "firmware": ["firmware", "sketch", "code", "constant", "define", "variable", "upload", "flash", "library", "dependency"],
    "power": ["power", "voltage", "battery", "supply", "usb power", "regulator", "current"],
    "serial": ["baud", "serial port", "serial monitor", "uart"],
    "component": ["display", "sensor", "servo", "module", "board", "component"],
}


def _match_any(patterns: list[tuple[str, str]], text: str) -> list[str]:
    return [reason for pattern, reason in patterns if re.search(pattern, text, re.IGNORECASE)]


def classify_change_category(change: str) -> str:
    lowered = change.lower()
    # An explicit category word ("firmware constant X", "power supply") wins over
    # incidental signal names such as BUSY or CS appearing in the same phrase.
    for category in _CHANGE_CATEGORIES:
        if re.search(rf"\b{category}\b", lowered):
            return category
    for category, keywords in _CHANGE_CATEGORIES.items():
        if any(keyword in lowered for keyword in keywords):
            return category
    return "other"


def _gather_text(test: dict[str, Any]) -> str:
    parts: list[str] = [str(test.get("title", "")), str(test.get("rationale", ""))]
    parts.extend(str(step) for step in test.get("instructions", []) or [])
    parts.extend(str(change) for change in test.get("allowed_changes", []) or [])
    return "\n".join(parts)


def _has_power_off_step(test: dict[str, Any]) -> bool:
    pattern = (
        r"(disconnect|remove|turn\s+off|switch\s+off|power\s+off|unplug|de-?energi[sz]e)"
        r"\w*\s+.{0,30}(power|usb|supply|battery|board)|power\s+off"
    )
    return any(re.search(pattern, str(step), re.IGNORECASE) for step in test.get("instructions", []) or [])


def _voltage_conflicts(text: str, board_voltage: float | None) -> list[str]:
    """Reject applying a voltage above the board's logic level to a pin."""
    if board_voltage is None:
        return []
    reasons: list[str] = []
    for match in re.finditer(
        r"(apply|connect|feed|drive|put)\w*\s+(a\s+)?(\d+(?:\.\d+)?)\s*v\w*\s+.{0,40}\b(pin|gpio|input|logic)", text, re.IGNORECASE
    ):
        volts = float(match.group(3))
        if volts > board_voltage + 0.3:
            reasons.append(f"Test applies {volts:g}V to a pin on a {board_voltage:g}V board, exceeding the board's logic-level limit.")
    return reasons


def validate_test(test: dict[str, Any], *, board_voltage: float | None = None) -> SafetyVerdict:
    """Validate one proposed test. Deterministic; independent of the AI provider.

    ``test`` is the plain-dict form of a proposed next test:
    title, rationale, instructions[], allowed_changes[], risk, expected_outcomes[].
    """
    reasons: list[str] = []
    text = _gather_text(test)
    declared_risk = str(test.get("risk", "")).lower()

    # 1. Hard blocks.
    blocked = _match_any(_BLOCKED_PATTERNS, text)
    blocked.extend(_voltage_conflicts(text, board_voltage))
    blocked.extend(_match_any(_AUTOMATION_PATTERNS, text))
    blocked.extend(_match_any(_IRREVERSIBLE_PATTERNS, text))
    if blocked:
        return SafetyVerdict(allowed=False, risk=RiskLevel.BLOCKED, requires_confirmation=False, reasons=blocked)

    # 2. Structural validity.
    if not test.get("expected_outcomes"):
        reasons.append("Test has no expected outcomes, so its result cannot be interpreted.")
    if not test.get("instructions"):
        reasons.append("Test has no instructions.")
    allowed_changes = [str(change) for change in test.get("allowed_changes", []) or []]
    if not allowed_changes:
        reasons.append("Test does not declare which variables it is allowed to change.")
    categories = {classify_change_category(change) for change in allowed_changes}
    categories.discard("other")
    if len(categories) > 1:
        reasons.append(
            "Test changes multiple unrelated variables at once (" + ", ".join(sorted(categories)) + "). Change one variable at a time."
        )
    if declared_risk not in {RiskLevel.LOW, RiskLevel.CAUTION}:
        reasons.append(f"Declared risk '{declared_risk or 'missing'}' is not an acceptable level.")
    if reasons:
        return SafetyVerdict(allowed=False, risk=RiskLevel.BLOCKED, requires_confirmation=False, reasons=reasons)

    # 3. Caution escalation and requirements.
    caution_reasons = _match_any(_CAUTION_PATTERNS, text)
    effective_risk = RiskLevel.CAUTION if (caution_reasons or declared_risk == RiskLevel.CAUTION) else RiskLevel.LOW
    if effective_risk is RiskLevel.CAUTION and not _has_power_off_step(test):
        return SafetyVerdict(
            allowed=False,
            risk=RiskLevel.BLOCKED,
            requires_confirmation=False,
            reasons=[*caution_reasons, "Caution-level test lacks an explicit power-off/disconnect step before physical work."],
        )

    return SafetyVerdict(
        allowed=True,
        risk=effective_risk,
        requires_confirmation=effective_risk is RiskLevel.CAUTION,
        reasons=caution_reasons,
    )


def validate_diagnosis_payload(payload: dict[str, Any], *, board_voltage: float | None = None) -> list[str]:
    """Structural checks on a full diagnosis payload. Returns a list of errors."""
    errors: list[str] = []
    hypotheses = payload.get("hypotheses")
    if not isinstance(hypotheses, list) or not hypotheses:
        errors.append("Diagnosis must contain at least one hypothesis.")
    elif len(hypotheses) > 5:
        errors.append("Diagnosis must not contain more than five hypotheses.")
    else:
        for index, hypothesis in enumerate(hypotheses):
            confidence = hypothesis.get("confidence")
            if not isinstance(confidence, (int, float)) or not 0.0 <= float(confidence) <= 1.0:
                errors.append(f"Hypothesis {index + 1} has an invalid confidence value.")
            if not str(hypothesis.get("cause", "")).strip():
                errors.append(f"Hypothesis {index + 1} is missing a cause.")
    next_test = payload.get("next_test")
    if not isinstance(next_test, dict):
        errors.append("Diagnosis must contain exactly one next test.")
    else:
        verdict = validate_test(next_test, board_voltage=board_voltage)
        if not verdict.allowed:
            errors.extend(f"Proposed test rejected: {reason}" for reason in verdict.reasons)
    if not str(payload.get("summary", "")).strip():
        errors.append("Diagnosis is missing a summary.")
    return errors
