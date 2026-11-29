#!/usr/bin/env python3
"""Zero-GPU Lab Capture Agent for Method 2 (Online Cloud Server).

Captures frames from a local webcam, RTSP IP camera, or .mp4 demo file at a capped FPS,
optionally resizes (default max width 960px), JPEG-encodes, and streams binary frames
over WSS/WS to the cloud edge-worker (/ws/ingest/{camera_id}) with X-API-Key auth and
exponential-backoff auto-reconnect.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import queue
import threading
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from dotenv import load_dotenv

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("capture_agent")


def encode_frame_jpeg(
    frame: np.ndarray,
    max_width: int | None = 960,
    jpeg_quality: int = 75,
) -> bytes:
    """Resize (preserving aspect ratio) if wider than max_width, then encode as JPEG bytes."""
    img = frame
    if max_width is not None and max_width > 0 and img.shape[1] > max_width:
        scale = max_width / float(img.shape[1])
        new_h = max(1, int(round(img.shape[0] * scale)))
        img = cv2.resize(img, (max_width, new_h), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), int(jpeg_quality)])
    if not ok:
        raise RuntimeError("cv2.imencode failed to serialize JPEG frame")
    return buf.tobytes()


class DropOldestCapture:
    """Threaded OpenCV capture keeping only the latest frame (maxsize=1) to prevent stale buffering."""

    def __init__(self, source: str | int, loop_file: bool = True) -> None:
        self.source = source
        self.loop_file = loop_file
        self._queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=1)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.dropped_frames = 0

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)

    def read_latest(self, timeout: float = 1.0) -> np.ndarray | None:
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def _put_drop_oldest(self, frame: np.ndarray) -> None:
        while self._queue.full():
            try:
                self._queue.get_nowait()
                self.dropped_frames += 1
            except queue.Empty:
                break
        try:
            self._queue.put_nowait(frame)
        except queue.Full:
            pass

    def _run(self) -> None:
        is_file = isinstance(self.source, str) and Path(self.source).is_file()
        while not self._stop.is_set():
            cap = cv2.VideoCapture(self.source)
            if not cap.isOpened():
                logger.warning("Capture open failed for source=%s; retrying in 2s...", self.source)
                cap.release()
                self._stop.wait(2.0)
                continue
            try:
                while not self._stop.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        if is_file and self.loop_file:
                            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                            continue
                        break
                    self._put_drop_oldest(frame)
                    if is_file:
                        time.sleep(0.05)
            finally:
                cap.release()
            if not is_file:
                self._stop.wait(2.0)


def _parse_source(raw: str) -> str | int:
    return int(raw) if raw.isdigit() else raw


def _build_ws_connect_kwargs(api_key: str) -> dict[str, Any]:
    import inspect
    import websockets

    headers = {"X-API-Key": api_key} if api_key else {}
    sig = inspect.signature(websockets.connect)
    kwargs: dict[str, Any] = {"ping_interval": 20, "ping_timeout": 20, "max_size": 4 * 1024 * 1024}
    if headers:
        if "additional_headers" in sig.parameters:
            kwargs["additional_headers"] = headers
        else:
            kwargs["extra_headers"] = headers
    return kwargs


async def stream_to_cloud(
    source: str | int,
    ws_url: str,
    api_key: str,
    fps: float,
    jpeg_quality: int,
    max_width: int | None,
) -> None:
    import websockets

    capture = DropOldestCapture(source)
    capture.start()
    interval = 1.0 / max(fps, 0.5)
    backoff = 1.0
    connect_kwargs = _build_ws_connect_kwargs(api_key)

    try:
        while True:
            try:
                logger.info("Connecting to cloud ingest: %s", ws_url)
                async with websockets.connect(ws_url, **connect_kwargs) as ws:
                    logger.info("Connected to cloud ingest: %s (target=%.1f FPS)", ws_url, fps)
                    backoff = 1.0
                    window_start = time.monotonic()
                    frames_sent = 0
                    bytes_sent = 0

                    while True:
                        t0 = time.monotonic()
                        frame = await asyncio.to_thread(capture.read_latest, 1.0)
                        if frame is None:
                            await asyncio.sleep(0.05)
                            continue

                        jpeg_bytes = await asyncio.to_thread(
                            encode_frame_jpeg, frame, max_width, jpeg_quality
                        )
                        await ws.send(jpeg_bytes)
                        frames_sent += 1
                        bytes_sent += len(jpeg_bytes)

                        now = time.monotonic()
                        if (now - window_start) >= 5.0:
                            dt = now - window_start
                            out_fps = frames_sent / dt
                            kb_per_s = (bytes_sent / 1024.0) / dt
                            logger.info(
                                "Outbound telemetry | fps=%.2f | bandwidth=%.1f KB/s (%.2f Mbps) | dropped=%d",
                                out_fps,
                                kb_per_s,
                                (kb_per_s * 8.0) / 1024.0,
                                capture.dropped_frames,
                            )
                            window_start = now
                            frames_sent = 0
                            bytes_sent = 0

                        elapsed = time.monotonic() - t0
                        if elapsed < interval:
                            await asyncio.sleep(interval - elapsed)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "Cloud ingest disconnected (%s: %s); reconnecting in %.0fs...",
                    type(exc).__name__,
                    exc,
                    backoff,
                )
                await asyncio.sleep(backoff)
                backoff = min(30.0, backoff * 2.0)
    finally:
        capture.stop()


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Zero-GPU Lab Capture Agent for Cloud PPE Ingest.")
    parser.add_argument("--source", default="0", help="Webcam index (0), RTSP URL, or .mp4 path.")
    parser.add_argument("--camera-id", default="lathe_bay_01", help="Camera ID configured on cloud server.")
    parser.add_argument(
        "--url",
        default=os.environ.get("CLOUD_INGEST_URL", "ws://localhost:8001/ws/ingest/{camera_id}"),
        help="Cloud WebSocket ingest URL (supports {camera_id} placeholder).",
    )
    parser.add_argument("--fps", type=float, default=4.0, help="Outbound capture FPS cap.")
    parser.add_argument("--jpeg-quality", type=int, default=75, help="JPEG compression quality (1-100).")
    parser.add_argument("--max-width", type=int, default=960, help="Max frame width before JPEG encode.")
    parser.add_argument("--api-key", default=os.environ.get("INTERNAL_API_KEY", ""))
    args = parser.parse_args()

    ws_url = args.url.format(camera_id=args.camera_id)
    try:
        asyncio.run(
            stream_to_cloud(
                source=_parse_source(args.source),
                ws_url=ws_url,
                api_key=args.api_key.strip(),
                fps=args.fps,
                jpeg_quality=args.jpeg_quality,
                max_width=args.max_width,
            )
        )
    except KeyboardInterrupt:
        logger.info("Capture agent stopped by user.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
