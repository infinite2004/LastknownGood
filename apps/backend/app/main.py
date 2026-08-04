"""FastAPI application entrypoint.

Startup: data dirs, logging, migrations/table creation, board profiles, demo
seed. Shutdown: serial connections closed, firmware watchers stopped.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.all_routes import (
    checkpoints_router, diagnosis_router, experiments_router, hardware_router,
    health_router, projects_router, serial_router, settings_router, ws_router,
)
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.paths import ensure_data_dirs
from app.db.session import get_session_factory, init_db

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    data_root = ensure_data_dirs()
    configure_logging(settings.log_level, data_root / "logs")
    init_db()
    from app.services.seed import seed_board_profiles, seed_demo_project

    with get_session_factory()() as db:
        seed_board_profiles(db)
        if settings.seed_demo_project:
            sample = Path(__file__).resolve().parents[3] / "sample-data" / "frozen-eink-display" / "firmware"
            seed_demo_project(db, sample if sample.is_dir() else None)
        db.commit()
    logger.info("LastKnownGood backend ready on %s:%s (data: %s)", settings.host, settings.port, data_root)
    yield
    from app.services.firmware.watcher import get_watch_manager
    from app.services.serial.manager import get_serial_manager

    await get_serial_manager().shutdown()
    get_watch_manager().shutdown()
    logger.info("LastKnownGood backend shut down cleanly.")


def create_app() -> FastAPI:
    app = FastAPI(title="LastKnownGood", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:1420",
            "http://127.0.0.1:1420",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "tauri://localhost",
        ],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    api = "/api/v1"
    for router in (health_router, projects_router, hardware_router, serial_router,
                   diagnosis_router, experiments_router, checkpoints_router, settings_router, ws_router):
        app.include_router(router, prefix=api)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:  # noqa: ANN001
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Something went wrong inside LastKnownGood.",
                     "suggestion": "Check the backend log in the application data directory and retry."},
        )

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(app, host=settings.host, port=settings.port)
