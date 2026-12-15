"""API routes, /api/v1. Routers are grouped per concern and mounted in main."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.models.entities import (
    Experiment,
)
from app.db.session import get_db
from app.schemas.contracts import (
    ExperimentCompleteRequest,
    ExperimentOut,
    ExperimentStartRequest,
)
from app.services import experiments as experiment_service
from app.services import projects as project_service
from app.services.diagnosis.service import serialize_experiment

experiments_router = APIRouter(tags=["experiments"])


@experiments_router.get("/projects/{project_id}/experiments", response_model=list[ExperimentOut])
def list_experiments(project_id: int, db: Session = Depends(get_db, scope="function")) -> list[ExperimentOut]:
    project_service.get_project_or_404(db, project_id)
    rows = db.query(Experiment).filter(Experiment.project_id == project_id).order_by(Experiment.created_at.desc()).all()
    return [serialize_experiment(row) for row in rows]


@experiments_router.get("/experiments/{experiment_id}", response_model=ExperimentOut)
def get_experiment(experiment_id: int, db: Session = Depends(get_db, scope="function")) -> ExperimentOut:
    experiment = db.get(Experiment, experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail="Experiment not found.")
    return serialize_experiment(experiment)


@experiments_router.post("/experiments/{experiment_id}/start", response_model=ExperimentOut)
def start_experiment(
    experiment_id: int, payload: ExperimentStartRequest | None = Body(default=None), db: Session = Depends(get_db, scope="function")
) -> ExperimentOut:
    experiment = experiment_service.start_experiment(db, experiment_id, confirm_caution=bool(payload and payload.confirm_caution))
    return serialize_experiment(experiment)


@experiments_router.post("/experiments/{experiment_id}/complete", response_model=ExperimentOut)
def complete_experiment(
    experiment_id: int, payload: ExperimentCompleteRequest, db: Session = Depends(get_db, scope="function")
) -> ExperimentOut:
    experiment = experiment_service.complete_experiment(db, experiment_id, payload)
    return serialize_experiment(experiment)


@experiments_router.post("/experiments/{experiment_id}/cancel", response_model=ExperimentOut)
def cancel_experiment(experiment_id: int, db: Session = Depends(get_db, scope="function")) -> ExperimentOut:
    experiment = experiment_service.cancel_experiment(db, experiment_id)
    return serialize_experiment(experiment)
