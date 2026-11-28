"""Edge Worker entrypoint: runs per-camera RTSP + YOLO26 + ByteTrack + Compliance + Async Event Emitter."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import httpx
import yaml

from .compliance_rules import ComplianceRuleEngine
from .privacy_blur import apply_privacy_blur
from .rtsp_reader import RTSPReader
from .tracker_engine import TrackerEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("edge_worker")


async def _emit_event(client: httpx.AsyncClient, api_url: str, payload: dict[str, Any]) -> None:
    try:
        resp = await client.post(f"{api_url.rstrip('/')}/events", json=payload, timeout=5.0)
        resp.raise_for_status()
    except Exception as exc:
        logger.error("Failed to emit event to safety-api: %s", exc)


async def run_camera_worker(
    cam_cfg: dict[str, Any],
    weights_path: str,
    api_url: str,
    evidence_dir: Path,
) -> None:
    camera_id = str(cam_cfg["camera_id"])
    rtsp_url = str(cam_cfg["rtsp_url"])
    target_fps = float(cam_cfg.get("target_fps", 4.0))
    frame_interval = 1.0 / max(target_fps, 0.5)

    reader = RTSPReader(rtsp_url)
    reader.start()
    tracker = TrackerEngine(weights_path)
    rules = ComplianceRuleEngine(
        required_ppe=cam_cfg.get("required_ppe", []),
        roi_polygon_norm=cam_cfg.get("hazard_roi_polygon", []),
        window_sec=float(cam_cfg.get("hysteresis_window_sec", 2.0)),
        violation_ratio=float(cam_cfg.get("hysteresis_violation_ratio", 0.75)),
        cooldown_sec=float(cam_cfg.get("cooldown_sec", 30.0)),
    )

    evidence_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Started edge worker for %s (%s @ %.1f FPS)", camera_id, rtsp_url, target_fps)

    async with httpx.AsyncClient() as client:
        try:
            while True:
                t_start = time.monotonic()
                item = await asyncio.to_thread(reader.read, 1.0)
                if item is None:
                    await asyncio.sleep(0.2)
                    continue

                ts, frame = item
                detections = await asyncio.to_thread(tracker.track_frame, frame)
                violations = rules.evaluate(detections, ts, frame.shape[:2])

                for viol in violations:
                    blurred = apply_privacy_blur(frame, detections)
                    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                    filename = f"{camera_id}_track{viol.track_id}_{stamp}.jpg"
                    out_path = evidence_dir / filename
                    cv2.imwrite(str(out_path), blurred, [int(cv2.IMWRITE_JPEG_QUALITY), 85])

                    payload = {
                        "camera_id": camera_id,
                        "track_id": viol.track_id,
                        "missing_ppe": viol.missing_ppe,
                        "confidence": round(viol.confidence, 4),
                        "hysteresis_ratio": viol.hysteresis_ratio,
                        "snapshot_path": filename,
                        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    }
                    await _emit_event(client, api_url, payload)

                elapsed = time.monotonic() - t_start
                if elapsed < frame_interval:
                    await asyncio.sleep(frame_interval - elapsed)
        finally:
            reader.stop()


async def main() -> None:
    cfg_path = Path(os.environ.get("CAMERAS_CONFIG", "/app/configs/cameras.yaml"))
    api_url = os.environ.get("SAFETY_API_URL", "http://safety-api:8000")
    evidence_dir = Path(os.environ.get("EVIDENCE_DIR", "/app/storage/evidence"))
    weights_path = os.environ.get("MODEL_WEIGHTS", "/app/weights/universal_best.pt")

    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    cameras = cfg.get("cameras", [])
    if not cameras:
        logger.warning("No cameras configured in %s", cfg_path)
        return

    await asyncio.gather(
        *(run_camera_worker(cam, weights_path, api_url, evidence_dir) for cam in cameras)
    )


if __name__ == "__main__":
    asyncio.run(main())
