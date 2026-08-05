from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest

from app.domain.mock_diagnosis import generate_mock_diagnosis
from app.schemas.contracts import DiagnosticContext, DiagnosticImage
from app.services.diagnosis import anthropic_provider as module
from app.services.diagnosis.anthropic_provider import AnthropicDiagnosisProvider
from app.services.diagnosis.provider import DiagnosisProviderError


def _context() -> DiagnosticContext:
    return DiagnosticContext(
        project={"name": "Rig", "board": "ESP32-S3"},
        symptom="Display is busy",
        pin_assignments={"busy": "GPIO25"},
        recent_changes=[],
        serial_excerpt=[],
        evidence_summary=[],
        previous_experiments=[],
    )


def _response(payload: dict[str, Any], status: int = 200, headers: dict[str, str] | None = None) -> httpx.Response:
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    body = {"content": [{"type": "text", "text": json.dumps(payload)}]}
    return httpx.Response(status, json=body, headers=headers, request=request)


@pytest.fixture(autouse=True)
def _api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "get_api_key", lambda provider: "super-secret-test-key")


@pytest.mark.asyncio
async def test_rate_limit_retries_are_bounded_and_privacy_safe(caplog: pytest.LogCaptureFixture) -> None:
    calls = 0
    delays: list[float] = []
    valid = generate_mock_diagnosis(_context().model_dump())

    async def no_sleep(delay: float) -> None:
        delays.append(delay)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            return httpx.Response(429, headers={"retry-after": "0.01"}, request=request)
        return _response(valid)

    provider = AnthropicDiagnosisProvider(transport=httpx.MockTransport(handler), sleep=no_sleep)
    result = await provider.diagnose(_context())
    assert result.summary
    assert calls == 3
    assert delays == [0.01, 0.01]
    assert "super-secret-test-key" not in caplog.text


@pytest.mark.asyncio
async def test_one_contract_repair_attempt() -> None:
    calls = 0
    valid = generate_mock_diagnosis(_context().model_dump())

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return _response({"not": "valid"} if calls == 1 else valid)

    provider = AnthropicDiagnosisProvider(transport=httpx.MockTransport(handler))
    result = await provider.diagnose(_context())
    assert result.summary
    assert calls == 2


@pytest.mark.asyncio
async def test_anthropic_sends_circuit_photo_as_multimodal_input() -> None:
    valid = generate_mock_diagnosis(_context().model_dump())

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        content = body["messages"][0]["content"]
        assert content[0]["type"] == "text"
        assert content[1] == {"type": "text", "text": "Image evidence #9: Breadboard"}
        assert content[2]["type"] == "image"
        assert content[2]["source"]["media_type"] == "image/jpeg"
        assert content[2]["source"]["data"]
        return _response(valid)

    context = _context()
    context.image_attachments = [
        DiagnosticImage(
            evidence_id=9,
            title="Breadboard",
            mime_type="image/jpeg",
            checksum="b" * 64,
            data=b"test-jpeg-bytes",
        )
    ]
    result = await AnthropicDiagnosisProvider(transport=httpx.MockTransport(handler)).diagnose(context)
    assert result.summary


@pytest.mark.asyncio
async def test_timeout_is_classified_after_bounded_attempts() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("timeout", request=request)

    async def no_sleep(delay: float) -> None:
        return None

    provider = AnthropicDiagnosisProvider(transport=httpx.MockTransport(handler), sleep=no_sleep)
    with pytest.raises(DiagnosisProviderError) as raised:
        await provider.diagnose(_context())
    assert raised.value.code == "timeout"
    assert raised.value.retryable is True
    assert calls == provider.max_retries + 1


@pytest.mark.asyncio
async def test_context_budget_blocks_before_transmission() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return _response({})

    provider = AnthropicDiagnosisProvider(transport=httpx.MockTransport(handler))
    provider.context_limit = 10
    with pytest.raises(DiagnosisProviderError) as raised:
        await provider.diagnose(_context())
    assert raised.value.code == "context_too_large"
    assert calls == 0


@pytest.mark.asyncio
async def test_retry_wait_is_cancellable() -> None:
    entered_sleep = asyncio.Event()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, request=request)

    async def blocking_sleep(delay: float) -> None:
        entered_sleep.set()
        await asyncio.sleep(60)

    provider = AnthropicDiagnosisProvider(transport=httpx.MockTransport(handler), sleep=blocking_sleep)
    task = asyncio.create_task(provider.diagnose(_context()))
    await entered_sleep.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_health_reports_key_rejection_without_raising() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, request=request)

    provider = AnthropicDiagnosisProvider(transport=httpx.MockTransport(handler))
    health = await provider.health()
    assert health.status == "unavailable"
    assert health.code == "api_key_rejected"
