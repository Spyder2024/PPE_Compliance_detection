"""Threaded RTSP/MP4 reader with drop-oldest maxsize=1 ring buffer, FPS cap, and backoff reconnect."""

from __future__ import annotations

import logging
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

import cv2
import numpy as np

logger = logging.getLogger(__name__)


def redact_stream_url(url: str) -> str:
    """Mask embedded credentials in RTSP/HTTP URLs before logging."""
    if not url or "://" not in url:
        return url
    try:
        parts = urlsplit(url)
        if parts.username is None and parts.password is None:
            return url
        host = parts.hostname or ""
        port = f":{parts.port}" if parts.port is not None else ""
        return urlunsplit((parts.scheme, f"***:***@{host}{port}", parts.path, parts.query, parts.fragment))
    except Exception:
        return "rtsp://***:***@<redacted>"


class RTSPStreamReader:
    """Reads RTSP streams or looping local MP4 files into a maxsize=1 drop-oldest buffer."""

    def __init__(
        self,
        source: str | int,
        target_fps: float = 4.0,
        min_backoff_sec: float = 1.0,
        max_backoff_sec: float = 30.0,
        watchdog_timeout_sec: float = 15.0,
    ) -> None:
        raw_str = str(source).strip()
        if isinstance(source, int) or raw_str.isdigit():
            self._is_webcam = True
            self._webcam_index: int | None = int(raw_str)
            self.source = raw_str
            self.safe_source = f"webcam:{self._webcam_index}"
        else:
            self._is_webcam = False
            self._webcam_index = None
            self.source = raw_str
            self.safe_source = redact_stream_url(raw_str)

        self.target_fps = max(0.5, float(target_fps))
        self.min_backoff_sec = min_backoff_sec
        self.max_backoff_sec = max_backoff_sec
        self.watchdog_timeout_sec = watchdog_timeout_sec

        self._is_local_file = (not self._is_webcam) and (
            not self.source.lower().startswith(("rtsp://", "rtsps://", "http://", "https://"))
        )
        self._frame_queue: queue.Queue[tuple[float, np.ndarray]] = queue.Queue(maxsize=1)
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self.dropped_frames: int = 0
        self.reconnect_count: int = 0
        self.last_frame_monotonic: float = 0.0
        self.connected: bool = False
        self.last_error: str | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=4.0)
        self.connected = False

    def push_frame(self, frame: np.ndarray, timestamp_s: float | None = None) -> None:
        """Insert a frame into the maxsize=1 drop-oldest queue without blocking."""
        ts = timestamp_s if timestamp_s is not None else time.time()
        while self._frame_queue.full():
            try:
                self._frame_queue.get_nowait()
                self.dropped_frames += 1
            except queue.Empty:
                break
        try:
            self._frame_queue.put_nowait((ts, frame))
            self.last_frame_monotonic = time.monotonic()
        except queue.Full:
            self.dropped_frames += 1

    def read(self, timeout: float = 1.0) -> Optional[tuple[float, np.ndarray]]:
        try:
            return self._frame_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def queue_size(self) -> int:
        return self._frame_queue.qsize()

    def _open_capture(self) -> cv2.VideoCapture:
        if self._is_webcam and self._webcam_index is not None:
            idx = self._webcam_index
            backends = (
                [("CAP_DSHOW", cv2.CAP_DSHOW), ("CAP_MSMF", cv2.CAP_MSMF), ("CAP_ANY", cv2.CAP_ANY)]
                if sys.platform == "win32"
                else [("CAP_ANY", cv2.CAP_ANY)]
            )
            last_cap: cv2.VideoCapture | None = None
            for bname, bflag in backends:
                cap = cv2.VideoCapture(idx, bflag)
                if cap.isOpened():
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    logger.info("Opened webcam index=%d using backend=%s", idx, bname)
                    self.last_error = None
                    return cap
                cap.release()
                last_cap = cap
            self.last_error = f"Could not open webcam index {idx} on any OpenCV backend"
            return last_cap if last_cap is not None else cv2.VideoCapture(idx)

        if self._is_local_file:
            return cv2.VideoCapture(str(Path(self.source)))
        return cv2.VideoCapture(self.source, cv2.CAP_FFMPEG)

    def _run_loop(self) -> None:
        backoff = self.min_backoff_sec
        sample_interval = 1.0 / self.target_fps

        while not self._stop_event.is_set():
            cap = self._open_capture()
            if not cap.isOpened():
                self.connected = False
                self.reconnect_count += 1
                if not self.last_error:
                    self.last_error = f"Failed to open stream source {self.safe_source}"
                logger.warning(
                    "Stream open failed for %s; reconnecting in %.1fs (attempt %d)",
                    self.safe_source,
                    backoff,
                    self.reconnect_count,
                )
                cap.release()
                self._stop_event.wait(backoff)
                backoff = min(self.max_backoff_sec, backoff * 2.0)
                continue

            self.connected = True
            self.last_error = None
            logger.info("Connected to stream source: %s (target_fps=%.1f)", self.safe_source, self.target_fps)
            backoff = self.min_backoff_sec
            last_emit_mono = 0.0
            last_ok_mono = time.monotonic()

            try:
                while not self._stop_event.is_set():
                    ok, frame = cap.read()
                    now_mono = time.monotonic()

                    if not ok or frame is None:
                        if self._is_local_file:
                            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                            ok_loop, frame_loop = cap.read()
                            if ok_loop and frame_loop is not None:
                                frame = frame_loop
                            else:
                                break
                        else:
                            if (now_mono - last_ok_mono) >= self.watchdog_timeout_sec:
                                logger.warning("Frozen-stream watchdog triggered for %s", self.safe_source)
                            else:
                                logger.warning("Frame read failed for %s; reconnecting", self.safe_source)
                            break

                    last_ok_mono = now_mono
                    if (now_mono - last_emit_mono) >= sample_interval:
                        self.push_frame(frame, time.time())
                        last_emit_mono = now_mono
                    elif self._is_local_file:
                        # Pace local demo MP4 playback smoothly
                        self._stop_event.wait(min(0.02, sample_interval * 0.25))
            finally:
                self.connected = False
                cap.release()

            if not self._stop_event.is_set():
                self.reconnect_count += 1
                self._stop_event.wait(backoff)
                backoff = min(self.max_backoff_sec, backoff * 2.0)
