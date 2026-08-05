"""OpenAI Responses API diagnosis adapter with strict structured output."""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import Awaitable, Callable

import httpx

from app.core.config import get_settings
from app.core.secrets import get_api_key
from app.prompts.diagnosis_v1 import SYSTEM_PROMPT
from app.schemas.contracts import DiagnosisResponse, DiagnosticContext
from app.services.diagnosis.cloud_contract import diagnosis_json_schema, validate_diagnosis_json
from app.services.diagnosis.provider import DiagnosisProviderError, ProviderHealth

_API_ROOT = "https://api.openai.com/v1"
_TRANSIENT_STATUS = {429, 500, 502, 503, 504}
Sleep = Callable[[float], Awaitable[None]]


class OpenAIDiagnosisProvider:
    name = "openai"

    def __init__(
        self, model: str = "gpt-5.6-sol", *, transport: httpx.AsyncBaseTransport | None = None, sleep: Sleep = asyncio.sleep
    ) -> None:
        settings = get_settings()
        self.model = model
        self.timeout = settings.provider_timeout_seconds
        self.max_retries = settings.provider_max_retries
        self.context_limit = settings.provider_context_max_characters
        self.retry_base = settings.provider_retry_base_seconds
        self.transport = transport
        self.sleep = sleep

    def _headers(self) -> dict[str, str]:
        key = get_api_key("openai")
        if not key:
            raise DiagnosisProviderError(
                "No OpenAI API key is configured. Add one in Settings, or switch to Offline Demo Mode.", code="api_key_missing"
            )
        return {"authorization": f"Bearer {key}", "content-type": "application/json"}

    async def _request(self, method: str, path: str, *, json_body: dict[str, object] | None = None) -> httpx.Response:
        headers = self._headers()
        for attempt in range(self.max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
                    response = await client.request(method, f"{_API_ROOT}{path}", json=json_body, headers=headers)
            except httpx.TimeoutException as error:
                if attempt >= self.max_retries:
                    raise DiagnosisProviderError(
                        "OpenAI timed out. Retry or switch to Offline Demo Mode.", code="timeout", retryable=True
                    ) from error
                await self.sleep(self.retry_base * (2**attempt))
                continue
            except httpx.HTTPError as error:
                if attempt >= self.max_retries:
                    raise DiagnosisProviderError(
                        "OpenAI could not be reached. Check the connection and retry.", code="unreachable", retryable=True
                    ) from error
                await self.sleep(self.retry_base * (2**attempt))
                continue
            if response.status_code not in _TRANSIENT_STATUS or attempt >= self.max_retries:
                return response
            retry_after = response.headers.get("retry-after")
            try:
                delay = min(5.0, max(0.0, float(retry_after))) if retry_after else self.retry_base * (2**attempt)
            except ValueError:
                delay = self.retry_base * (2**attempt)
            await self.sleep(delay)
        raise AssertionError("bounded retry loop must return or raise")

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.status_code == 401:
            raise DiagnosisProviderError("OpenAI rejected the API key. Re-enter it in Settings.", code="api_key_rejected")
        if response.status_code == 429:
            raise DiagnosisProviderError(
                "OpenAI is rate limiting requests. Wait and retry, or use Offline Demo Mode.", code="rate_limited", retryable=True
            )
        if response.status_code >= 500:
            raise DiagnosisProviderError(
                "OpenAI is temporarily unavailable. Retry or use Offline Demo Mode.", code="provider_unavailable", retryable=True
            )
        if response.status_code >= 400:
            raise DiagnosisProviderError("OpenAI rejected the request.", code="request_rejected")

    @staticmethod
    def _response_text(response: httpx.Response) -> str:
        try:
            payload = response.json()
            if isinstance(payload.get("output_text"), str):
                return str(payload["output_text"])
            texts = [
                block.get("text", "")
                for item in payload.get("output", [])
                if item.get("type") == "message"
                for block in item.get("content", [])
                if block.get("type") == "output_text"
            ]
            if not texts:
                raise ValueError("missing output_text")
            return "".join(texts)
        except (json.JSONDecodeError, AttributeError, TypeError, ValueError) as error:
            raise DiagnosisProviderError(
                "OpenAI returned an unreadable response. The diagnosis was rejected.", code="invalid_response"
            ) from error

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
        context_json = diagnostic_context.model_dump_json()
        if len(context_json) > self.context_limit:
            raise DiagnosisProviderError(
                f"The approved context exceeds the OpenAI budget of {self.context_limit:,} characters. Remove evidence or serial lines.",
                code="context_too_large",
            )
        user_content: list[dict[str, object]] = [{"type": "input_text", "text": context_json}]
        for image in diagnostic_context.image_attachments:
            user_content.extend(
                [
                    {"type": "input_text", "text": f"Image evidence #{image.evidence_id}: {image.title}"},
                    {
                        "type": "input_image",
                        "image_url": f"data:{image.mime_type};base64,{base64.b64encode(image.data).decode('ascii')}",
                        "detail": "high",
                    },
                ]
            )
        body: dict[str, object] = {
            "model": self.model,
            "input": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_content}],
            "max_output_tokens": 3000,
            "reasoning": {"effort": "low"},
            "text": {"format": {"type": "json_schema", "name": "hardware_diagnosis", "strict": True, "schema": diagnosis_json_schema()}},
            "store": False,
        }
        response = await self._request("POST", "/responses", json_body=body)
        self._raise_for_status(response)
        return validate_diagnosis_json(self._response_text(response), "OpenAI")

    async def health(self) -> ProviderHealth:
        try:
            response = await self._request("GET", f"/models/{self.model}")
            self._raise_for_status(response)
        except DiagnosisProviderError as error:
            return ProviderHealth("unavailable", error.code, str(error), self.name, self.model)
        return ProviderHealth("ready", "provider_ready", "OpenAI is reachable and the model is available.", self.name, self.model)
