"""API routes, /api/v1. Routers are grouped per concern and mounted in main."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.core.secrets import api_key_status, delete_api_key, set_api_key
from app.schemas.contracts import (
    DiagnosisModeUpdate,
    ProviderHealthOut,
    ProviderKeyUpdate,
)
from app.services.diagnosis.service import get_provider
from app.services.preferences import diagnosis_mode, set_diagnosis_mode

settings_router = APIRouter(prefix="/settings", tags=["settings"])


@settings_router.get("/ai")
def ai_settings() -> dict[str, Any]:
    settings = get_settings()
    mode = diagnosis_mode(settings)
    provider = settings.ai_provider
    key = (
        api_key_status(provider)
        if provider != "mock"
        else {"provider": "mock", "configured": False, "keychain_available": False, "source": None}
    )
    return {
        "mode": mode,
        "provider": provider,
        "model": settings.active_ai_model,
        "health": "ready" if provider == "mock" or key["configured"] else "configuration_required",
        "api_key": key,
    }


@settings_router.put("/ai/mode", status_code=204)
def update_ai_mode(payload: DiagnosisModeUpdate) -> None:
    set_diagnosis_mode(get_settings(), payload.mode)


@settings_router.post("/ai/health", response_model=ProviderHealthOut)
async def check_ai_health(expected_provider: Literal["mock", "anthropic", "openai", "gemini"] | None = None) -> ProviderHealthOut:
    provider = get_provider()
    if expected_provider is not None and provider.name != expected_provider:
        raise HTTPException(status_code=409, detail="Provider changed. Refresh settings before checking connectivity.")
    health = await provider.health()
    return ProviderHealthOut(**health.__dict__)


@settings_router.put("/ai/key", status_code=204)
def store_api_key(payload: ProviderKeyUpdate) -> None:
    provider = payload.provider
    if provider != get_settings().ai_provider:
        raise HTTPException(status_code=409, detail="Provider changed. Refresh settings before saving a key.")
    value = payload.api_key.get_secret_value()
    if not value or len(value) < 8:
        raise HTTPException(status_code=422, detail="Provide a non-empty API key.")
    if not set_api_key(provider, value):
        variable = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY"}[provider]
        raise HTTPException(
            status_code=501,
            detail=(
                "No OS keychain is available, and LastKnownGood never stores keys in plaintext. "
                f"Set the {variable} environment variable instead."
            ),
        )


@settings_router.delete("/ai/key/{provider}", status_code=204)
def remove_api_key(provider: Literal["anthropic", "openai", "gemini"]) -> None:
    if provider != get_settings().ai_provider:
        raise HTTPException(status_code=409, detail="Provider changed. Refresh settings before removing a key.")
    if api_key_status(provider)["source"] == "env":
        raise HTTPException(status_code=409, detail="Environment keys must be removed outside LastKnownGood.")
    if not delete_api_key(provider):
        raise HTTPException(status_code=503, detail="OS keychain removal could not be verified. Refresh settings.")


@settings_router.get("/runtime-identity")
def runtime_identity() -> dict[str, object]:
    import os

    from app.core.build_info import build_info
    from app.db.migrations import database_path

    settings = get_settings()
    return {
        "data_directory": str(settings.data_dir),
        "database_path": str(database_path(settings)),
        "provider": settings.ai_provider,
        "pid": os.getpid(),
        "native_test_mode": settings.native_test_mode,
        "build": build_info(),
    }
