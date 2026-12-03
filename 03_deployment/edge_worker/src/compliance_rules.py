"""Deterministic Spatial-Temporal PPE Compliance Engine (v2).

Uses canonical 10-class visibility-gated taxonomy:
  0: person, 1: face, 2: hands, 3: foot, 4: safety_glasses,
  5: apron_coat, 6: gloves, 7: safety_shoes, 8: welding_helmet, 9: earmuffs
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Sequence

import cv2
import numpy as np

from .tracker_engine import Detection

# Anatomical sub-regions of a person box as (y_start_frac, y_end_frac):
#   Head/Face: top 30% (0.00 - 0.30)
#   Torso:     expanded (0.15 - 0.85) so lab coats & workshop aprons below the waist match cleanly
#   Feet:      bottom 25% (0.75 - 1.00)
#   Hands:     full person box (0.00 - 1.00)
ANATOMICAL_ZONES: dict[str, tuple[float, float]] = {
    "safety_glasses": (0.00, 0.30),
    "welding_helmet": (0.00, 0.30),
    "earmuffs": (0.00, 0.30),
    "face": (0.00, 0.30),
    "apron_coat": (0.15, 0.85),
    "gloves": (0.00, 1.00),
    "hands": (0.00, 1.00),
    "safety_shoes": (0.75, 1.00),
    "foot": (0.75, 1.00),
}

PPE_TO_ANCHOR: dict[str, str] = {
    "safety_glasses": "face",
    "welding_helmet": "face",
    "earmuffs": "face",
    "gloves": "hands",
    "safety_shoes": "foot",
    "apron_coat": "torso",
}

MIN_TORSO_PERSON_HEIGHT_PX = 80.0
MIN_PPE_CONF = 0.25
MIN_ANCHOR_CONF = 0.20
MIN_HANDS_ANCHOR_CONF = 0.18
HANDS_HORIZONTAL_PAD_FRAC = 0.15


class ComplianceState(str, Enum):
    COMPLIANT = "COMPLIANT"
    VIOLATION = "VIOLATION"
    NOT_VISIBLE = "NOT_VISIBLE"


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


def compute_min_overlap(
    box_a: tuple[float, float, float, float],
    box_b: tuple[float, float, float, float],
) -> float:
    """Compute Intersection / min(Area(A), Area(B)) for partial-crop/long-coat matching."""
    ix1 = max(box_a[0], box_b[0])
    iy1 = max(box_a[1], box_b[1])
    ix2 = min(box_a[2], box_b[2])
    iy2 = min(box_a[3], box_b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area_a = max(0.0, box_a[2] - box_a[0]) * max(0.0, box_a[3] - box_a[1])
    area_b = max(0.0, box_b[2] - box_b[0]) * max(0.0, box_b[3] - box_b[1])
    denom = min(area_a, area_b)
    return (inter / denom) if denom > 0.0 else 0.0


def anatomical_zone_box(
    person_bbox: tuple[float, float, float, float], ppe_class: str
) -> tuple[float, float, float, float]:
    x1, y1, x2, y2 = person_bbox
    h = max(0.0, y2 - y1)
    yf1, yf2 = ANATOMICAL_ZONES.get(ppe_class, (0.0, 1.0))
    return (x1, y1 + h * yf1, x2, y1 + h * yf2)


class ComplianceRuleEngine:
    """Evaluates per-track PPE compliance with Visibility Gating, Polygon ROI, Anatomical IoA, Hysteresis, and Cooldown."""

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
        edge_margin_px: int = 15,
    ) -> None:
        self.camera_id = camera_id
        self.required_ppe = list(required_ppe)
        self.roi_polygon = [list(pt) for pt in (roi_polygon or [])]
        self.window_sec = float(window_sec)
        self.min_ratio = float(min_ratio)
        self.min_samples = int(min_samples)
        self.ioa_threshold = float(ioa_threshold)
        self.cooldown_sec = float(cooldown_sec)
        self.edge_margin_px = int(edge_margin_px)

        # Key: (camera_id, track_id_str, violation_type) -> deque[(timestamp_s, is_violating)]
        self._windows: dict[tuple[str, str, str], deque[tuple[float, bool]]] = {}
        self._last_alert_ts: dict[tuple[str, str, str], float] = {}

    def is_in_roi(
        self, person_bbox: tuple[float, float, float, float], frame_w: int, frame_h: int
    ) -> bool:
        """Check whether person is inside normalized roi_polygon via foot centroid, body center, or >=30% box overlap."""
        if not self.roi_polygon:
            return True
        poly = np.array(
            [[int(round(pt[0] * frame_w)), int(round(pt[1] * frame_h))] for pt in self.roi_polygon],
            dtype=np.int32,
        )
        px1, py1, px2, py2 = person_bbox
        cx = (px1 + px2) * 0.5
        cy = (py1 + py2) * 0.5
        if cv2.pointPolygonTest(poly, (float(cx), float(py2)), False) >= 0:
            return True
        if cv2.pointPolygonTest(poly, (float(cx), float(cy)), False) >= 0:
            return True
        # Fallback: sample a 3x3 grid over person_bbox; >=30% (>=3/9 points) inside poly counts as inside ROI
        xs = (px1 + (px2 - px1) * f for f in (0.2, 0.5, 0.8))
        ys = [py1 + (py2 - py1) * f for f in (0.2, 0.5, 0.8)]
        inside_pts = sum(
            1
            for x in list(xs)
            for y in ys
            if cv2.pointPolygonTest(poly, (float(x), float(y)), False) >= 0
        )
        return (inside_pts / 9.0) >= 0.30

    def evaluate_item_state(
        self,
        person: Detection,
        req: str,
        detections: Sequence[Detection],
        frame_shape: tuple[int, int] = (1080, 1920),
    ) -> ComplianceState:
        """Evaluate 3-state visibility-gated compliance for one required PPE item."""
        frame_h, frame_w = frame_shape
        px1, py1, px2, py2 = person.bbox_xyxy
        zone = anatomical_zone_box(person.bbox_xyxy, req)

        if req == "apron_coat":
            has_ppe = any(
                d.class_name == "apron_coat"
                and d.conf >= MIN_PPE_CONF
                and compute_min_overlap(d.bbox_xyxy, zone) >= 0.25
                for d in detections
            )
        else:
            has_ppe = any(
                d.class_name == req
                and d.conf >= MIN_PPE_CONF
                and compute_ioa(d.bbox_xyxy, zone) >= self.ioa_threshold
                for d in detections
            )
        if has_ppe:
            return ComplianceState.COMPLIANT

        anchor = PPE_TO_ANCHOR.get(req)
        if anchor == "face":
            face_zone = anatomical_zone_box(person.bbox_xyxy, "face")
            has_anchor = any(
                (d.class_name == "face" or d.class_id == 1)
                and d.conf >= MIN_ANCHOR_CONF
                and compute_ioa(d.bbox_xyxy, face_zone) >= self.ioa_threshold
                for d in detections
            )
            if has_anchor:
                return ComplianceState.VIOLATION
            if py1 <= 5:
                return ComplianceState.NOT_VISIBLE
            return ComplianceState.NOT_VISIBLE

        if anchor == "hands":
            pad_x = max(0.0, px2 - px1) * HANDS_HORIZONTAL_PAD_FRAC
            hands_zone = (
                max(0.0, px1 - pad_x),
                py1,
                min(float(frame_w), px2 + pad_x),
                py2,
            )
            has_anchor = any(
                (d.class_name == "hands" or d.class_id == 2)
                and d.conf >= MIN_HANDS_ANCHOR_CONF
                and compute_ioa(d.bbox_xyxy, hands_zone) >= self.ioa_threshold
                for d in detections
            )
            return ComplianceState.VIOLATION if has_anchor else ComplianceState.NOT_VISIBLE

        if anchor == "foot":
            if py2 >= frame_h - self.edge_margin_px:
                return ComplianceState.NOT_VISIBLE
            foot_zone = anatomical_zone_box(person.bbox_xyxy, "foot")
            has_anchor = any(
                (d.class_name == "foot" or d.class_id == 3)
                and d.conf >= MIN_ANCHOR_CONF
                and compute_ioa(d.bbox_xyxy, foot_zone) >= self.ioa_threshold
                for d in detections
            )
            return ComplianceState.VIOLATION if has_anchor else ComplianceState.NOT_VISIBLE

        if anchor == "torso":
            person_h = max(0.0, py2 - py1)
            torso_mid_y = py1 + 0.50 * person_h
            torso_visible = (
                person_h >= MIN_TORSO_PERSON_HEIGHT_PX
                and torso_mid_y < (frame_h - 10)
            )
            return ComplianceState.VIOLATION if torso_visible else ComplianceState.NOT_VISIBLE

        return ComplianceState.VIOLATION

    def check_person_missing_ppe(
        self,
        person: Detection,
        detections: Sequence[Detection],
        frame_shape: tuple[int, int] = (1080, 1920),
    ) -> list[str]:
        """Return list of missing required PPE items (only where region is visible)."""
        return [
            req
            for req in self.required_ppe
            if self.evaluate_item_state(person, req, detections, frame_shape) == ComplianceState.VIOLATION
        ]

    def evaluate(
        self,
        detections: Sequence[Detection],
        timestamp_s: float,
        frame_shape: tuple[int, int],
    ) -> tuple[list[ConfirmedViolation], dict[str, list[str]]]:
        """Evaluate all tracked persons in a frame using strict logical OR over visible regions.

        Returns:
            (confirmed_violations, per_track_missing_map)
        """
        frame_h, frame_w = frame_shape
        persons = [
            d
            for d in detections
            if (d.class_id == 0 or d.class_name == "person")
            and d.track_id is not None
            and d.conf >= MIN_ANCHOR_CONF
        ]

        confirmed: list[ConfirmedViolation] = []
        per_track_missing: dict[str, list[str]] = {}

        for person in persons:
            track_label = f"Track_{person.track_id}"
            if not self.is_in_roi(person.bbox_xyxy, frame_w, frame_h):
                continue

            missing_now: list[str] = []

            for req in self.required_ppe:
                state = self.evaluate_item_state(person, req, detections, frame_shape)
                if state == ComplianceState.NOT_VISIBLE:
                    # Pause sampling on occlusion/crop so it never triggers or skews hysteresis
                    continue

                is_violating = state == ComplianceState.VIOLATION
                if is_violating:
                    missing_now.append(req)

                vtype = f"missing_{req}"
                key = (self.camera_id, track_label, vtype)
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
                        severity = "CRITICAL" if req in {"welding_helmet", "safety_glasses"} else "WARNING"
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

            per_track_missing[track_label] = missing_now

        return confirmed, per_track_missing
