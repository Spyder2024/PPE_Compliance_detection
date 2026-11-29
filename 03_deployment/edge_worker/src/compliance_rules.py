"""Deterministic Spatial-Temporal PPE Compliance Engine.

Uses canonical 12-class taxonomy:
  0: person, 1: head, 2: face, 3: hands, 4: foot, 5: safety_glasses,
  6: gloves, 7: safety_shoes, 8: apron_coat, 9: helmet, 10: earmuffs, 11: no_apron
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Iterable, Sequence

import cv2
import numpy as np

from .tracker_engine import Detection

# Anatomical sub-regions of a person box as (y_start_frac, y_end_frac):
#   Head/Face: top 25% (0.00 - 0.25)
#   Torso:     middle 45% (0.25 - 0.70)
#   Feet:      bottom 20% (0.80 - 1.00)
#   Hands:     arms/hands band (0.25 - 0.80)
ANATOMICAL_ZONES: dict[str, tuple[float, float]] = {
    "safety_glasses": (0.00, 0.25),
    "helmet": (0.00, 0.25),
    "earmuffs": (0.00, 0.25),
    "apron_coat": (0.25, 0.70),
    "no_apron": (0.25, 0.70),
    "gloves": (0.25, 0.80),
    "safety_shoes": (0.80, 1.00),
}

EXPLICIT_NEGATIVE_FOR: dict[str, str] = {
    "apron_coat": "no_apron",
}


@dataclass(frozen=True)
class ConfirmedViolation:
    camera_id: str
    track_id: str
    violation_type: str
    confidence: float
    duration_sec: float
    hysteresis_ratio: float
    person_bbox: tuple[float, float, float, float]
    severity: str = "WARNING"


def compute_ioa(
    ppe_box: tuple[float, float, float, float],
    zone_box: tuple[float, float, float, float],
) -> float:
    """Compute Intersection-over-Area: Area(ppe ∩ zone) / Area(ppe)."""
    ix1 = max(ppe_box[0], zone_box[0])
    iy1 = max(ppe_box[1], zone_box[1])
    ix2 = min(ppe_box[2], zone_box[2])
    iy2 = min(ppe_box[3], zone_box[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    ppe_area = max(0.0, ppe_box[2] - ppe_box[0]) * max(0.0, ppe_box[3] - ppe_box[1])
    return (inter / ppe_area) if ppe_area > 0.0 else 0.0


def anatomical_zone_box(
    person_bbox: tuple[float, float, float, float], ppe_class: str
) -> tuple[float, float, float, float]:
    x1, y1, x2, y2 = person_bbox
    h = max(0.0, y2 - y1)
    yf1, yf2 = ANATOMICAL_ZONES.get(ppe_class, (0.0, 1.0))
    return (x1, y1 + h * yf1, x2, y1 + h * yf2)


class ComplianceRuleEngine:
    """Evaluates per-track PPE compliance with Polygon ROI, Anatomical IoA, Hysteresis, and Cooldown."""

    def __init__(
        self,
        camera_id: str,
        required_ppe: Iterable[str],
        roi_polygon: Sequence[Sequence[float]] | None = None,
        window_sec: float = 2.0,
        min_ratio: float = 0.75,
        min_samples: int = 4,
        ioa_threshold: float = 0.30,
        cooldown_sec: float = 60.0,
    ) -> None:
        self.camera_id = camera_id
        self.required_ppe = list(required_ppe)
        self.roi_polygon = [list(pt) for pt in (roi_polygon or [])]
        self.window_sec = float(window_sec)
        self.min_ratio = float(min_ratio)
        self.min_samples = int(min_samples)
        self.ioa_threshold = float(ioa_threshold)
        self.cooldown_sec = float(cooldown_sec)

        # Key: (camera_id, track_id_str, violation_type) -> deque[(timestamp_s, is_violating)]
        self._windows: dict[tuple[str, str, str], deque[tuple[float, bool]]] = {}
        self._last_alert_ts: dict[tuple[str, str, str], float] = {}

    def is_in_roi(
        self, person_bbox: tuple[float, float, float, float], frame_w: int, frame_h: int
    ) -> bool:
        """Check whether person foot centroid (cx, y2) is inside normalized roi_polygon."""
        if not self.roi_polygon:
            return True
        poly = np.array(
            [[int(round(pt[0] * frame_w)), int(round(pt[1] * frame_h))] for pt in self.roi_polygon],
            dtype=np.int32,
        )
        foot_cx = (person_bbox[0] + person_bbox[2]) * 0.5
        foot_y2 = person_bbox[3]
        return cv2.pointPolygonTest(poly, (float(foot_cx), float(foot_y2)), False) >= 0

    def check_person_missing_ppe(
        self, person: Detection, detections: Sequence[Detection]
    ) -> list[str]:
        """Return list of missing required PPE items for a single person using Anatomical IoA."""
        missing: list[str] = []
        for req in self.required_ppe:
            zone = anatomical_zone_box(person.bbox_xyxy, req)
            has_ppe = any(
                d.class_name == req and compute_ioa(d.bbox_xyxy, zone) >= self.ioa_threshold
                for d in detections
            )
            if has_ppe:
                continue

            # If explicit negative class exists (e.g. no_apron), it reinforces missing status
            neg_cls = EXPLICIT_NEGATIVE_FOR.get(req)
            if neg_cls:
                neg_zone = anatomical_zone_box(person.bbox_xyxy, neg_cls)
                _explicit_neg = any(
                    d.class_name == neg_cls and compute_ioa(d.bbox_xyxy, neg_zone) >= self.ioa_threshold
                    for d in detections
                )
                if _explicit_neg or not has_ppe:
                    missing.append(req)
            else:
                missing.append(req)
        return missing

    def evaluate(
        self,
        detections: Sequence[Detection],
        timestamp_s: float,
        frame_shape: tuple[int, int],
    ) -> tuple[list[ConfirmedViolation], dict[str, list[str]]]:
        """Evaluate all tracked persons in a frame.

        Returns:
            (confirmed_violations, per_track_missing_map)
        """
        frame_h, frame_w = frame_shape
        persons = [
            d
            for d in detections
            if (d.class_id == 0 or d.class_name == "person") and d.track_id is not None
        ]

        confirmed: list[ConfirmedViolation] = []
        per_track_missing: dict[str, list[str]] = {}

        for person in persons:
            track_label = f"Track_{person.track_id}"
            if not self.is_in_roi(person.bbox_xyxy, frame_w, frame_h):
                continue

            missing_now = self.check_person_missing_ppe(person, detections)
            per_track_missing[track_label] = missing_now
            missing_set = set(missing_now)

            for req in self.required_ppe:
                vtype = f"missing_{req}"
                key = (self.camera_id, track_label, vtype)
                is_violating = req in missing_set

                buf = self._windows.setdefault(key, deque())
                buf.append((timestamp_s, is_violating))
                while buf and (timestamp_s - buf[0][0]) > self.window_sec:
                    buf.popleft()

                if len(buf) < self.min_samples:
                    continue

                span = buf[-1][0] - buf[0][0]
                ratio = sum(1 for _, flag in buf if flag) / len(buf)

                if span >= (self.window_sec * 0.5) and ratio >= self.min_ratio and is_violating:
                    last_ts = self._last_alert_ts.get(key, -1e12)
                    if (timestamp_s - last_ts) >= self.cooldown_sec:
                        self._last_alert_ts[key] = timestamp_s
                        severity = "CRITICAL" if req in {"helmet", "safety_glasses"} else "WARNING"
                        confirmed.append(
                            ConfirmedViolation(
                                camera_id=self.camera_id,
                                track_id=track_label,
                                violation_type=vtype,
                                confidence=round(person.conf, 4),
                                duration_sec=round(max(span, 0.1), 2),
                                hysteresis_ratio=round(ratio, 3),
                                person_bbox=person.bbox_xyxy,
                                severity=severity,
                            )
                        )

        return confirmed, per_track_missing
