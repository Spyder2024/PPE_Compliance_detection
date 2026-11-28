"""Anatomical IoA (Head/Torso/Hands/Feet) + Polygon ROI + 2.0s 75% Sliding-Window Hysteresis."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Iterable

import cv2
import numpy as np

from .tracker_engine import Detection

# Anatomical sub-regions of a person box: (y_start_frac, y_end_frac)
ANATOMICAL_ZONES: dict[str, tuple[float, float]] = {
    "helmet": (0.00, 0.30),          # Head
    "safety_glasses": (0.05, 0.30),  # Head / Face
    "face_mask": (0.08, 0.32),       # Head / Face
    "ear_muffs": (0.05, 0.30),       # Head
    "safety_vest": (0.20, 0.70),     # Torso
    "lab_coat": (0.18, 0.85),        # Torso / Upper legs
    "gloves": (0.30, 0.80),          # Hands / Arms
    "safety_shoes": (0.75, 1.00),    # Feet
}


@dataclass(frozen=True)
class ViolationEvent:
    track_id: int
    person_xyxy: tuple[float, float, float, float]
    missing_ppe: list[str]
    confidence: float
    hysteresis_ratio: float


def intersection_over_area(
    ppe_box: tuple[float, float, float, float],
    zone_box: tuple[float, float, float, float],
) -> float:
    """Compute IoA = Area(ppe ∩ zone) / Area(ppe)."""
    ix1 = max(ppe_box[0], zone_box[0])
    iy1 = max(ppe_box[1], zone_box[1])
    ix2 = min(ppe_box[2], zone_box[2])
    iy2 = min(ppe_box[3], zone_box[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    ppe_area = max(0.0, ppe_box[2] - ppe_box[0]) * max(0.0, ppe_box[3] - ppe_box[1])
    return (inter / ppe_area) if ppe_area > 0.0 else 0.0


def anatomical_subbox(
    person_xyxy: tuple[float, float, float, float], ppe_class: str
) -> tuple[float, float, float, float]:
    x1, y1, x2, y2 = person_xyxy
    h = y2 - y1
    yf1, yf2 = ANATOMICAL_ZONES.get(ppe_class, (0.0, 1.0))
    return (x1, y1 + h * yf1, x2, y1 + h * yf2)


class ComplianceRuleEngine:
    """Evaluates per-track PPE compliance inside a polygon hazard ROI with temporal hysteresis."""

    def __init__(
        self,
        required_ppe: Iterable[str],
        roi_polygon_norm: list[list[float]],
        window_sec: float = 2.0,
        violation_ratio: float = 0.75,
        ioa_threshold: float = 0.35,
        cooldown_sec: float = 30.0,
    ) -> None:
        self.required_ppe = list(required_ppe)
        self.roi_polygon_norm = roi_polygon_norm
        self.window_sec = window_sec
        self.violation_ratio = violation_ratio
        self.ioa_threshold = ioa_threshold
        self.cooldown_sec = cooldown_sec
        self._history: dict[int, deque[tuple[float, list[str]]]] = {}
        self._last_alert_ts: dict[int, float] = {}

    def _in_hazard_roi(
        self, person_xyxy: tuple[float, float, float, float], frame_w: int, frame_h: int
    ) -> bool:
        if not self.roi_polygon_norm:
            return True
        poly = np.array(
            [[int(pt[0] * frame_w), int(pt[1] * frame_h)] for pt in self.roi_polygon_norm],
            dtype=np.int32,
        )
        # Foot-center point of the person bounding box
        cx = (person_xyxy[0] + person_xyxy[2]) * 0.5
        cy = person_xyxy[3]
        return cv2.pointPolygonTest(poly, (cx, cy), False) >= 0

    def evaluate(
        self,
        detections: list[Detection],
        timestamp_s: float,
        frame_shape: tuple[int, int],
    ) -> list[ViolationEvent]:
        frame_h, frame_w = frame_shape
        persons = [d for d in detections if d.class_name == "person" and d.track_id is not None]
        ppe_items = [d for d in detections if d.class_name in self.required_ppe]

        events: list[ViolationEvent] = []
        for person in persons:
            assert person.track_id is not None
            if not self._in_hazard_roi(person.xyxy, frame_w, frame_h):
                continue

            missing: list[str] = []
            for req in self.required_ppe:
                zone = anatomical_subbox(person.xyxy, req)
                matched = any(
                    intersection_over_area(item.xyxy, zone) >= self.ioa_threshold
                    for item in ppe_items
                    if item.class_name == req
                )
                if not matched:
                    missing.append(req)

            buf = self._history.setdefault(person.track_id, deque())
            buf.append((timestamp_s, missing))
            while buf and (timestamp_s - buf[0][0]) > self.window_sec:
                buf.popleft()

            span = (buf[-1][0] - buf[0][0]) if len(buf) >= 2 else 0.0
            viol_frames = sum(1 for _, m in buf if len(m) > 0)
            ratio = viol_frames / len(buf) if buf else 0.0

            if span >= self.window_sec * 0.5 and ratio >= self.violation_ratio and missing:
                last_ts = self._last_alert_ts.get(person.track_id, -1e9)
                if (timestamp_s - last_ts) >= self.cooldown_sec:
                    self._last_alert_ts[person.track_id] = timestamp_s
                    events.append(
                        ViolationEvent(
                            track_id=person.track_id,
                            person_xyxy=person.xyxy,
                            missing_ppe=missing,
                            confidence=person.confidence,
                            hysteresis_ratio=round(ratio, 3),
                        )
                    )
        return events
