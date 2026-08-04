"""DiagnosisProvider protocol — every AI backend implements this."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from app.schemas.contracts import DiagnosisResponse, DiagnosticContext


class DiagnosisProviderError(RuntimeError):
    """Raised for timeouts, invalid JSON, schema violations, or missing keys."""

    def __init__(self, message: str, *, code: str = "provider_error", retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class ProviderHealth:
    status: str
    code: str
    message: str
    provider: str
    model: str


@runtime_checkable
class DiagnosisProvider(Protocol):
    name: str
    model: str

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse: ...

    async def health(self) -> ProviderHealth: ...
