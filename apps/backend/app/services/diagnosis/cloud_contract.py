"""Shared structured-output helpers for cloud diagnosis providers."""

from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from app.schemas.contracts import DiagnosisResponse
from app.services.diagnosis.provider import DiagnosisProviderError


def diagnosis_json_schema() -> dict[str, Any]:
    """Return the diagnosis schema in the strict subset accepted by cloud APIs."""
    schema = DiagnosisResponse.model_json_schema()

    def normalize(node: Any) -> None:
        if isinstance(node, dict):
            node.pop("default", None)
            if node.get("type") == "object" or "properties" in node:
                properties = node.get("properties", {})
                node["additionalProperties"] = False
                node["required"] = list(properties)
            for value in node.values():
                normalize(value)
        elif isinstance(node, list):
            for value in node:
                normalize(value)

    normalize(schema)
    return schema


def validate_diagnosis_json(text: str, provider_label: str) -> DiagnosisResponse:
    try:
        return DiagnosisResponse.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValidationError, TypeError) as error:
        raise DiagnosisProviderError(
            f"{provider_label} returned a response that did not match the diagnosis contract.",
            code="invalid_contract",
        ) from error
