"""Production FastAPI Safety API: SQLite WAL, Deduplicated Alerts, Triage, Evidence & Metrics."""

from __future__ import annotations

import csv
import io
import logging
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import yaml
from fastapi import (
    BackgroundTasks,
    FastAPI,
    HTTPException,
    Query,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, StreamingResponse

from .alerts import CooldownDeduplicator, TelegramAlertDispatcher, get_evidence_dir
from .audit_worker import generate_shift_audit
from .database import (
    get_db_path,
    get_journal_mode,
    get_stats,
    get_total_events_count,
    init_db,
    insert_event,
    list_events,
    update_event_triage,
)
from .models import (
    EventCreate,
    EventResponse,
    EventStatus,
    EventTriageUpdate,
    HealthResponse,
    MetricsResponse,
    ShiftAuditReport,
    WorkerTelemetryUpdate,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("safety_api")

DEPLOYMENT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CAMERAS_CONFIG = DEPLOYMENT_ROOT / "configs" / "cameras.yaml"

event_deduplicator = CooldownDeduplicator()
alert_dispatcher = TelegramAlertDispatcher()
ws_clients: set[WebSocket] = set()
loaded_cameras: list[dict[str, Any]] = []
worker_telemetry: dict[str, Any] = {
    "fps": 0.0,
    "inference_latency_ms": 0.0,
    "dropped_frames": 0,
    "active_streams": 0,
}


def _load_cameras_config() -> list[dict[str, Any]]:
    cfg_path = Path(os.environ.get("CAMERAS_CONFIG", str(DEFAULT_CAMERAS_CONFIG)))
    if not cfg_path.is_file():
        logger.warning("Cameras config not found at %s", cfg_path)
        return []
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    cameras = data.get("cameras", [])
    return cameras if isinstance(cameras, list) else []


def _check_dir_writable(directory: Path) -> bool:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".health_", delete=True):
            pass
        return True
    except OSError:
        return False


def _read_gpu_vram_safe() -> tuple[float | None, float | None, str]:
    """Optional NVML-only VRAM query (never initializes CUDA runtime)."""
    try:
        import pynvml

        pynvml.nvmlInit()
        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        info = pynvml.nvmlDeviceGetMemoryInfo(handle)
        used_mb = round(float(info.used) / (1024 * 1024), 1)
        total_mb = round(float(info.total) / (1024 * 1024), 1)
        pynvml.nvmlShutdown()
        return used_mb, total_mb, "nvml"
    except Exception:
        return None, None, "cpu-fallback"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global loaded_cameras
    init_db()
    loaded_cameras = _load_cameras_config()
    logger.info(
        "Safety API initialized | db=%s | journal_mode=%s | cameras=%d",
        get_db_path(),
        get_journal_mode(),
        len(loaded_cameras),
    )
    yield


app = FastAPI(title="Manufacturing Lab PPE Safety API", version="2.0.0", lifespan=lifespan)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    mode = get_journal_mode()
    db_writable = _check_dir_writable(get_db_path().parent)
    evidence_writable = _check_dir_writable(get_evidence_dir())
    status = "ok" if (mode == "wal" and db_writable and evidence_writable) else "degraded"
    return HealthResponse(
        status=status,
        db_journal_mode=mode,
        db_writable=db_writable,
        evidence_dir_writable=evidence_writable,
    )


@app.get("/metrics", response_model=MetricsResponse)
def metrics() -> MetricsResponse:
    used_mb, total_mb, source = _read_gpu_vram_safe()
    return MetricsResponse(
        total_events=get_total_events_count(),
        active_ws_connections=len(ws_clients),
        worker_fps=float(worker_telemetry["fps"]),
        inference_latency_ms=float(worker_telemetry["inference_latency_ms"]),
        dropped_frames=int(worker_telemetry["dropped_frames"]),
        active_streams=int(worker_telemetry["active_streams"]),
        gpu_vram_used_mb=used_mb,
        gpu_vram_total_mb=total_mb,
        telemetry_source=source,
    )


@app.post("/api/worker/telemetry")
def update_worker_telemetry(payload: WorkerTelemetryUpdate) -> dict[str, Any]:
    worker_telemetry.update(payload.model_dump())
    return {"status": "updated", **worker_telemetry}


@app.post("/api/events", response_model=EventResponse)
async def create_event(event: EventCreate, background_tasks: BackgroundTasks) -> EventResponse:
    is_dup = event_deduplicator.check_and_mark(
        event.camera_id, event.track_id, event.violation_type
    )
    if is_dup:
        return EventResponse(
            id=None,
            event_id=event.event_id,
            camera_id=event.camera_id,
            track_id=event.track_id,
            violation_type=event.violation_type,
            confidence=event.confidence,
            duration_sec=event.duration_sec,
            snapshot_filename=event.snapshot_filename,
            severity=event.severity,
            status="NEW",
            audit_summary=None,
            created_at=event.created_at,
            deduplicated=True,
        )

    stored = insert_event(event.model_dump())
    response = EventResponse(**stored, deduplicated=False)

    background_tasks.add_task(
        alert_dispatcher.send_violation_alert, stored, bypass_cooldown=True
    )

    dead: list[WebSocket] = []
    for ws in list(ws_clients):
        try:
            await ws.send_json(response.model_dump())
        except Exception:
            dead.append(ws)
    for ws in dead:
        ws_clients.discard(ws)

    return response


@app.get("/api/events", response_model=list[EventResponse])
def get_events(
    camera_id: str | None = None,
    violation_type: str | None = None,
    status: EventStatus | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[EventResponse]:
    rows = list_events(
        camera_id=camera_id,
        violation_type=violation_type,
        status=status,
        limit=limit,
        offset=offset,
    )
    return [EventResponse(**r, deduplicated=False) for r in rows]


@app.patch("/api/events/{event_id}/triage", response_model=EventResponse)
def triage_event(event_id: str, payload: EventTriageUpdate) -> EventResponse:
    updated = update_event_triage(
        event_id=event_id, status=payload.status, audit_summary=payload.audit_summary
    )
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Event '{event_id}' not found")
    return EventResponse(**updated, deduplicated=False)


@app.get("/api/stats")
def api_stats() -> dict[str, Any]:
    return get_stats()


@app.get("/api/cameras")
def api_cameras() -> dict[str, Any]:
    cams = loaded_cameras if loaded_cameras else _load_cameras_config()
    return {"cameras": cams, "count": len(cams)}


@app.get("/api/evidence/{filename:path}")
def get_evidence_snapshot(filename: str) -> FileResponse:
    # Strict path-traversal validation before touching the filesystem
    if not filename or ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="Invalid snapshot filename")

    evidence_root = get_evidence_dir().resolve()
    target = (evidence_root / filename).resolve()
    try:
        target.relative_to(evidence_root)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Path traversal rejected") from exc

    if target.parent != evidence_root or not target.is_file():
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return FileResponse(target, media_type="image/jpeg")


@app.post("/api/audit/shift-summary", response_model=ShiftAuditReport)
async def shift_audit_summary(period: str = "Last 8 Hours") -> ShiftAuditReport:
    return await generate_shift_audit(period=period)


@app.get("/api/export/csv")
def export_csv(
    camera_id: str | None = None,
    violation_type: str | None = None,
    status: EventStatus | None = None,
    limit: int = Query(default=1000, ge=1, le=10000),
) -> StreamingResponse:
    rows = list_events(
        camera_id=camera_id,
        violation_type=violation_type,
        status=status,
        limit=limit,
        offset=0,
    )
    fieldnames = [
        "event_id",
        "created_at",
        "camera_id",
        "track_id",
        "violation_type",
        "severity",
        "status",
        "confidence",
        "duration_sec",
        "snapshot_filename",
        "audit_summary",
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=ppe_safety_events.csv"},
    )


@app.websocket("/ws/events")
async def websocket_events(ws: WebSocket) -> None:
    await ws.accept()
    ws_clients.add(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_clients.discard(ws)
