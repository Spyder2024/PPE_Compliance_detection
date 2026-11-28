"""FastAPI Safety API: REST + WebSocket endpoints (/events, /health, /metrics, /evidence)."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from .alerts import TelegramAlertDispatcher
from .audit_worker import generate_shift_audit
from .database import get_metrics, init_db, insert_event, list_events
from .models import EventCreate, EventResponse

EVIDENCE_DIR = Path(os.environ.get("EVIDENCE_DIR", "/app/storage/evidence"))
dispatcher = TelegramAlertDispatcher()
ws_clients: set[WebSocket] = set()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Manufacturing Lab PPE Safety API", version="1.0.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> dict[str, Any]:
    return get_metrics()


@app.get("/events", response_model=list[EventResponse])
def get_events(limit: int = 100, camera_id: str | None = None) -> list[dict[str, Any]]:
    return list_events(limit=limit, camera_id=camera_id)


@app.post("/events", response_model=EventResponse)
async def create_event(event: EventCreate, background_tasks: BackgroundTasks) -> dict[str, Any]:
    payload = event.model_dump()
    event_id = insert_event(payload)
    record = {"id": event_id, **payload}

    background_tasks.add_task(dispatcher.send_violation_alert, record)

    dead: list[WebSocket] = []
    for ws in ws_clients:
        try:
            await ws.send_json(record)
        except Exception:
            dead.append(ws)
    for ws in dead:
        ws_clients.discard(ws)

    return record


@app.get("/evidence/{filename}")
def get_evidence_snapshot(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    target = EVIDENCE_DIR / safe_name
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return FileResponse(target, media_type="image/jpeg")


@app.post("/audit/shift")
async def trigger_shift_audit(window_hours: int = 8) -> dict[str, str]:
    summary = await generate_shift_audit(window_hours=window_hours)
    return {"summary": summary}


@app.websocket("/ws/events")
async def websocket_events(ws: WebSocket) -> None:
    await ws.accept()
    ws_clients.add(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_clients.discard(ws)
