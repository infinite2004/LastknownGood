"""Mock provider — wraps the deterministic domain generator. No network, no key."""

from __future__ import annotations

from app.domain.mock_diagnosis import generate_mock_diagnosis
from app.schemas.contracts import DiagnosisResponse, DiagnosticContext
from app.services.diagnosis.provider import ProviderHealth


class MockDiagnosisProvider:
    name = "mock"
    model = "mock-diagnosis-1"

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
        payload = generate_mock_diagnosis(diagnostic_context.model_dump())
        return DiagnosisResponse.model_validate(payload)

    async def health(self) -> ProviderHealth:
        return ProviderHealth("ready", "offline_ready", "Deterministic offline diagnosis is ready.", self.name, self.model)
