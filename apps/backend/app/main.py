"""FastAPI application entrypoint.

Startup and shutdown are delegated to one lifecycle owner so readiness cannot
race migrations, watcher restoration, or duplicate-instance detection.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.all_routes import (
    assistant_router,
    checkpoints_router,
    diagnosis_router,
    experiments_router,
    hardware_router,
    health_router,
    projects_router,
    serial_router,
    settings_router,
    ws_router,
)
from app.api.routes.capture import capture_router
from app.core.auth import ALLOWED_ORIGINS, LaunchAuthenticator, LaunchAuthMiddleware
from app.core.bootstrap import ApplicationContext, bootstrap_application, shutdown_application
from app.core.config import get_settings
from app.core.errors import ApplicationError
from app.services.capture_inbox import watcher as capture_watcher
from app.services.jobs import shutdown_job_manager, start_job_manager

logger = logging.getLogger(__name__)


def _process_is_alive(pid: int) -> bool:
    """Return whether a desktop owner/supervisor process still exists."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


async def _monitor_desktop_processes(
    owner_pids: set[int],
    poll_seconds: float = 1.0,
    termination_grace_seconds: float = 2.0,
) -> None:
    """Stop the backend if either its bootloader or desktop owner exits.

    PyInstaller's one-file launcher creates a supervising process. Killing only
    that process used to leave the extracted Python child alive with the data
    directory locked, so the next desktop launch could never finish startup.
    """
    while True:
        await asyncio.sleep(poll_seconds)
        missing = next((pid for pid in owner_pids if not _process_is_alive(pid)), None)
        if missing is not None:
            logger.warning("Desktop owner process %s exited; stopping the local backend.", missing)
            os.kill(os.getpid(), signal.SIGTERM)
            # Uvicorn normally cancels this task during graceful shutdown. If a
            # frozen runtime fails to process SIGTERM, do not leave an orphan
            # holding SQLite files and the single-instance lock indefinitely.
            await asyncio.sleep(termination_grace_seconds)
            logger.error("Graceful backend shutdown timed out; forcing process exit.")
            os._exit(0)
            return


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    context: ApplicationContext = bootstrap_application()
    app.state.application_context = context
    await start_job_manager(context.session_factory, context.settings)
    with capture_watcher.guard:
        capture_watcher.seen.clear()
        capture_watcher.attempted.clear()
        capture_watcher.error = None
        capture_watcher.path = None
    capture_watcher.task = asyncio.create_task(capture_watcher.run(), name="capture-inbox-watcher")
    owner_monitor: asyncio.Task[None] | None = None
    if context.settings.parent_pid is not None:
        owner_pids = {context.settings.parent_pid, os.getppid()}
        owner_monitor = asyncio.create_task(
            _monitor_desktop_processes(owner_pids),
            name="desktop-owner-monitor",
        )
    try:
        yield
    finally:
        if owner_monitor is not None:
            owner_monitor.cancel()
            with suppress(asyncio.CancelledError):
                await owner_monitor
        if capture_watcher.task is not None:
            capture_watcher.task.cancel()
            with suppress(asyncio.CancelledError):
                await capture_watcher.task
            capture_watcher.task = None
        await shutdown_job_manager()
        await shutdown_application(context)
        app.state.launch_authenticator.clear()


def create_app() -> FastAPI:
    settings = get_settings()
    if settings.launch_token is None:
        raise RuntimeError("A per-launch authentication token is required to create the application.")
    authenticator = LaunchAuthenticator(settings.launch_token.get_secret_value())
    app = FastAPI(title="LastKnownGood", version=settings.app_version, lifespan=lifespan)
    app.state.launch_authenticator = authenticator
    app.add_middleware(LaunchAuthMiddleware, authenticator=authenticator, allowed_origins=ALLOWED_ORIGINS)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(ALLOWED_ORIGINS),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    api = "/api/v1"
    for router in (
        health_router,
        capture_router,
        projects_router,
        assistant_router,
        hardware_router,
        serial_router,
        diagnosis_router,
        experiments_router,
        checkpoints_router,
        settings_router,
        ws_router,
    ):
        app.include_router(router, prefix=api)

    @app.exception_handler(ApplicationError)
    async def application_error(request: Request, exc: ApplicationError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Something went wrong inside LastKnownGood.",
                "suggestion": "Check the backend log in the application data directory and retry.",
            },
        )

    schema = app.openapi()
    schema.setdefault("components", {}).setdefault("securitySchemes", {})["LaunchBearer"] = {
        "type": "http",
        "scheme": "bearer",
        "description": "Per-launch local token; never a phone/wearable credential.",
    }
    schema["security"] = [{"LaunchBearer": []}]
    schema["paths"]["/api/v1/health"]["get"]["security"] = []
    return app


if __name__ == "__main__" and "--recovery-action" in sys.argv:
    from app.recovery_cli import recovery_main

    raise SystemExit(recovery_main(sys.argv[1:]))

app = create_app()

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(app, host=settings.host, port=settings.port)
