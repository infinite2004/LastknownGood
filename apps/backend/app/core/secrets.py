"""API-key handling. Keys live in the OS keychain (via `keyring`) when
available, else a provider-specific environment variable. They are never
written to the database, settings files, or logs,
and never returned by any API route.
"""

from __future__ import annotations

import logging
import os
from types import ModuleType

logger = logging.getLogger(__name__)
_SERVICE = "last-known-good"
_ENVIRONMENT_KEYS = {
    "anthropic": ("LKG_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"),
    "openai": ("LKG_OPENAI_API_KEY", "OPENAI_API_KEY"),
    "gemini": ("LKG_GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY"),
}


def _keyring() -> ModuleType | None:
    """The `keyring` module, or None when no backend can be imported."""
    try:
        import keyring

        return keyring
    except Exception:
        return None


def get_api_key(provider: str = "anthropic") -> str | None:
    ring = _keyring()
    if ring is not None:
        try:
            value: str | None = ring.get_password(_SERVICE, provider)
            if value:
                return value
        except Exception:
            logger.warning("OS keychain unavailable; falling back to environment variable.")
    return next((os.environ[name] for name in _ENVIRONMENT_KEYS.get(provider, ()) if os.environ.get(name)), None)


def set_api_key(provider: str, value: str) -> bool:
    """Store in the OS keychain. Returns False (and stores nothing) if no
    keychain is available — we never fall back to plaintext storage."""
    ring = _keyring()
    if ring is None:
        return False
    try:
        ring.set_password(_SERVICE, provider, value)
        return True
    except Exception:
        return False


def delete_api_key(provider: str) -> bool:
    """Confirm absence of a stored key without reporting secret-bearing errors."""
    ring = _keyring()
    if ring is None:
        return False
    try:
        if ring.get_password(_SERVICE, provider):
            ring.delete_password(_SERVICE, provider)
        return not bool(ring.get_password(_SERVICE, provider))
    except Exception as error:
        logger.info("Could not verify removal of %s key (%s).", provider, type(error).__name__)
        return False


def api_key_status(provider: str = "anthropic") -> dict[str, bool | str | None]:
    ring = _keyring()
    keychain_configured = False
    if ring is not None:
        try:
            keychain_configured = bool(ring.get_password(_SERVICE, provider))
        except Exception:
            logger.warning("OS keychain unavailable while checking %s key status.", provider)
    environment_configured = any(os.environ.get(name) for name in _ENVIRONMENT_KEYS.get(provider, ()))
    return {
        "provider": provider,
        "configured": keychain_configured or environment_configured,
        "keychain_available": ring is not None,
        "source": "keychain" if keychain_configured else "env" if environment_configured else None,
    }
