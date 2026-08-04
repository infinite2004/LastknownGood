"""FastAPI application entrypoint.

Startup and shutdown are delegated to one lifecycle owner so readiness cannot
race migrations, watcher restoration, or duplicate-instance detection.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.all_routes import (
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
from app.core.auth import ALLOWED_ORIGINS, LaunchAuthenticator, LaunchAuthMiddleware
from app.core.bootstrap import ApplicationContext, bootstrap_application, shutdown_application
from app.core.config import get_settings
from app.services.jobs import shutdown_job_manager, start_job_manager

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    context: ApplicationContext = bootstrap_application()
    app.state.application_context = context
    await start_job_manager(context.session_factory, context.settings)
    try:
        yield
    finally:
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
        projects_router,
        hardware_router,
        serial_router,
        diagnosis_router,
        experiments_router,
        checkpoints_router,
        settings_router,
        ws_router,
    ):
        app.include_router(router, prefix=api)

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

    return app


if __name__ == "__main__" and "--recovery-action" in sys.argv:
    from app.recovery_cli import recovery_main

    raise SystemExit(recovery_main(sys.argv[1:]))

app = create_app()

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(app, host=settings.host, port=settings.port)
