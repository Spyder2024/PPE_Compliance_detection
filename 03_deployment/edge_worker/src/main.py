"""Edge Vision Worker: Dual-Mode (local RTSP/MP4 OR cloud WS ingest) -> YOLO26+ByteTrack -> Compliance -> Privacy Blur -> API + MJPEG."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
import queue
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

import cv2
import httpx
import numpy as np
import uvicorn
import yaml
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from .compliance_rules import ComplianceRuleEngine, ConfirmedViolation
from .privacy_blur import anonymize_frame
from .rtsp_reader import RTSPStreamReader, redact_stream_url
from .tracker_engine import Detection, PPETrackerEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("edge_worker")

DEPLOYMENT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CAMERAS_CONFIG = DEPLOYMENT_ROOT / "configs" / "cameras.yaml"
DEFAULT_EVIDENCE_DIR = DEPLOYMENT_ROOT / "storage" / "evidence"
DEFAULT_RETRY_QUEUE = DEPLOYMENT_ROOT / "storage" / "retry_queue.jsonl"


def _auth_headers() -> dict[str, str]:
    api_key = os.environ.get("INTERNAL_API_KEY", "").strip()
    return {"X-API-Key": api_key} if api_key else {}


def _verify_ws_api_key(ws: WebSocket) -> bool:
    expected = os.environ.get("INTERNAL_API_KEY", "").strip()
    if not expected:
        return True
    provided = (ws.headers.get("x-api-key") or "").strip()
    return bool(provided) and hmac.compare_digest(provided, expected)


class DiskRetryQueue:
    """Bounded durable JSONL retry queue on disk for transient safety-api outages."""

    def __init__(
        self,
        queue_path: Path,
        max_entries: int = 1000,
        max_bytes: int = 2 * 1024 * 1024,
    ) -> None:
        self.queue_path = queue_path
        self.max_entries = max(1, int(max_entries))
        self.max_bytes = max(1024, int(max_bytes))
        self.queue_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def enqueue(self, payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload)
        with self._lock:
            existing = (
                [ln for ln in self.queue_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                if self.queue_path.is_file()
                else []
            )
            existing.append(encoded)
            if len(existing) > self.max_entries:
                existing = existing[-self.max_entries :]
            while len(existing) > 1 and (sum(len(ln) + 1 for ln in existing) > self.max_bytes):
                existing.pop(0)
            self.queue_path.write_text("\n".join(existing) + "\n", encoding="utf-8")

    def pending_count(self) -> int:
        if not self.queue_path.is_file():
            return 0
        with self._lock:
            return sum(1 for ln in self.queue_path.read_text(encoding="utf-8").splitlines() if ln.strip())

    async def flush(self, client: httpx.AsyncClient, api_url: str) -> int:
        if not self.queue_path.is_file():
            return 0
        with self._lock:
            lines = [ln for ln in self.queue_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if not lines:
            return 0

        remaining: list[str] = []
        flushed = 0
        endpoint = f"{api_url.rstrip('/')}/api/events"
        headers = _auth_headers()

        for idx, line in enumerate(lines):
            try:
                payload = json.loads(line)
                resp = await client.post(endpoint, json=payload, headers=headers, timeout=5.0)
                resp.raise_for_status()
                flushed += 1
            except Exception:
                remaining = lines[idx:]
                break

        with self._lock:
            if remaining:
                self.queue_path.write_text("\n".join(remaining) + "\n", encoding="utf-8")
            elif self.queue_path.is_file():
                self.queue_path.write_text("", encoding="utf-8")

        if flushed > 0:
            logger.info("Flushed %d queued event(s) from disk retry queue", flushed)
        return flushed


class CloudIngestBuffer:
    """Per-camera maxsize=1 drop-oldest frame buffer for Method 2 WebSocket ingest."""

    def __init__(self, camera_id: str) -> None:
        self.camera_id = camera_id
        self._queue: queue.Queue[tuple[float, np.ndarray]] = queue.Queue(maxsize=1)
        self.remote_connected: bool = False
        self.dropped_frames: int = 0
        self.ingest_fps: float = 0.0
        self.network_latency_ms: float = 0.0
        self._last_rx_ts: float = 0.0

    def push_frame(self, frame: np.ndarray, rx_ts: float | None = None) -> None:
        now = rx_ts if rx_ts is not None else time.time()
        if self._last_rx_ts > 0.0:
            dt = max(now - self._last_rx_ts, 1e-3)
            inst_fps = 1.0 / dt
            self.ingest_fps = round(0.7 * self.ingest_fps + 0.3 * inst_fps, 2) if self.ingest_fps > 0 else round(inst_fps, 2)
        self._last_rx_ts = now

        while self._queue.full():
            try:
                self._queue.get_nowait()
                self.dropped_frames += 1
            except queue.Empty:
                break
        try:
            self._queue.put_nowait((now, frame))
        except queue.Full:
            pass

    def read(self, timeout: float = 1.0) -> tuple[float, np.ndarray] | None:
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None


# Shared runtime state for preview server (port 8001) and cloud WebSocket ingest
_latest_jpegs: dict[str, bytes] = {}
_jpegs_lock = threading.Lock()
_ingest_buffers: dict[str, CloudIngestBuffer] = {}
_ingest_lock = threading.Lock()
_cloud_frame_hook: Callable[[str, np.ndarray, float], None] | None = None
_camera_enabled: dict[str, bool] = {}
_camera_runtime: dict[str, dict[str, Any]] = {}
_camera_state_lock = threading.Lock()


def _make_placeholder_jpeg(message: str) -> bytes:
    canvas = np.full((360, 640, 3), 24, dtype=np.uint8)
    cv2.putText(
        canvas,
        message,
        (40, 185),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.72,
        (210, 215, 225),
        2,
        cv2.LINE_AA,
    )
    ok, buf = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
    return buf.tobytes() if ok else b""

_worker_stats: dict[str, Any] = {
    "deployment_mode": "local",
    "model_name": "universal_best.pt",
    "num_classes": 10,
    "fps": 0.0,
    "inference_latency_ms": 0.0,
    "dropped_frames": 0,
    "active_streams": 0,
    "ingest_cameras": {},
}

preview_app = FastAPI(title="Edge Worker Anonymized Preview & Cloud Ingest", version="2.0.0")


def get_or_create_ingest_buffer(camera_id: str) -> CloudIngestBuffer:
    with _ingest_lock:
        buf = _ingest_buffers.get(camera_id)
        if buf is None:
            buf = CloudIngestBuffer(camera_id)
            _ingest_buffers[camera_id] = buf
        return buf


@preview_app.get("/health")
def preview_health() -> dict[str, Any]:
    with _jpegs_lock:
        streams = sorted(_latest_jpegs.keys())
    with _ingest_lock:
        ingest_info = {
            cid: {
                "remote_connected": b.remote_connected,
                "ingest_fps": b.ingest_fps,
                "network_latency_ms": b.network_latency_ms,
                "dropped_frames": b.dropped_frames,
            }
            for cid, b in _ingest_buffers.items()
        }
    with _camera_state_lock:
        cam_states = dict(_camera_enabled)
    return {
        "status": "ok",
        "active_preview_streams": streams,
        "camera_states": cam_states,
        **_worker_stats,
        "ingest_cameras": ingest_info,
    }


@preview_app.get("/api/camera/{camera_id}/status")
def camera_status(camera_id: str) -> dict[str, Any]:
    with _camera_state_lock:
        if camera_id not in _camera_enabled:
            raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not configured")
        enabled = _camera_enabled[camera_id]
        rt = dict(_camera_runtime.get(camera_id, {"connected": False, "error": None}))
    with _jpegs_lock:
        streaming = camera_id in _latest_jpegs
    return {
        "camera_id": camera_id,
        "enabled": enabled,
        "active": enabled,
        "connected": bool(rt.get("connected", False)) or streaming,
        "streaming": streaming,
        "error": rt.get("error"),
    }


@preview_app.post("/api/camera/{camera_id}/toggle")
def toggle_camera(camera_id: str, action: str | None = None) -> dict[str, Any]:
    with _camera_state_lock:
        if camera_id not in _camera_enabled:
            raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not configured")
        if action == "start":
            _camera_enabled[camera_id] = True
        elif action == "stop":
            _camera_enabled[camera_id] = False
        else:
            _camera_enabled[camera_id] = not _camera_enabled[camera_id]
        enabled = _camera_enabled[camera_id]
        if enabled:
            _camera_runtime[camera_id] = {"connected": False, "error": None}
        else:
            _camera_runtime[camera_id] = {"connected": False, "error": None}
        rt = dict(_camera_runtime[camera_id])
    if not enabled:
        with _jpegs_lock:
            _latest_jpegs.pop(camera_id, None)
    logger.info("Camera '%s' toggled -> active=%s", camera_id, enabled)
    return {
        "camera_id": camera_id,
        "enabled": enabled,
        "active": enabled,
        "connected": bool(rt.get("connected", False)),
        "error": rt.get("error"),
    }


def _mjpeg_generator(camera_id: str) -> Iterator[bytes]:
    placeholder = _make_placeholder_jpeg(f"Connecting to {camera_id}...")
    while True:
        with _camera_state_lock:
            enabled = _camera_enabled.get(camera_id, True)
        if not enabled:
            break
        with _jpegs_lock:
            jpeg = _latest_jpegs.get(camera_id)
        frame_bytes = jpeg if jpeg is not None else placeholder
        if frame_bytes:
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
            )
        time.sleep(0.25)


@preview_app.get("/stream/{camera_id}")
def mjpeg_stream(camera_id: str) -> StreamingResponse:
    with _jpegs_lock:
        has_frame = camera_id in _latest_jpegs
    with _camera_state_lock:
        is_enabled = _camera_enabled.get(camera_id, False)
    if not has_frame and not is_enabled:
        raise HTTPException(status_code=404, detail=f"Stream '{camera_id}' not active")
    return StreamingResponse(
        _mjpeg_generator(camera_id),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@preview_app.websocket("/ws/ingest/{camera_id}")
async def ws_ingest_camera(ws: WebSocket, camera_id: str) -> None:
    """Method 2 Cloud Ingest: receives binary JPEG frames from remote lab capture agent."""
    if not _verify_ws_api_key(ws):
        await ws.close(code=1008, reason="Invalid or missing X-API-Key")
        return

    await ws.accept()
    buf = get_or_create_ingest_buffer(camera_id)
    buf.remote_connected = True
    logger.info("Remote capture agent connected on /ws/ingest/%s", camera_id)

    try:
        while True:
            t_rx0 = time.perf_counter()
            raw_bytes = await ws.receive_bytes()
            arr = np.frombuffer(raw_bytes, dtype=np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame is None:
                continue
            buf.network_latency_ms = round((time.perf_counter() - t_rx0) * 1000.0, 2)
            rx_ts = time.time()
            buf.push_frame(frame, rx_ts=rx_ts)
            if _cloud_frame_hook is not None:
                _cloud_frame_hook(camera_id, frame, rx_ts)
    except WebSocketDisconnect:
        logger.info("Remote capture agent disconnected from /ws/ingest/%s", camera_id)
    finally:
        buf.remote_connected = False


SHORT_VIOLATION_LABELS: dict[str, str] = {
    "safety_glasses": "NO GOGGLES",
    "apron_coat": "NO APRON",
    "gloves": "NO GLOVES",
    "safety_shoes": "NO SHOES",
    "welding_helmet": "NO HELMET",
    "earmuffs": "NO EARMUFFS",
}
PPE_DISPLAY_NAMES = set(SHORT_VIOLATION_LABELS.keys())


def render_annotated_preview(
    blurred_frame: np.ndarray,
    detections: list[Detection],
    roi_polygon: list[list[float]],
    per_track_missing: dict[str, list[str]],
) -> np.ndarray:
    """Draw ROI polygon, detected PPE boxes, anonymous Track_ID boxes, and compact status badges on an already-blurred frame."""
    canvas = blurred_frame.copy()
    h, w = canvas.shape[:2]

    if roi_polygon:
        pts = np.array(
            [[int(round(pt[0] * w)), int(round(pt[1] * h))] for pt in roi_polygon],
            dtype=np.int32,
        )
        cv2.polylines(canvas, [pts], isClosed=True, color=(255, 180, 0), thickness=2)

    active_missing_items = {item for items in per_track_missing.values() for item in items}
    show_hands_anchor = "gloves" in active_missing_items
    show_face_anchor = bool(active_missing_items & {"safety_glasses", "welding_helmet", "earmuffs"})

    for det in detections:
        if det.class_name in PPE_DISPLAY_NAMES and det.conf >= 0.25:
            x1, y1, x2, y2 = (int(v) for v in det.bbox_xyxy)
            cv2.rectangle(canvas, (x1, y1), (x2, y2), (200, 180, 0), 1)
            continue
        if (det.class_name == "hands" or det.class_id == 2) and det.conf >= 0.18 and show_hands_anchor:
            x1, y1, x2, y2 = (int(v) for v in det.bbox_xyxy)
            cv2.rectangle(canvas, (x1, y1), (x2, y2), (0, 180, 255), 1)
            cv2.putText(canvas, "hands", (x1, max(14, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 180, 255), 1, cv2.LINE_AA)
            continue
        if (det.class_name == "face" or det.class_id == 1) and det.conf >= 0.20 and show_face_anchor:
            x1, y1, x2, y2 = (int(v) for v in det.bbox_xyxy)
            cv2.rectangle(canvas, (x1, y1), (x2, y2), (0, 180, 255), 1)
            cv2.putText(canvas, "face", (x1, max(14, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 180, 255), 1, cv2.LINE_AA)
            continue
        if det.class_id != 0 and det.class_name != "person":
            continue
        x1, y1, x2, y2 = (int(v) for v in det.bbox_xyxy)
        track_label = f"Track_{det.track_id}" if det.track_id is not None else "Track_?"
        missing = per_track_missing.get(track_label, [])
        color = (0, 0, 220) if missing else (0, 180, 0)
        if missing:
            badges = ", ".join(SHORT_VIOLATION_LABELS.get(m, f"NO {m.upper()}") for m in missing)
            status_txt = f"{track_label} | {badges}"
        else:
            status_txt = f"{track_label} | COMPLIANT"
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
        cv2.putText(
            canvas,
            status_txt,
            (x1, max(18, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            color,
            2,
            cv2.LINE_AA,
        )
    return canvas


async def _emit_or_queue(
    client: httpx.AsyncClient,
    api_url: str,
    payload: dict[str, Any],
    retry_queue: DiskRetryQueue,
) -> None:
    try:
        resp = await client.post(
            f"{api_url.rstrip('/')}/api/events", json=payload, headers=_auth_headers(), timeout=5.0
        )
        resp.raise_for_status()
        await retry_queue.flush(client, api_url)
    except Exception as exc:
        logger.warning("Safety API unreachable (%s); buffering event to disk retry queue", exc)
        retry_queue.enqueue(payload)


def _safe_token(value: str) -> str:
    return "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "_" for ch in value)[:48] or "item"


def _save_anonymized_evidence(
    blurred_frame: np.ndarray,
    evidence_dir: Path,
    violation: ConfirmedViolation,
) -> str:
    evidence_root = evidence_dir.resolve()
    evidence_root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    filename = (
        f"{_safe_token(violation.camera_id)}_"
        f"{_safe_token(violation.track_id)}_"
        f"{_safe_token(violation.violation_type)}_{stamp}.jpg"
    )
    out_path = (evidence_root / filename).resolve()
    if out_path.parent != evidence_root:
        raise ValueError("Evidence output path escaped storage/evidence directory")
    cv2.imwrite(str(out_path), blurred_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    return filename


def process_frame_sync(
    camera_id: str,
    frame: np.ndarray,
    ts: float,
    tracker: Any,
    rules: ComplianceRuleEngine,
    roi_polygon: list[list[float]],
) -> tuple[list[ConfirmedViolation], np.ndarray, float]:
    """Shared deterministic hot path used identically by Method 1 (local) and Method 2 (cloud)."""
    t0 = time.perf_counter()
    detections = tracker.track_frame(frame)
    infer_ms = (time.perf_counter() - t0) * 1000.0

    violations, per_track_missing = rules.evaluate(detections, ts, frame.shape[:2])
    blurred = anonymize_frame(frame, detections)
    preview = render_annotated_preview(blurred, detections, roi_polygon, per_track_missing)
    ok_enc, buf = cv2.imencode(".jpg", preview, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
    if ok_enc:
        with _jpegs_lock:
            _latest_jpegs[camera_id] = buf.tobytes()
    return violations, blurred, infer_ms


def _build_rules(cam_cfg: dict[str, Any]) -> tuple[ComplianceRuleEngine, list[list[float]]]:
    camera_id = str(cam_cfg["camera_id"])
    roi_polygon = cam_cfg.get("roi_polygon") or cam_cfg.get("hazard_roi_polygon") or []
    rules = ComplianceRuleEngine(
        camera_id=camera_id,
        required_ppe=cam_cfg.get("required_ppe", []),
        roi_polygon=roi_polygon,
        window_sec=float(cam_cfg.get("window_sec", cam_cfg.get("hysteresis_window_sec", 2.0))),
        min_ratio=float(cam_cfg.get("min_ratio", cam_cfg.get("hysteresis_violation_ratio", 0.75))),
        min_samples=int(cam_cfg.get("min_samples", 4)),
        cooldown_sec=float(cam_cfg.get("cooldown_sec", 60.0)),
        edge_margin_px=int(cam_cfg.get("edge_margin_px", 15)),
    )
    return rules, roi_polygon


async def _dispatch_violations(
    client: httpx.AsyncClient,
    api_url: str,
    blurred: np.ndarray,
    evidence_dir: Path,
    violations: list[ConfirmedViolation],
    retry_queue: DiskRetryQueue,
) -> None:
    for viol in violations:
        snap_name = await asyncio.to_thread(_save_anonymized_evidence, blurred, evidence_dir, viol)
        payload = {
            "camera_id": viol.camera_id,
            "track_id": viol.track_id,
            "violation_type": viol.violation_type,
            "confidence": viol.confidence,
            "duration_sec": viol.duration_sec,
            "snapshot_filename": snap_name,
            "severity": viol.severity,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await _emit_or_queue(client, api_url, payload, retry_queue)


async def run_camera_loop(
    cam_cfg: dict[str, Any],
    weights_path: str,
    api_url: str,
    evidence_dir: Path,
    retry_queue: DiskRetryQueue,
    telemetry_bucket: dict[str, dict[str, float]],
) -> None:
    """Method 1 (local): reads RTSP/webcam/MP4 via RTSPStreamReader."""
    camera_id = str(cam_cfg["camera_id"])
    source = str(cam_cfg.get("rtsp_url") or cam_cfg.get("source"))
    target_fps = float(cam_cfg.get("target_fps", 4.0))
    on_demand = bool(cam_cfg.get("on_demand", False))
    rules, roi_polygon = _build_rules(cam_cfg)

    with _camera_state_lock:
        _camera_enabled.setdefault(camera_id, not on_demand)

    tracker = PPETrackerEngine(weights_path=weights_path)
    reader: RTSPStreamReader | None = None

    logger.info(
        "Registered LOCAL edge worker stream '%s' (%s @ %.1f FPS, on_demand=%s)",
        camera_id,
        redact_stream_url(source),
        target_fps,
        on_demand,
    )

    async with httpx.AsyncClient() as client:
        try:
            while True:
                with _camera_state_lock:
                    enabled = _camera_enabled.get(camera_id, True)

                if not enabled:
                    if reader is not None:
                        await asyncio.to_thread(reader.stop)
                        reader = None
                        with _jpegs_lock:
                            _latest_jpegs.pop(camera_id, None)
                        telemetry_bucket.pop(camera_id, None)
                        logger.info("Stopped on-demand camera '%s' (device released)", camera_id)
                    await asyncio.sleep(0.25)
                    continue

                if reader is None:
                    reader = RTSPStreamReader(source=source, target_fps=target_fps)
                    reader.start()
                    logger.info("Started camera '%s' (%s)", camera_id, redact_stream_url(source))

                item = await asyncio.to_thread(reader.read, 1.0)
                with _camera_state_lock:
                    _camera_runtime[camera_id] = {
                        "connected": reader.connected,
                        "error": reader.last_error,
                    }
                if item is None:
                    await asyncio.sleep(0.1)
                    continue

                ts, frame = item
                violations, blurred, infer_ms = await asyncio.to_thread(
                    process_frame_sync, camera_id, frame, ts, tracker, rules, roi_polygon
                )
                _worker_stats["model_name"] = tracker.model_name
                _worker_stats["num_classes"] = tracker.num_classes
                await _dispatch_violations(client, api_url, blurred, evidence_dir, violations, retry_queue)

                telemetry_bucket[camera_id] = {
                    "fps": min(target_fps, 1000.0 / max(infer_ms, 1.0)),
                    "inference_ms": infer_ms,
                    "dropped_frames": float(reader.dropped_frames),
                }
        finally:
            if reader is not None:
                reader.stop()


async def run_cloud_camera_loop(
    cam_cfg: dict[str, Any],
    weights_path: str,
    api_url: str,
    evidence_dir: Path,
    retry_queue: DiskRetryQueue,
    telemetry_bucket: dict[str, dict[str, float]],
) -> None:
    """Method 2 (cloud): consumes frames from CloudIngestBuffer fed by /ws/ingest/{camera_id}."""
    camera_id = str(cam_cfg["camera_id"])
    target_fps = float(cam_cfg.get("target_fps", 4.0))
    rules, roi_polygon = _build_rules(cam_cfg)
    ingest_buf = get_or_create_ingest_buffer(camera_id)
    tracker = PPETrackerEngine(weights_path=weights_path)

    logger.info("Started CLOUD ingest worker for '%s' (waiting on /ws/ingest/%s)", camera_id, camera_id)

    async with httpx.AsyncClient() as client:
        while True:
            item = await asyncio.to_thread(ingest_buf.read, 1.0)
            if item is None:
                await asyncio.sleep(0.1)
                continue

            ts, frame = item
            violations, blurred, infer_ms = await asyncio.to_thread(
                process_frame_sync, camera_id, frame, ts, tracker, rules, roi_polygon
            )
            await _dispatch_violations(client, api_url, blurred, evidence_dir, violations, retry_queue)

            telemetry_bucket[camera_id] = {
                "fps": ingest_buf.ingest_fps or min(target_fps, 1000.0 / max(infer_ms, 1.0)),
                "inference_ms": infer_ms,
                "dropped_frames": float(ingest_buf.dropped_frames),
                "network_latency_ms": ingest_buf.network_latency_ms,
                "remote_connected": 1.0 if ingest_buf.remote_connected else 0.0,
            }


async def telemetry_reporter(
    api_url: str,
    telemetry_bucket: dict[str, dict[str, float]],
    retry_queue: DiskRetryQueue,
    interval_sec: float = 5.0,
) -> None:
    async with httpx.AsyncClient() as client:
        while True:
            await asyncio.sleep(interval_sec)
            if telemetry_bucket:
                avg_fps = sum(v["fps"] for v in telemetry_bucket.values()) / len(telemetry_bucket)
                avg_ms = sum(v["inference_ms"] for v in telemetry_bucket.values()) / len(telemetry_bucket)
                total_dropped = int(sum(v["dropped_frames"] for v in telemetry_bucket.values()))
                active_streams = len(telemetry_bucket)
            else:
                avg_fps, avg_ms, total_dropped, active_streams = 0.0, 0.0, 0, 0

            payload = {
                "fps": round(avg_fps, 2),
                "inference_latency_ms": round(avg_ms, 2),
                "dropped_frames": total_dropped,
                "active_streams": active_streams,
                "model_name": str(_worker_stats.get("model_name", "universal_best.pt")),
                "num_classes": int(_worker_stats.get("num_classes", 10)),
            }
            _worker_stats.update(payload)
            try:
                await client.post(
                    f"{api_url.rstrip('/')}/api/worker/telemetry",
                    json=payload,
                    headers=_auth_headers(),
                    timeout=3.0,
                )
                await retry_queue.flush(client, api_url)
            except Exception:
                pass


def _start_preview_server(port: int) -> None:
    config = uvicorn.Config(preview_app, host="0.0.0.0", port=port, log_level="warning")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()


async def main() -> None:
    deployment_mode = os.environ.get("DEPLOYMENT_MODE", "local").strip().lower()
    if deployment_mode not in {"local", "cloud"}:
        logger.warning("Unknown DEPLOYMENT_MODE='%s'; defaulting to 'local'", deployment_mode)
        deployment_mode = "local"
    _worker_stats["deployment_mode"] = deployment_mode

    cfg_path = Path(os.environ.get("CAMERAS_CONFIG", str(DEFAULT_CAMERAS_CONFIG)))
    api_url = os.environ.get("SAFETY_API_URL", "http://safety-api:8000")
    evidence_dir = Path(os.environ.get("EVIDENCE_DIR", str(DEFAULT_EVIDENCE_DIR)))
    retry_path = Path(os.environ.get("RETRY_QUEUE_PATH", str(DEFAULT_RETRY_QUEUE)))
    weights_path = os.environ.get("MODEL_WEIGHTS_PATH", "/app/weights/universal_best.pt")
    _worker_stats["model_name"] = Path(weights_path).name
    preview_port = int(os.environ.get("EDGE_PREVIEW_PORT", "8001"))

    _start_preview_server(preview_port)
    logger.info(
        "Edge worker preview/ingest server listening on port %d (DEPLOYMENT_MODE=%s)",
        preview_port,
        deployment_mode,
    )

    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    cameras = cfg.get("cameras", [])
    if not cameras:
        logger.warning("No cameras configured in %s", cfg_path)
        return

    retry_queue = DiskRetryQueue(retry_path)
    telemetry_bucket: dict[str, dict[str, float]] = {}

    runner = run_cloud_camera_loop if deployment_mode == "cloud" else run_camera_loop
    tasks = [
        runner(cam, weights_path, api_url, evidence_dir, retry_queue, telemetry_bucket)
        for cam in cameras
    ]
    tasks.append(telemetry_reporter(api_url, telemetry_bucket, retry_queue, interval_sec=5.0))
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
