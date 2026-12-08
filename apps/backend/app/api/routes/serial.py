"""API routes, /api/v1. Routers are grouped per concern and mounted in main."""

from __future__ import annotations

import asyncio

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.auth import AUTH_PROTOCOL
from app.core.config import get_settings
from app.core.errors import ApplicationError
from app.db.models.entities import (
    SerialEntry,
    SerialSession,
)
from app.db.session import get_db, get_session_factory
from app.schemas.contracts import (
    SerialConnectionStateOut,
    SerialConnectRequest,
    SerialEntryOut,
    SerialPortInfo,
    SerialSessionOut,
)
from app.services import projects as project_service
from app.services.downloads import prepare_download
from app.services.serial.manager import get_serial_manager, hub
from app.services.serial.pyserial_adapter import SerialConnectionError

serial_router = APIRouter(tags=["serial"])
ws_router = APIRouter()


@serial_router.get("/devices/serial-ports", response_model=list[SerialPortInfo])
def list_serial_ports() -> list[SerialPortInfo]:
    return get_serial_manager().list_ports()


@serial_router.post("/projects/{project_id}/serial/connect", response_model=SerialSessionOut)
async def serial_connect(project_id: int, payload: SerialConnectRequest, db: Session = Depends(get_db, scope="function")) -> SerialSession:
    project = project_service.get_project_or_404(db, project_id)
    try:
        session_id = await get_serial_manager().connect(project_id, payload.port, payload.baud_rate)
    except SerialConnectionError as error:
        raise HTTPException(
            status_code=409,
            detail=error.explanation,
            headers={"X-LKG-Error-Code": error.code, "X-LKG-Suggestion": error.recovery_action},
        ) from error
    try:
        project.active_serial_port = payload.port
        project.baud_rate = payload.baud_rate
        db.add(project)
        db.commit()
        session = db.get(SerialSession, session_id)
        if session is None:
            raise RuntimeError("The connected session could not be read back.")
        return session
    except Exception as error:
        db.rollback()
        await get_serial_manager().disconnect(project_id, reason="metadata_failure")
        raise HTTPException(
            status_code=500, detail="Serial was disconnected because its connection metadata could not be saved. Review storage and retry."
        ) from error


@serial_router.post("/projects/{project_id}/serial/disconnect", status_code=204)
async def serial_disconnect(project_id: int, db: Session = Depends(get_db, scope="function")) -> None:
    project_service.get_project_or_404(db, project_id)
    await get_serial_manager().disconnect(project_id)


@serial_router.get("/projects/{project_id}/serial/status", response_model=SerialConnectionStateOut)
def serial_status(project_id: int, db: Session = Depends(get_db, scope="function")) -> SerialConnectionStateOut:
    project_service.get_project_or_404(db, project_id)
    return get_serial_manager().status(project_id)


@serial_router.post("/projects/{project_id}/serial/reconnect", response_model=SerialConnectionStateOut)
async def serial_reconnect(project_id: int, db: Session = Depends(get_db, scope="function")) -> SerialConnectionStateOut:
    project_service.get_project_or_404(db, project_id)
    try:
        await get_serial_manager().reconnect(project_id)
    except SerialConnectionError as error:
        raise HTTPException(
            status_code=409,
            detail=error.explanation,
            headers={"X-LKG-Error-Code": error.code, "X-LKG-Suggestion": error.recovery_action},
        ) from error
    return get_serial_manager().status(project_id)


@serial_router.get("/projects/{project_id}/serial/sessions", response_model=list[SerialSessionOut])
def list_serial_sessions(project_id: int, db: Session = Depends(get_db, scope="function")) -> list[SerialSession]:
    project_service.get_project_or_404(db, project_id)
    limit = get_settings().serial_max_retained_sessions
    return (
        db.query(SerialSession).filter(SerialSession.project_id == project_id).order_by(SerialSession.started_at.desc()).limit(limit).all()
    )


@serial_router.get("/serial/sessions/{session_id}", response_model=list[SerialEntryOut])
def get_serial_session_entries(
    session_id: int,
    limit: int = Query(default=2000, ge=1, le=10000),
    after_id: int = Query(default=0, ge=0, le=2**63 - 1),
    db: Session = Depends(get_db, scope="function"),
) -> list[SerialEntry]:
    if db.get(SerialSession, session_id) is None:
        raise HTTPException(status_code=404, detail="Serial session not found.")
    return (
        db.query(SerialEntry)
        .filter(SerialEntry.session_id == session_id, SerialEntry.id > after_id)
        .order_by(SerialEntry.id)
        .limit(limit)
        .all()
    )


@serial_router.get("/serial/sessions/{session_id}/export")
def export_serial_session(session_id: int, db: Session = Depends(get_db, scope="function")) -> StreamingResponse:
    if db.get(SerialSession, session_id) is None:
        raise HTTPException(status_code=404, detail="Serial session not found.")
    path = get_serial_manager().export_session(session_id)
    return prepare_download(path, get_settings().data_dir, media_type="text/plain")


@ws_router.websocket("/ws/projects/{project_id}/serial")
async def serial_ws(websocket: WebSocket, project_id: int) -> None:
    # Authentication/origin checks run in LaunchAuthMiddleware before this handler.
    with get_session_factory()() as db:
        try:
            project_service.get_project_or_404(db, project_id)
        except ApplicationError:
            await websocket.close(code=4404, reason="Project not found or archived")
            return
    try:
        queue = hub.subscribe(project_id)
    except ValueError:
        await websocket.close(code=4429, reason="Serial subscriber limit reached")
        return
    try:
        await websocket.accept(subprotocol=AUTH_PROTOCOL)
        state = get_serial_manager().status(project_id)
        await websocket.send_json({"type": "serial_status", "connected": state.state == "connected", **state.model_dump(mode="json")})

        async def send_messages() -> None:
            while True:
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    message = {"type": "serial_heartbeat", "websocket_messages_dropped": hub.dropped.get(project_id, 0)}
                await websocket.send_json(message)

        async def watch_disconnect() -> None:
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    return

        sender = asyncio.create_task(send_messages())
        receiver = asyncio.create_task(watch_disconnect())
        tasks = {sender, receiver}
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            with anyio.CancelScope(shield=True):
                await asyncio.gather(*tasks, return_exceptions=True)
    except (WebSocketDisconnect, RuntimeError, asyncio.CancelledError):
        pass
    finally:
        hub.unsubscribe(project_id, queue)
