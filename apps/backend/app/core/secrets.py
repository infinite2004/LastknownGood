"""API-key handling. Keys live in the OS keychain (via `keyring`) when
available, else the LKG_ANTHROPIC_API_KEY / ANTHROPIC_API_KEY environment
variable. They are never written to the database, settings files, or logs,
and never returned by any API route.
"""

from __future__ import annotations

import logging
import os
from types import ModuleType

logger = logging.getLogger(__name__)
_SERVICE = "last-known-good"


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
    return os.environ.get("LKG_ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")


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


def delete_api_key(provider: str) -> None:
    """Remove the stored key. A missing entry is success, not an error.

    The exception is logged without its message: keyring backends have been
    known to echo the secret value back in error text.
    """
    ring = _keyring()
    if ring is None:
        return
    try:
        ring.delete_password(_SERVICE, provider)
    except Exception as error:
        logger.info("No stored %s key to delete (%s).", provider, type(error).__name__)


def api_key_status(provider: str = "anthropic") -> dict[str, bool | str]:
    return {
        "provider": provider,
        "configured": get_api_key(provider) is not None,
        "keychain_available": _keyring() is not None,
    }
