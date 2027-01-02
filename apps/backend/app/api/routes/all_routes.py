"""Stable router import facade. Feature implementations live in sibling modules."""

from app.api.routes.assistant import assistant_router as assistant_router
from app.api.routes.checkpoints import checkpoints_router as checkpoints_router
from app.api.routes.diagnosis import diagnosis_router as diagnosis_router
from app.api.routes.experiments import experiments_router as experiments_router
from app.api.routes.hardware import hardware_router as hardware_router
from app.api.routes.health import health_router as health_router
from app.api.routes.projects import projects_router as projects_router
from app.api.routes.serial import serial_router as serial_router
from app.api.routes.serial import ws_router as ws_router
from app.api.routes.settings import settings_router as settings_router
