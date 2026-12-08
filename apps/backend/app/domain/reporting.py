"""Debugging report generation.

Pure functions that turn an assembled export payload (plain dicts gathered by
the report service) into Markdown and JSON documents.
"""

from __future__ import annotations

import json
from typing import Any


def build_json_report(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str)


def _section(title: str) -> list[str]:
    return ["", f"## {title}", ""]


def build_markdown_report(payload: dict[str, Any]) -> str:
    project = payload.get("project", {})
    lines: list[str] = [
        f"# LastKnownGood Debugging Report — {project.get('name', 'Untitled project')}",
        "",
        f"Generated: {payload.get('generated_at', '')}",
        f"Status: **{project.get('status', 'unknown')}**  |  Workflow: `{project.get('workflow_state', '')}`",
    ]
    if project.get("description"):
        lines += ["", project["description"]]

    lines += _section("Hardware Configuration")
    board = payload.get("board") or {}
    lines.append(
        f"- **Board:** {board.get('name', 'Not set')} ({board.get('architecture', '—')}, {board.get('voltage_level', '—')}V logic)"
    )
    lines.append(f"- **Power source:** {project.get('power_source') or 'Not set'}")
    lines.append(f"- **Serial:** {project.get('active_serial_port') or '—'} @ {project.get('baud_rate') or '—'} baud")
    lines.append(f"- **Firmware path:** `{project.get('firmware_path') or 'Not set'}`")
    components = payload.get("components", [])
    if components:
        lines += ["", "### Components", "", "| Type | Model | Qty | Voltage |", "|---|---|---|---|"]
        lines += [
            f"| {c.get('type', '')} | {c.get('manufacturer', '')} {c.get('model', '')} "
            f"| {c.get('quantity', 1)} | {c.get('voltage') or '—'} |"
            for c in components
        ]
    pins = payload.get("pins", [])
    if pins:
        lines += ["", "### Pin assignments", "", "| Signal | Board pin | Direction | Verified |", "|---|---|---|---|"]
        lines += [
            f"| {p.get('signal_name', '')} | {p.get('board_pin', '')} "
            f"| {p.get('direction') or '—'} | {'yes' if p.get('verified') else 'no'} |"
            for p in pins
        ]

    lines += _section("Symptom History")
    observations = payload.get("observations", [])
    if observations:
        for obs in observations:
            lines.append(f"- `{obs.get('created_at', '')}` **{obs.get('type', 'note')}** — {obs.get('content', '')}")
    else:
        lines.append("_No observations recorded._")

    lines += _section("Evidence")
    evidence = payload.get("evidence", [])
    if evidence:
        for item in evidence:
            location = "removed by owner; historical ID/checksum retained" if item.get("deleted_at") else item.get("file_path") or "inline"
            lines.append(f"- **{item.get('type', '')}** — {item.get('title', '')} (`{location}`)")
    else:
        lines.append("_No evidence attached._")

    lines += _section("Diagnoses and Hypotheses")
    diagnoses = payload.get("diagnoses", [])
    if not diagnoses:
        lines.append("_No diagnoses requested._")
    for diagnosis in diagnoses:
        lines += [
            f"### {diagnosis.get('created_at', '')} — {diagnosis.get('model_provider', '')} / {diagnosis.get('model_name', '')}",
            "",
            diagnosis.get("summary", ""),
            "",
        ]
        for hypothesis in diagnosis.get("hypotheses", []):
            lines.append(
                f"{hypothesis.get('rank', '?')}. **{hypothesis.get('cause', '')}** — "
                f"confidence {float(hypothesis.get('confidence', 0)):.0%}, status `{hypothesis.get('status', '')}`"
            )
            for item in hypothesis.get("supporting_evidence", []):
                lines.append(f"    - supports: {item}")
            for item in hypothesis.get("contradicting_evidence", []):
                lines.append(f"    - contradicts: {item}")

    lines += _section("Experiments")
    experiments = payload.get("experiments", [])
    if not experiments:
        lines.append("_No experiments run._")
    for experiment in experiments:
        lines += [
            f"### {experiment.get('title', '')}  `{experiment.get('status', '')}` — risk: {experiment.get('risk_level', '')}",
            "",
        ]
        for step_number, step in enumerate(experiment.get("instructions", []), start=1):
            lines.append(f"{step_number}. {step}")
        result = experiment.get("result")
        if result:
            lines += [
                "",
                f"**Result:** {result.get('outcome', '')}",
                f"**Effect on hypothesis:** `{result.get('hypothesis_effect', '')}`",
            ]
            if result.get("notes"):
                lines.append(f"**Notes:** {result['notes']}")
        lines.append("")

    root_cause = payload.get("root_cause")
    lines += _section("Root Cause")
    lines.append(root_cause or "_Not yet confirmed._")

    lines += _section("Known-Good Checkpoint")
    checkpoint = payload.get("checkpoint")
    if checkpoint:
        lines += [
            f"- **Name:** {checkpoint.get('name', '')}",
            f"- **Created:** {checkpoint.get('created_at', '')}",
            f"- **Firmware hash:** `{checkpoint.get('firmware_hash', '')}`",
            f"- **Git commit:** `{checkpoint.get('git_commit') or '—'}`",
        ]
    else:
        lines.append("_No checkpoint saved yet._")

    lines += _section("Restoration Instructions")
    lines += [
        "1. Open the checkpoint in LastKnownGood and download the firmware archive.",
        "2. Restore wiring to the pin assignments listed in the checkpoint snapshot.",
        "3. Restore the power configuration listed above before applying power.",
        "4. Flash the archived firmware with your usual toolchain (LastKnownGood never flashes automatically).",
        "5. Reconnect serial at the recorded port and baud rate and confirm the successful serial excerpt reappears.",
    ]

    lines += _section("Timeline")
    for event in payload.get("timeline", []):
        lines.append(f"- `{event.get('created_at', '')}` **{event.get('event_type', '')}** — {event.get('title', '')}")

    return "\n".join(lines).rstrip() + "\n"
