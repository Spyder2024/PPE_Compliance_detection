"""Mandatory pre-write privacy anonymizer: Gaussian blur on face/head + upper-25% person fallback."""

from __future__ import annotations

from typing import Sequence

import cv2
import numpy as np

from .tracker_engine import Detection

FACE_HEAD_IDS = {1, 2}
FACE_HEAD_NAMES = {"head", "face"}
PERSON_IDS = {0}
PERSON_NAMES = {"person"}


def _ensure_odd(val: int) -> int:
    val = max(3, int(val))
    return val if val % 2 == 1 else val + 1


def _boxes_overlap(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> bool:
    ix1 = max(a[0], b[0])
    iy1 = max(a[1], b[1])
    ix2 = min(a[2], b[2])
    iy2 = min(a[3], b[3])
    return (ix2 > ix1) and (iy2 > iy1)


def _blur_region(
    img: np.ndarray,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    kernel_size: tuple[int, int],
) -> None:
    h, w = img.shape[:2]
    ix1 = max(0, min(w, int(round(x1))))
    iy1 = max(0, min(h, int(round(y1))))
    ix2 = max(0, min(w, int(round(x2))))
    iy2 = max(0, min(h, int(round(y2))))
    if ix2 <= ix1 or iy2 <= iy1:
        return
    roi = img[iy1:iy2, ix1:ix2]
    kx = _ensure_odd(kernel_size[0])
    ky = _ensure_odd(kernel_size[1])
    img[iy1:iy2, ix1:ix2] = cv2.GaussianBlur(roi, (kx, ky), 0)


def anonymize_frame(
    frame: np.ndarray,
    detections: Sequence[Detection],
    kernel_size: tuple[int, int] = (51, 51),
    pad_ratio: float = 0.10,
) -> np.ndarray:
    """Return a privacy-blurred copy of `frame` before disk write or MJPEG streaming.

    1. Blurs every detected `face` (ID 2) and `head` (ID 1) bounding box with 10% padding.
    2. Fallback: for any `person` (ID 0) box lacking an overlapping face/head box, blurs
       the upper 25% of that `person` box.
    """
    output = frame.copy()

    face_head_boxes: list[tuple[float, float, float, float]] = []
    person_boxes: list[tuple[float, float, float, float]] = []

    for det in detections:
        if det.class_id in FACE_HEAD_IDS or det.class_name in FACE_HEAD_NAMES:
            face_head_boxes.append(det.bbox_xyxy)
        elif det.class_id in PERSON_IDS or det.class_name in PERSON_NAMES:
            person_boxes.append(det.bbox_xyxy)

    # 1. Blur all detected face/head boxes with 10% padding
    for x1, y1, x2, y2 in face_head_boxes:
        bw = max(0.0, x2 - x1)
        bh = max(0.0, y2 - y1)
        px = bw * pad_ratio
        py = bh * pad_ratio
        _blur_region(output, x1 - px, y1 - py, x2 + px, y2 + py, kernel_size)

    # 2. Mandatory upper-25% fallback for persons with no overlapping face/head box
    for px1, py1, px2, py2 in person_boxes:
        has_face_or_head = any(
            _boxes_overlap((px1, py1, px2, py2), fh) for fh in face_head_boxes
        )
        if not has_face_or_head:
            top_25_y2 = py1 + 0.25 * max(0.0, py2 - py1)
            _blur_region(output, px1, py1, px2, top_25_y2, kernel_size)

    return output
