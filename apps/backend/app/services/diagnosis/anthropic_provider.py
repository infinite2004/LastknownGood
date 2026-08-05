"""Resilient Anthropic adapter with bounded retries and one contract repair."""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import Awaitable, Callable

import httpx
from pydantic import ValidationError

from app.core.config import get_settings
from app.core.secrets import get_api_key
from app.prompts.diagnosis_v1 import SYSTEM_PROMPT
from app.schemas.contracts import DiagnosisResponse, DiagnosticContext
from app.services.diagnosis.provider import DiagnosisProviderError, ProviderHealth

_API_ROOT = "https://api.anthropic.com/v1"
_TRANSIENT_STATUS = {429, 500, 502, 503, 504}
Sleep = Callable[[float], Awaitable[None]]


class AnthropicDiagnosisProvider:
    name = "anthropic"

    def __init__(
        self,
        model: str = "claude-sonnet-4-6",
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Sleep = asyncio.sleep,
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
        api_key = get_api_key("anthropic")
        if not api_key:
            raise DiagnosisProviderError(
                "No Anthropic API key is configured. Add one in Settings, or switch to Offline Demo Mode.",
                code="api_key_missing",
            )
        return {"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}

    async def _request(self, method: str, path: str, *, json_body: dict[str, object] | None = None) -> httpx.Response:
        headers = self._headers()
        for attempt in range(self.max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
                    response = await client.request(method, f"{_API_ROOT}{path}", json=json_body, headers=headers)
            except httpx.TimeoutException as error:
                if attempt >= self.max_retries:
                    raise DiagnosisProviderError(
                        "Anthropic timed out. Retry or switch to Offline Demo Mode.", code="timeout", retryable=True
                    ) from error
                await self.sleep(self.retry_base * (2**attempt))
                continue
            except httpx.HTTPError as error:
                if attempt >= self.max_retries:
                    raise DiagnosisProviderError(
                        "Anthropic could not be reached. Check the connection and retry.", code="unreachable", retryable=True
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
            raise DiagnosisProviderError("Anthropic rejected the API key. Re-enter it in Settings.", code="api_key_rejected")
        if response.status_code == 429:
            raise DiagnosisProviderError(
                "Anthropic is rate limiting requests. Wait and retry, or use Offline Demo Mode.", code="rate_limited", retryable=True
            )
        if response.status_code >= 500:
            raise DiagnosisProviderError(
                "Anthropic is temporarily unavailable. Retry or use Offline Demo Mode.", code="provider_unavailable", retryable=True
            )
        if response.status_code >= 400:
            raise DiagnosisProviderError("Anthropic rejected the request.", code="request_rejected")

    @staticmethod
    def _response_text(response: httpx.Response) -> str:
        try:
            content = response.json().get("content", [])
            return "".join(block.get("text", "") for block in content if block.get("type") == "text")
        except (json.JSONDecodeError, AttributeError, TypeError) as error:
            raise DiagnosisProviderError(
                "Anthropic returned an unreadable response. The diagnosis was rejected.", code="invalid_response"
            ) from error

    @staticmethod
    def _validate(text: str) -> DiagnosisResponse:
        try:
            payload = json.loads(text.strip().removeprefix("```json").removesuffix("```").strip())
            return DiagnosisResponse.model_validate(payload)
        except (json.JSONDecodeError, ValidationError, TypeError) as error:
            raise DiagnosisProviderError(
                "Anthropic returned a response that did not match the diagnosis contract.", code="invalid_contract"
            ) from error

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
        context_json = diagnostic_context.model_dump_json()
        if len(context_json) > self.context_limit:
            raise DiagnosisProviderError(
                f"The approved context exceeds the Anthropic budget of {self.context_limit:,} characters. Remove evidence or serial lines.",
                code="context_too_large",
            )
        user_content: list[dict[str, object]] = [{"type": "text", "text": context_json}]
        for image in diagnostic_context.image_attachments:
            user_content.extend(
                [
                    {"type": "text", "text": f"Image evidence #{image.evidence_id}: {image.title}"},
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": image.mime_type,
                            "data": base64.b64encode(image.data).decode("ascii"),
                        },
                    },
                ]
            )
        messages: list[dict[str, object]] = [{"role": "user", "content": user_content}]
        body: dict[str, object] = {
            "model": self.model,
            "max_tokens": 3000,
            "system": SYSTEM_PROMPT,
            "messages": messages,
        }
        response = await self._request("POST", "/messages", json_body=body)
        self._raise_for_status(response)
        text = self._response_text(response)
        try:
            return self._validate(text)
        except DiagnosisProviderError:
            repair_messages = [
                *messages,
                {"role": "assistant", "content": text[:20_000]},
                {
                    "role": "user",
                    "content": "Return one corrected JSON object matching the requested diagnosis contract. No prose or code fences.",
                },
            ]
            repair_body = {**body, "messages": repair_messages}
            repair = await self._request("POST", "/messages", json_body=repair_body)
            self._raise_for_status(repair)
            try:
                return self._validate(self._response_text(repair))
            except DiagnosisProviderError as repair_error:
                raise DiagnosisProviderError(
                    "Anthropic did not return a valid diagnosis after one repair attempt.", code="repair_failed"
                ) from repair_error

    async def health(self) -> ProviderHealth:
        try:
            response = await self._request("GET", f"/models/{self.model}")
            self._raise_for_status(response)
        except DiagnosisProviderError as error:
            return ProviderHealth("unavailable", error.code, str(error), self.name, self.model)
        return ProviderHealth("ready", "provider_ready", "Anthropic is reachable and the model is available.", self.name, self.model)
