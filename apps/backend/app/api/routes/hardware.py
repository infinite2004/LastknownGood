"""API routes, /api/v1. Routers are grouped per concern and mounted in main."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.models.entities import (
    Component,
    PinAssignment,
)
from app.db.session import get_db
from app.schemas.contracts import (
    ComponentCreate,
    ComponentOut,
    ComponentUpdate,
    PinCreate,
    PinOut,
    PinUpdate,
)
from app.services import projects as project_service
from app.services.timeline import record_event

hardware_router = APIRouter(tags=["hardware"])


def _validate_pin_component(db: Session, project_id: int, component_id: int | None) -> None:
    if component_id is not None:
        component = db.get(Component, component_id)
        if component is None or component.project_id != project_id:
            raise HTTPException(status_code=422, detail="Choose a component in this project.")


@hardware_router.get("/projects/{project_id}/components", response_model=list[ComponentOut])
def list_components(project_id: int, db: Session = Depends(get_db, scope="function")) -> list[Component]:
    project_service.get_project_or_404(db, project_id)
    return db.query(Component).filter(Component.project_id == project_id).all()


@hardware_router.post("/projects/{project_id}/components", response_model=ComponentOut, status_code=201)
def create_component(project_id: int, payload: ComponentCreate, db: Session = Depends(get_db, scope="function")) -> Component:
    project = project_service.get_project_or_404(db, project_id)
    project_service.require_expected_revision(project, payload.expected_revision)
    project_service.revise_project(db, project, "Component added")
    component = Component(project_id=project_id, **payload.model_dump(exclude={"expected_revision"}))
    db.add(component)
    db.flush()
    record_event(
        db,
        project_id,
        "component_changed",
        f"Component added: {payload.type} {payload.model or ''}".strip(),
        related_entity_type="component",
        related_entity_id=component.id,
    )
    return component


@hardware_router.patch("/components/{component_id}", response_model=ComponentOut)
def update_component(component_id: int, payload: ComponentUpdate, db: Session = Depends(get_db, scope="function")) -> Component:
    component = db.get(Component, component_id)
    if component is None:
        raise HTTPException(status_code=404, detail="Component not found.")
    data = payload.model_dump(exclude_unset=True)
    if any(data.get(field, "present") is None for field in ("type", "quantity")):
        raise HTTPException(status_code=422, detail="Component type and quantity cannot be empty.")
    project_service.revise_project(db, project_service.get_project_or_404(db, component.project_id), "Component updated")
    for field, value in data.items():
        setattr(component, field, value)
    record_event(db, component.project_id, "component_changed", f"Component updated: {component.type} {component.model or ''}".strip())
    return component


@hardware_router.delete("/components/{component_id}", status_code=204)
def delete_component(component_id: int, db: Session = Depends(get_db, scope="function")) -> None:
    component = db.get(Component, component_id)
    if component is None:
        raise HTTPException(status_code=404, detail="Component not found.")
    record_event(db, component.project_id, "component_changed", f"Component removed: {component.type} {component.model or ''}".strip())
    project_service.revise_project(db, project_service.get_project_or_404(db, component.project_id), "Component removed")
    db.delete(component)


@hardware_router.get("/projects/{project_id}/pins", response_model=list[PinOut])
def list_pins(project_id: int, db: Session = Depends(get_db, scope="function")) -> list[PinAssignment]:
    project_service.get_project_or_404(db, project_id)
    return db.query(PinAssignment).filter(PinAssignment.project_id == project_id).all()


@hardware_router.post("/projects/{project_id}/pins", response_model=PinOut, status_code=201)
def create_pin(project_id: int, payload: PinCreate, db: Session = Depends(get_db, scope="function")) -> PinAssignment:
    project = project_service.get_project_or_404(db, project_id)
    project_service.require_expected_revision(project, payload.expected_revision)
    _validate_pin_component(db, project_id, payload.component_id)
    if db.query(PinAssignment).filter_by(project_id=project_id, signal_name=payload.signal_name).first():
        raise HTTPException(status_code=409, detail="That signal already has a pin assignment.")
    project_service.revise_project(db, project, "Pin assigned")
    pin = PinAssignment(project_id=project_id, **payload.model_dump(exclude={"expected_revision"}))
    db.add(pin)
    db.flush()
    record_event(
        db,
        project_id,
        "pin_changed",
        f"Pin assigned: {payload.signal_name} -> {payload.board_pin}",
        related_entity_type="pin",
        related_entity_id=pin.id,
    )
    return pin


@hardware_router.patch("/pins/{pin_id}", response_model=PinOut)
def update_pin(pin_id: int, payload: PinUpdate, db: Session = Depends(get_db, scope="function")) -> PinAssignment:
    pin = db.get(PinAssignment, pin_id)
    if pin is None:
        raise HTTPException(status_code=404, detail="Pin assignment not found.")
    data = payload.model_dump(exclude_unset=True)
    if any(data.get(field, "present") is None for field in ("signal_name", "board_pin", "verified")):
        raise HTTPException(status_code=422, detail="Signal, board pin and verification cannot be empty.")
    if "component_id" in data:
        _validate_pin_component(db, pin.project_id, payload.component_id)
    if (
        payload.signal_name
        and db.query(PinAssignment)
        .filter(PinAssignment.project_id == pin.project_id, PinAssignment.signal_name == payload.signal_name, PinAssignment.id != pin.id)
        .first()
    ):
        raise HTTPException(status_code=409, detail="That signal already has a pin assignment.")
    project_service.revise_project(db, project_service.get_project_or_404(db, pin.project_id), "Pin assignment updated")
    before = pin.board_pin
    for field, value in data.items():
        setattr(pin, field, value)
    if payload.board_pin and payload.board_pin != before:
        record_event(db, pin.project_id, "pin_changed", f"Pin changed: {pin.signal_name} {before} -> {pin.board_pin}")
    return pin


@hardware_router.delete("/pins/{pin_id}", status_code=204)
def delete_pin(pin_id: int, db: Session = Depends(get_db, scope="function")) -> None:
    pin = db.get(PinAssignment, pin_id)
    if pin is None:
        raise HTTPException(status_code=404, detail="Pin assignment not found.")
    record_event(db, pin.project_id, "pin_changed", f"Pin removed: {pin.signal_name}")
    project_service.revise_project(db, project_service.get_project_or_404(db, pin.project_id), "Pin removed")
    db.delete(pin)
