# Phase 3 — Secure Local Application Boundary

Status: implemented and verified  
Completed: 2026-08-04

## Goal

Keep the local sidecar private to the launched LastKnownGood desktop instance. Loopback binding is enforced, but loopback alone is not treated as authentication.

## Architecture

At each packaged launch, the Tauri process obtains 32 random bytes from the operating system and hex-encodes them into a 256-bit token. The token follows this memory-only path:

```text
Tauri CSPRNG
   ├── child-only LKG_LAUNCH_TOKEN environment → FastAPI authenticator
   └── initialization script → window.__LKG_LAUNCH_TOKEN__ → React client
```

It is not passed on the command line, written to local/session storage, included in URLs, placed in application settings, or written to the database. Tauri clears its working `String` after constructing the child environment and webview initialization state. FastAPI clears its mutable authenticator reference and settings reference during shutdown.

Protected HTTP requests use `Authorization: Bearer <launch token>`. Browser WebSocket APIs cannot set an Authorization header, so the serial connection offers two WebSocket subprotocol values: the fixed `lkg-auth` marker and the token. The backend validates both before accepting the connection and selects only the fixed marker as the negotiated subprotocol. The token therefore never appears in a query string or access-log URL.

The only unauthenticated API operation is `GET`/`HEAD /api/v1/health`, whose response is intentionally limited to:

```json
{"status":"ok","app":"last-known-good","ready":true}
```

The backend rejects browser requests and WebSocket connections carrying an origin outside the explicit Tauri and loopback-development allowlist. It continues to bind only to `127.0.0.1`. The desktop CSP permits network connections only to the webview itself and loopback HTTP/WebSocket endpoints.

## Files implemented

- `apps/backend/app/core/auth.py`: constant-time token validation, HTTP/WebSocket middleware, allowed origins, stable rejection codes, and clearable token reference.
- `apps/backend/app/core/config.py`: generated or environment-provided secret launch token with minimum entropy-length validation.
- `apps/backend/app/main.py`: installs authentication and origin middleware and clears token state on shutdown.
- `apps/backend/app/api/routes/all_routes.py`: minimal health representation and authenticated WebSocket subprotocol negotiation.
- `apps/backend/tests/conftest.py`: all normal integration requests now use the real authenticated boundary.
- `apps/backend/tests/test_auth_boundary.py`: Phase 3 HTTP, WebSocket, origin, logging, and persistence acceptance tests.
- `apps/backend/tests/test_serial.py`: authenticated serial WebSocket integration path.
- `apps/desktop/src/api/client.ts`: token-aware HTTP, form, download, and WebSocket helpers.
- `apps/desktop/src/api/serialStream.ts`: authenticated WebSocket handshake.
- `apps/desktop/src/screens/Checkpoints.tsx`: authenticated report/archive downloads instead of unauthenticated links.
- `apps/desktop/src/api/__tests__/client.test.ts`: frontend header/subprotocol and non-persistence checks.
- `apps/desktop/src-tauri/src/main.rs`: OS-random token generation, child environment transfer, webview-memory injection, and unit test.
- `apps/desktop/src-tauri/Cargo.toml`: direct `getrandom` and `hex` dependencies.
- `scripts/dev.sh`: one generated token shared by the development backend and Vite process.

## Automated and live verification

```text
Backend focused security/API/serial tests: 20 passed
Backend complete suite: 108 passed
Python Ruff: passed
Python mypy: passed (74 source files)
Frontend TypeScript and ESLint: passed
Frontend tests: 21 passed
Frontend production build: passed
Rust fmt/check/clippy: passed
Rust tests: 1 passed
```

A temporary loopback Uvicorn process was also probed at the process boundary:

```text
GET /api/v1/health without a token       → 200
GET /api/v1/boards without a token       → 401
GET /api/v1/boards with the launch token → 200
```

The process then completed the normal graceful-shutdown path.

## Phase 3 completion checklist

- [x] Tauri generates a cryptographically random 256-bit token per launch.
- [x] Token reaches the sidecar through a child-process environment value, not command-line arguments.
- [x] Token reaches React through webview memory, not persistent browser storage.
- [x] Protected HTTP requests require a valid Bearer token.
- [x] File downloads use the authenticated client.
- [x] Protected WebSocket handshakes require the launch token.
- [x] Missing and invalid HTTP tokens are rejected.
- [x] Missing and invalid WebSocket tokens are rejected.
- [x] Allowed origins work and disallowed origins are rejected.
- [x] Health remains unauthenticated and exposes minimal readiness only.
- [x] Launch token is scrubbed if it reaches a log message.
- [x] Launch token is absent from persisted application files in the acceptance test.
- [x] Token references are cleared during shutdown.
- [x] Backend host validation permits only `127.0.0.1`.
- [x] CSP remains restricted to self and loopback connections.

## Next required phase

Phase 4 must turn startup status and recovery services into a Tauri-owned startup/failure experience, add native directory selection and recovery actions, harden child cleanup/readiness behavior, and document—not overclaim—the clean-machine validation checklist.

