"""Versioned parameter-only requests. Text is never authorization to act."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ActionKind = Literal["inspect_pin", "inspect_component", "inspect_power", "inspect_firmware", "read_serial", "clarify"]
MissingField = Literal["board", "pin_assignments", "component_model", "power_source", "firmware_folder", "serial_log", "clearer_photo"]


class DiagnosticAction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[1] = 1
    kind: ActionKind
    project_revision: int = Field(ge=1)
    target_id: int | None = Field(default=None, ge=1)
    missing_fields: list[MissingField] = Field(default_factory=list, max_length=7)
