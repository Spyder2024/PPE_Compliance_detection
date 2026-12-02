"""Production FastAPI Safety API: SQLite WAL, X-API-Key Auth, Deduplicated Alerts, Triage & Metrics."""

from __future__ import annotations

import asyncio
import csv
import hmac
import io
import logging
import os
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx
import yaml
from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from .alerts import CooldownDeduplicator, TelegramAlertDispatcher, get_evidence_dir
from .audit_worker import generate_shift_audit
from .database import (
    bulk_update_event_triage,
    delete_events,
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
    BulkTriageRequest,
    DeleteEventsRequest,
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
ALLOWED_EVIDENCE_EXTENSIONS = {".jpg", ".jpeg"}
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

event_deduplicator = CooldownDeduplicator()
alert_dispatcher = TelegramAlertDispatcher()
ws_clients: set[WebSocket] = set()
loaded_cameras: list[dict[str, Any]] = []
worker_telemetry: dict[str, Any] = {
    "fps": 0.0,
    "inference_latency_ms": 0.0,
    "dropped_frames": 0,
    "active_streams": 0,
    "model_name": None,
    "num_classes": None,
}


def redact_rtsp_url(url: str) -> str:
    """Mask embedded username/password credentials in RTSP/HTTP URLs before logging or API output."""
    if not url or "://" not in url:
        return url
    try:
        parts = urlsplit(url)
        if parts.username is None and parts.password is None:
            return url
        host = parts.hostname or ""
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        port = f":{parts.port}" if parts.port is not None else ""
        masked_netloc = f"***:***@{host}{port}"
        return urlunsplit((parts.scheme, masked_netloc, parts.path, parts.query, parts.fragment))
    except Exception:
        return "rtsp://***:***@<redacted>"


def sanitize_csv_cell(value: Any) -> Any:
    """Neutralize spreadsheet formula injection (=, +, -, @, tab, CR) on CSV export."""
    if not isinstance(value, str) or not value:
        return value
    if value[0] in CSV_FORMULA_PREFIXES:
        return "'" + value
    return value


def verify_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    """Enforce shared-secret X-API-Key header on mutating endpoints when INTERNAL_API_KEY is set."""
    expected = os.environ.get("INTERNAL_API_KEY", "").strip()
    if not expected:
        return
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header")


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


def _purge_expired_evidence_once() -> int:
    """Delete blurred JPEGs older than EVIDENCE_RETENTION_HOURS (preserves .gitkeep and SQLite)."""
    try:
        ttl_hours = max(1.0, float(os.environ.get("EVIDENCE_RETENTION_HOURS", "48")))
    except ValueError:
        ttl_hours = 48.0
    evidence_dir = get_evidence_dir()
    if not evidence_dir.is_dir():
        return 0
    cutoff = time.time() - (ttl_hours * 3600.0)
    removed = 0
    for item in evidence_dir.iterdir():
        if not item.is_file() or item.is_symlink() or item.name == ".gitkeep":
            continue
        if item.suffix.lower() not in ALLOWED_EVIDENCE_EXTENSIONS:
            continue
        try:
            if item.stat().st_mtime < cutoff:
                item.unlink()
                removed += 1
        except OSError:
            pass
    if removed:
        logger.info("Scheduled evidence TTL cleanup removed %d expired JPEG(s)", removed)
    return removed


async def _retention_cleanup_loop(interval_sec: float = 21600.0) -> None:
    while True:
        await asyncio.to_thread(_purge_expired_evidence_once)
        await asyncio.sleep(interval_sec)


def _allowed_origins() -> list[str]:
    raw = os.environ.get("ALLOWED_ORIGINS", "http://localhost:8501,http://127.0.0.1:8501")
    origins = [o.strip() for o in raw.split(",") if o.strip() and o.strip() != "*"]
    return origins or ["http://localhost:8501"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global loaded_cameras
    init_db()
    loaded_cameras = _load_cameras_config()
    if not os.environ.get("INTERNAL_API_KEY", "").strip():
        logger.warning(
            "INTERNAL_API_KEY is unset: mutating endpoints are open (acceptable for local dev only; "
            "set INTERNAL_API_KEY in .env before LAN deployment)."
        )
    cleanup_task = asyncio.create_task(_retention_cleanup_loop())
    logger.info(
        "Safety API initialized | db=%s | journal_mode=%s | cameras=%d",
        get_db_path(),
        get_journal_mode(),
        len(loaded_cameras),
    )
    try:
        yield
    finally:
        cleanup_task.cancel()


app = FastAPI(title="Manufacturing Lab PPE Safety API", version="2.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type", "X-API-Key"],
)


@app.exception_handler(Exception)
async def _unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server error: %s", type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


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
        model_name=worker_telemetry.get("model_name"),
        num_classes=worker_telemetry.get("num_classes"),
        gpu_vram_used_mb=used_mb,
        gpu_vram_total_mb=total_mb,
        telemetry_source=source,
    )


@app.post("/api/worker/telemetry", dependencies=[Depends(verify_api_key)])
def update_worker_telemetry(payload: WorkerTelemetryUpdate) -> dict[str, Any]:
    worker_telemetry.update(payload.model_dump())
    return {"status": "updated", **worker_telemetry}


@app.post("/api/events", response_model=EventResponse, dependencies=[Depends(verify_api_key)])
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


@app.patch(
    "/api/events/{event_id}/triage",
    response_model=EventResponse,
    dependencies=[Depends(verify_api_key)],
)
def triage_event(event_id: str, payload: EventTriageUpdate) -> EventResponse:
    updated = update_event_triage(
        event_id=event_id, status=payload.status, audit_summary=payload.audit_summary
    )
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Event '{event_id}' not found")
    return EventResponse(**updated, deduplicated=False)


@app.post("/api/events/bulk-triage", dependencies=[Depends(verify_api_key)])
def bulk_triage_events(payload: BulkTriageRequest) -> dict[str, Any]:
    updated_count = bulk_update_event_triage(
        event_ids=payload.event_ids,
        status=payload.status,
        audit_summary=payload.audit_summary,
    )
    return {"updated_count": updated_count, "status": payload.status}


def _remove_snapshot_files(filenames: list[str]) -> int:
    evidence_root = get_evidence_dir().resolve()
    removed = 0
    for fname in filenames:
        if not fname or "\x00" in fname or Path(fname).is_absolute():
            continue
        candidate = (evidence_root / Path(fname).name).resolve()
        if candidate.parent != evidence_root or candidate.is_symlink():
            continue
        if candidate.suffix.lower() not in ALLOWED_EVIDENCE_EXTENSIONS:
            continue
        try:
            if candidate.is_file():
                candidate.unlink()
                removed += 1
        except OSError:
            pass
    return removed


@app.post("/api/events/delete", dependencies=[Depends(verify_api_key)])
def delete_events_endpoint(payload: DeleteEventsRequest) -> dict[str, Any]:
    if not payload.clear_all and not payload.event_ids:
        raise HTTPException(status_code=400, detail="Provide event_ids or clear_all=true")
    deleted_count, snapshots = delete_events(
        event_ids=payload.event_ids, clear_all=payload.clear_all
    )
    removed_snapshots = _remove_snapshot_files(snapshots)
    return {"deleted_count": deleted_count, "removed_snapshots": removed_snapshots}


def _edge_preview_base_url() -> str:
    return os.environ.get("EDGE_PREVIEW_URL", "http://127.0.0.1:8001").rstrip("/")


@app.get("/api/camera/{camera_id}/status")
async def proxy_camera_status(camera_id: str) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{_edge_preview_base_url()}/api/camera/{camera_id}/status")
            if resp.status_code >= 400:
                raise HTTPException(status_code=resp.status_code, detail=resp.text)
            return resp.json()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Edge worker unreachable: {type(exc).__name__}")


@app.post("/api/camera/{camera_id}/toggle", dependencies=[Depends(verify_api_key)])
async def proxy_camera_toggle(camera_id: str, action: str | None = None) -> dict[str, Any]:
    try:
        params = {"action": action} if action else {}
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                f"{_edge_preview_base_url()}/api/camera/{camera_id}/toggle",
                params=params,
            )
            if resp.status_code >= 400:
                raise HTTPException(status_code=resp.status_code, detail=resp.text)
            return resp.json()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Edge worker unreachable: {type(exc).__name__}")


@app.get("/api/stats")
def api_stats() -> dict[str, Any]:
    return get_stats()


@app.get("/api/cameras")
def api_cameras() -> dict[str, Any]:
    cams = loaded_cameras if loaded_cameras else _load_cameras_config()
    sanitized: list[dict[str, Any]] = []
    for cam in cams:
        copy_cam = dict(cam)
        if "rtsp_url" in copy_cam and isinstance(copy_cam["rtsp_url"], str):
            copy_cam["rtsp_url"] = redact_rtsp_url(copy_cam["rtsp_url"])
        if "source" in copy_cam and isinstance(copy_cam["source"], str):
            copy_cam["source"] = redact_rtsp_url(copy_cam["source"])
        sanitized.append(copy_cam)
    return {"cameras": sanitized, "count": len(sanitized)}


@app.get("/api/evidence/{filename:path}")
def get_evidence_snapshot(filename: str) -> FileResponse:
    # Strict path-traversal, null-byte, absolute-path, symlink, and extension checks
    if (
        not filename
        or "\x00" in filename
        or ".." in filename
        or "/" in filename
        or "\\" in filename
        or Path(filename).is_absolute()
    ):
        raise HTTPException(status_code=400, detail="Invalid snapshot filename")

    if Path(filename).suffix.lower() not in ALLOWED_EVIDENCE_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only .jpg/.jpeg evidence snapshots are served")

    evidence_root = get_evidence_dir().resolve()
    raw_target = evidence_root / filename
    if raw_target.is_symlink():
        raise HTTPException(status_code=400, detail="Symlink access rejected")

    target = raw_target.resolve()
    try:
        target.relative_to(evidence_root)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Path traversal rejected") from exc

    if target.parent != evidence_root or not target.is_file():
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return FileResponse(target, media_type="image/jpeg")


@app.post(
    "/api/audit/shift-summary",
    response_model=ShiftAuditReport,
    dependencies=[Depends(verify_api_key)],
)
async def shift_audit_summary(period: str = "Last 8 Hours") -> ShiftAuditReport:
    return await generate_shift_audit(period=period)


@app.get("/api/export/csv")
def export_csv(
    camera_id: str | None = None,
    violation_type: str | None = None,
    status: EventStatus | None = None,
    limit: int = Query(default=1000, ge=1, le=5000),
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
    for row in rows:
        writer.writerow({k: sanitize_csv_cell(row.get(k)) for k in fieldnames})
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
