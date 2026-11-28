"""On-the-fly Gaussian privacy blur on detected face/head boxes before persisting snapshots."""

from __future__ import annotations

import cv2
import numpy as np

from .tracker_engine import Detection

BLUR_TARGET_CLASSES = {"face", "head"}


def apply_privacy_blur(
    frame: np.ndarray,
    detections: list[Detection],
    kernel_size: tuple[int, int] = (51, 51),
) -> np.ndarray:
    """Return a copy of `frame` with face/head regions Gaussian-blurred."""
    output = frame.copy()
    h, w = output.shape[:2]

    for det in detections:
        if det.class_name not in BLUR_TARGET_CLASSES:
            continue
        x1 = max(0, int(det.xyxy[0]))
        y1 = max(0, int(det.xyxy[1]))
        x2 = min(w, int(det.xyxy[2]))
        y2 = min(h, int(det.xyxy[3]))
        if x2 <= x1 or y2 <= y1:
            continue
        roi = output[y1:y2, x1:x2]
        output[y1:y2, x1:x2] = cv2.GaussianBlur(roi, kernel_size, 0)

    return output
