"""Anthropic-backed diagnosis provider. The API key comes from the OS keychain
or environment, is used only inside this module, and is never logged or
returned to the frontend."""
from __future__ import annotations

import json
import logging

import httpx

from app.core.secrets import get_api_key
from app.prompts.diagnosis_v1 import SYSTEM_PROMPT
from app.schemas.contracts import DiagnosticContext, DiagnosisResponse
from app.services.diagnosis.provider import DiagnosisProviderError

logger = logging.getLogger(__name__)
_API_URL = "https://api.anthropic.com/v1/messages"
_TIMEOUT = 60.0


class AnthropicDiagnosisProvider:
    name = "anthropic"

    def __init__(self, model: str = "claude-sonnet-4-6") -> None:
        self.model = model

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
        api_key = get_api_key("anthropic")
        if not api_key:
            raise DiagnosisProviderError(
                "No Anthropic API key is configured. Add one in Settings, or switch to the built-in mock provider."
            )
        body = {
            "model": self.model,
            "max_tokens": 3000,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": diagnostic_context.model_dump_json()}],
        }
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                response = await client.post(_API_URL, json=body, headers=headers)
        except httpx.TimeoutException as error:
            raise DiagnosisProviderError("The AI provider timed out. Try again or use the mock provider.") from error
        except httpx.HTTPError as error:
            raise DiagnosisProviderError(f"Could not reach the AI provider: {error.__class__.__name__}.") from error
        if response.status_code == 401:
            raise DiagnosisProviderError("The AI provider rejected the API key. Re-enter it in Settings.")
        if response.status_code >= 400:
            raise DiagnosisProviderError(f"AI provider error (HTTP {response.status_code}).")
        try:
            text = "".join(block.get("text", "") for block in response.json().get("content", []) if block.get("type") == "text")
            payload = json.loads(text.strip().removeprefix("```json").removesuffix("```").strip())
        except (json.JSONDecodeError, KeyError, AttributeError) as error:
            raise DiagnosisProviderError("The AI provider returned invalid JSON; the diagnosis was rejected.") from error
        try:
            return DiagnosisResponse.model_validate(payload)
        except Exception as error:
            raise DiagnosisProviderError(f"The AI response violated the diagnosis contract: {error}") from error
