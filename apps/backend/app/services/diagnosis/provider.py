"""DiagnosisProvider protocol — every AI backend implements this."""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas.contracts import DiagnosticContext, DiagnosisResponse


class DiagnosisProviderError(RuntimeError):
    """Raised for timeouts, invalid JSON, schema violations, or missing keys."""


@runtime_checkable
class DiagnosisProvider(Protocol):
    name: str
    model: str

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse: ...
