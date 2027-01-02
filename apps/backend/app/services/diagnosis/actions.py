"""Backend-owned eligibility and compilation for the action v1 allowlist.

All actions are manual, observational and reversible. No code, shell commands,
Git mutation, flashing, power changes or connection changes can be requested.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.db.models.entities import Component, PinAssignment, Project
from app.domain.safety import validate_test
from app.schemas.actions import DiagnosticAction
from app.schemas.contracts import ExpectedOutcome, ProposedTest


@dataclass(frozen=True)
class ActionDecision:
    test: ProposedTest | None
    prerequisites: tuple[str, ...] = ()
    power_disconnected: bool = False
    clarification: tuple[str, ...] = ()


CLARIFICATIONS = {
    "board": "Select the development board in project settings.",
    "pin_assignments": "Record and check the pin assignment in project settings.",
    "component_model": "Record the component model and its specification.",
    "power_source": "Record the power source; do not change it for this observation.",
    "firmware_folder": "Select an accessible firmware folder.",
    "serial_log": "Record a serial configuration and collect a short serial log.",
    "clearer_photo": "Provide a clearer circuit photograph; a photo cannot verify electrical measurements.",
}


def compile_action(db: Session, project: Project, action: DiagnosticAction) -> ActionDecision:
    if project.archived_at is not None:
        raise ApplicationError(status_code=409, detail="Archived projects cannot authorize experiments.")
    if action.project_revision != project.revision:
        raise ApplicationError(status_code=409, detail="The diagnostic action targets an obsolete project revision.")
    if action.kind == "clarify":
        if action.target_id is not None or not action.missing_fields:
            raise ApplicationError(status_code=422, detail="Clarification requires known missing fields and no target.")
        return ActionDecision(None, clarification=tuple(CLARIFICATIONS[field] for field in dict.fromkeys(action.missing_fields)))
    if action.missing_fields:
        raise ApplicationError(status_code=422, detail="A runnable action cannot also request ambiguous missing parameters.")
    power_off = action.kind in {"inspect_pin", "inspect_component", "inspect_power"}
    if power_off:
        context_verdict = validate_test(
            {
                "title": "Recorded supply context",
                "rationale": project.power_source or "Unknown supply",
                "instructions": ["Read the recorded supply context only."],
                "allowed_changes": ["power inspection"],
                "risk": "low",
                "expected_outcomes": [{"outcome": "Record reviewed", "meaning": "Clarify before physical work."}],
            }
        )
        if not context_verdict.allowed:
            raise ApplicationError(
                status_code=422,
                detail="The recorded supply is not eligible for a physical inspection: " + "; ".join(context_verdict.reasons),
            )
    prerequisites: tuple[str, ...] = ("Disconnect board and peripheral power before inspection.",) if power_off else ()
    title: str
    steps: list[str]
    category: str
    if action.kind in {"inspect_pin", "inspect_component"}:
        if action.target_id is None:
            field = "pin_assignments" if action.kind == "inspect_pin" else "component_model"
            return ActionDecision(None, clarification=(CLARIFICATIONS[field],))
        if action.kind == "inspect_pin":
            pin = db.get(PinAssignment, action.target_id)
            if pin is None or pin.project_id != project.id:
                raise ApplicationError(status_code=422, detail="The action pin must belong to this project.")
            if (
                project.board_profile
                and pin.voltage
                and project.board_profile.voltage_level
                and pin.voltage > project.board_profile.voltage_level
            ):
                return ActionDecision(
                    None, clarification=("Pin and board voltage records conflict. Verify specifications before inspection.",)
                )
            title = f"Inspect recorded pin {pin.signal_name[:60]}"
            steps = [
                f"Read the recorded assignment: {pin.signal_name[:60]} → {pin.board_pin[:30]}.",
                "Visually inspect this single connection against the record. Do not move wires or reconnect power.",
            ]
            category = "pin wiring inspection"
        else:
            component = db.get(Component, action.target_id)
            if component is None or component.project_id != project.id:
                raise ApplicationError(status_code=422, detail="The action component must belong to this project.")
            if not component.model:
                return ActionDecision(None, clarification=(CLARIFICATIONS["component_model"],))
            title = f"Inspect component #{component.id}"
            steps = [
                "Read this component's visible model label and compare it with the recorded specification.",
                "Do not modify connections, components or power sources.",
            ]
            category = "component inspection"
    else:
        if action.target_id is not None:
            raise ApplicationError(status_code=422, detail="This action does not accept an object target.")
        if action.kind == "inspect_power":
            if not project.power_source:
                return ActionDecision(None, clarification=(CLARIFICATIONS["power_source"],))
            title, category = "Inspect the documented supply", "power supply inspection"
            steps = [
                "Read the supply label and compare it with the board/component specifications.",
                "Do not measure live conductors, change the supply, or reconnect power.",
            ]
        elif action.kind == "inspect_firmware":
            from pathlib import Path

            if not project.firmware_path or not Path(project.firmware_path).is_dir():
                return ActionDecision(None, clarification=(CLARIFICATIONS["firmware_folder"],))
            title, category = "Inspect firmware changes", "firmware inspection"
            steps = [
                "Read the linked firmware/Git change summary.",
                "Compare one recorded change with the observed symptom; do not edit, execute, compile, flash or commit.",
            ]
        else:
            if not project.baud_rate and not project.board_profile:
                return ActionDecision(None, clarification=(CLARIFICATIONS["serial_log"],))
            baud = project.baud_rate or (project.board_profile.default_baud_rate if project.board_profile else 115200)
            title, category = "Observe serial output", "serial observation"
            steps = [
                f"Use Serial Monitor with the recorded baud rate {baud} and a manually selected device.",
                "Read a short output excerpt. Do not send commands or modify firmware, wiring or power.",
            ]
    instructions = [*prerequisites, *steps, "Record the observation. If the situation is unclear, stop and add a clarification."]
    test = ProposedTest(
        title=title,
        rationale="Backend-validated manual observation of one recorded variable.",
        instructions=instructions,
        allowed_changes=[category],
        risk="caution" if power_off else "low",
        requires_confirmation=power_off,
        expected_outcomes=[
            ExpectedOutcome(outcome="Record agrees with the observation", meaning="This mismatch hypothesis is weakened."),
            ExpectedOutcome(outcome="Record differs or observation is uncertain", meaning="Record evidence and clarify before any change."),
        ],
    )
    return ActionDecision(test, prerequisites, power_off)
