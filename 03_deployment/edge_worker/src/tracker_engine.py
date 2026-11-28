"""YOLO26 + ByteTrack per-stream detection and multi-object tracking wrapper."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np


@dataclass(frozen=True)
class Detection:
    class_id: int
    class_name: str
    confidence: float
    xyxy: tuple[float, float, float, float]
    track_id: Optional[int] = None


class TrackerEngine:
    """Runs YOLO26 with ByteTrack persistence on frames from a single camera stream."""

    def __init__(self, weights_path: str, conf: float = 0.35, imgsz: int = 640) -> None:
        from ultralytics import YOLO

        self.model = YOLO(weights_path)
        self.conf = conf
        self.imgsz = imgsz

    def track_frame(self, frame: np.ndarray) -> list[Detection]:
        results = self.model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            conf=self.conf,
            imgsz=self.imgsz,
            verbose=False,
        )
        if not results:
            return []

        res = results[0]
        names = res.names or {}
        boxes = res.boxes
        if boxes is None or len(boxes) == 0:
            return []

        xyxys = boxes.xyxy.cpu().numpy()
        confs = boxes.conf.cpu().numpy()
        clss = boxes.cls.cpu().numpy().astype(int)
        ids = boxes.id.cpu().numpy().astype(int) if boxes.id is not None else [None] * len(clss)

        detections: list[Detection] = []
        for xyxy, conf, cls_id, tid in zip(xyxys, confs, clss, ids):
            detections.append(
                Detection(
                    class_id=int(cls_id),
                    class_name=str(names.get(int(cls_id), f"class_{cls_id}")),
                    confidence=float(conf),
                    xyxy=(float(xyxy[0]), float(xyxy[1]), float(xyxy[2]), float(xyxy[3])),
                    track_id=int(tid) if tid is not None else None,
                )
            )
        return detections
