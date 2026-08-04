"""Mock provider — wraps the deterministic domain generator. No network, no key."""
from __future__ import annotations

from app.domain.mock_diagnosis import generate_mock_diagnosis
from app.schemas.contracts import DiagnosticContext, DiagnosisResponse


class MockDiagnosisProvider:
    name = "mock"
    model = "mock-diagnosis-1"

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
        payload = generate_mock_diagnosis(diagnostic_context.model_dump())
        return DiagnosisResponse.model_validate(payload)
