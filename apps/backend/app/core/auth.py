"""Per-launch HTTP/WebSocket authentication and origin enforcement."""

from __future__ import annotations

import hmac
import threading
from collections.abc import Iterable

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

AUTH_PROTOCOL = "lkg-auth"
ALLOWED_ORIGINS = frozenset(
    {
        "http://localhost:1420",
        "http://127.0.0.1:1420",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "tauri://localhost",
        "http://tauri.localhost",
        "https://tauri.localhost",
    }
)


class LaunchAuthenticator:
    """Mutable in-memory token reference that can be cleared at shutdown."""

    def __init__(self, token: str) -> None:
        self._lock = threading.Lock()
        self._token: str | None = token

    def accepts(self, candidate: str) -> bool:
        with self._lock:
            expected = self._token
        return expected is not None and hmac.compare_digest(candidate, expected)

    def clear(self) -> None:
        with self._lock:
            self._token = None


def _headers(scope: Scope) -> dict[bytes, bytes]:
    return {key.lower(): value for key, value in scope.get("headers", [])}


def _bearer_candidate(headers: dict[bytes, bytes]) -> str:
    authorization = headers.get(b"authorization", b"").decode("latin-1")
    scheme, separator, value = authorization.partition(" ")
    return value if separator and scheme.lower() == "bearer" else ""


def _websocket_candidate(headers: dict[bytes, bytes]) -> str:
    protocols = [item.strip() for item in headers.get(b"sec-websocket-protocol", b"").decode("latin-1").split(",")]
    if AUTH_PROTOCOL not in protocols:
        return ""
    return next((protocol for protocol in protocols if protocol != AUTH_PROTOCOL), "")


class LaunchAuthMiddleware:
    def __init__(self, app: ASGIApp, authenticator: LaunchAuthenticator, allowed_origins: Iterable[str]) -> None:
        self.app = app
        self.authenticator = authenticator
        self.allowed_origins = frozenset(allowed_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        scope_type = scope["type"]
        if scope_type not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return

        headers = _headers(scope)
        origin = headers.get(b"origin")
        if origin is not None and origin.decode("latin-1") not in self.allowed_origins:
            await self._reject(scope, receive, send, origin=True)
            return

        if scope_type == "http":
            is_health = scope.get("path") == "/api/v1/health" and scope.get("method") in {"GET", "HEAD"}
            is_preflight = scope.get("method") == "OPTIONS"
            if is_health or is_preflight or self.authenticator.accepts(_bearer_candidate(headers)):
                await self.app(scope, receive, send)
                return
        elif self.authenticator.accepts(_websocket_candidate(headers)):
            await self.app(scope, receive, send)
            return

        await self._reject(scope, receive, send, origin=False)

    @staticmethod
    async def _reject(scope: Scope, receive: Receive, send: Send, *, origin: bool) -> None:
        if scope["type"] == "websocket":
            await send(
                {
                    "type": "websocket.close",
                    "code": 4403 if origin else 4401,
                    "reason": "Origin rejected" if origin else "Unauthorized",
                }
            )
            return
        response = JSONResponse(
            status_code=403 if origin else 401,
            content={
                "detail": "Request origin is not allowed." if origin else "A valid per-launch token is required.",
                "code": "origin_not_allowed" if origin else "unauthorized",
            },
            headers={} if origin else {"WWW-Authenticate": "Bearer"},
        )
        await response(scope, receive, send)
