"""Threaded RTSP frame grabber with drop-oldest maxsize=1 buffer and auto-reconnect."""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)


class RTSPReader:
    """Continuously reads RTSP frames on a daemon thread, keeping only the latest frame."""

    def __init__(self, rtsp_url: str, reconnect_delay_sec: float = 3.0) -> None:
        self.rtsp_url = rtsp_url
        self.reconnect_delay_sec = reconnect_delay_sec
        self._frame_queue: queue.Queue[tuple[float, np.ndarray]] = queue.Queue(maxsize=1)
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)

    def read(self, timeout: float = 1.0) -> Optional[tuple[float, np.ndarray]]:
        try:
            return self._frame_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def _put_drop_oldest(self, item: tuple[float, np.ndarray]) -> None:
        while self._frame_queue.full():
            try:
                self._frame_queue.get_nowait()
            except queue.Empty:
                break
        try:
            self._frame_queue.put_nowait(item)
        except queue.Full:
            pass

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            cap = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
            if not cap.isOpened():
                logger.warning("RTSP open failed for %s; retrying in %.1fs", self.rtsp_url, self.reconnect_delay_sec)
                cap.release()
                self._stop_event.wait(self.reconnect_delay_sec)
                continue

            logger.info("Connected to RTSP stream: %s", self.rtsp_url)
            try:
                while not self._stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        logger.warning("RTSP frame read failed for %s; reconnecting...", self.rtsp_url)
                        break
                    self._put_drop_oldest((time.time(), frame))
            finally:
                cap.release()
            self._stop_event.wait(self.reconnect_delay_sec)
