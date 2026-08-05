from __future__ import annotations

import json

import httpx
import pytest

from app.domain.mock_diagnosis import generate_mock_diagnosis
from app.schemas.contracts import DiagnosticContext, DiagnosticImage
from app.services.diagnosis import gemini_provider, openai_provider
from app.services.diagnosis.gemini_provider import GeminiDiagnosisProvider
from app.services.diagnosis.openai_provider import OpenAIDiagnosisProvider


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


def _image_context() -> DiagnosticContext:
    context = _context()
    context.image_attachments = [
        DiagnosticImage(
            evidence_id=7,
            title="Circuit overview",
            mime_type="image/png",
            checksum="a" * 64,
            data=b"test-image-bytes",
        )
    ]
    return context


@pytest.mark.asyncio
async def test_openai_uses_responses_structured_output(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(openai_provider, "get_api_key", lambda provider: "openai-test-secret")
    valid = generate_mock_diagnosis(_context().model_dump())

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/responses"
        assert request.headers["authorization"] == "Bearer openai-test-secret"
        body = json.loads(request.content)
        assert body["store"] is False
        output_format = body["text"]["format"]
        assert output_format["type"] == "json_schema"
        assert output_format["strict"] is True
        assert output_format["schema"]["additionalProperties"] is False
        user_content = body["input"][1]["content"]
        assert user_content[0]["type"] == "input_text"
        assert user_content[1] == {"type": "input_text", "text": "Image evidence #7: Circuit overview"}
        assert user_content[2]["type"] == "input_image"
        assert user_content[2]["image_url"].startswith("data:image/png;base64,")
        assert "openai-test-secret" not in request.content.decode()
        return httpx.Response(
            200, json={"output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(valid)}]}]}, request=request
        )

    result = await OpenAIDiagnosisProvider(transport=httpx.MockTransport(handler)).diagnose(_image_context())
    assert result.summary


@pytest.mark.asyncio
async def test_gemini_uses_generate_content_structured_output(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gemini_provider, "get_api_key", lambda provider: "gemini-test-secret")
    valid = generate_mock_diagnosis(_context().model_dump())

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1beta/models/gemini-3.6-flash:generateContent"
        assert request.headers["x-goog-api-key"] == "gemini-test-secret"
        body = json.loads(request.content)
        config = body["generationConfig"]
        assert config["responseMimeType"] == "application/json"
        assert config["responseJsonSchema"]["additionalProperties"] is False
        parts = body["contents"][0]["parts"]
        assert parts[1] == {"text": "Image evidence #7: Circuit overview"}
        assert parts[2]["inlineData"]["mimeType"] == "image/png"
        assert parts[2]["inlineData"]["data"]
        assert "gemini-test-secret" not in request.content.decode()
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(valid)}]}}]}, request=request)

    result = await GeminiDiagnosisProvider(transport=httpx.MockTransport(handler)).diagnose(_image_context())
    assert result.summary
