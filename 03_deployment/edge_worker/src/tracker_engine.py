"""Lazy-loading YOLO26 + ByteTrack per-stream detection & tracking wrapper.

Importing this module never initializes CUDA or loads PyTorch weights until track_frame() is called.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np

logger = logging.getLogger("edge_worker.tracker")

CANONICAL_CLASSES: dict[int, str] = {
    0: "person",
    1: "face",
    2: "hands",
    3: "foot",
    4: "safety_glasses",
    5: "apron_coat",
    6: "gloves",
    7: "safety_shoes",
    8: "welding_helmet",
    9: "earmuffs",
}


@dataclass(frozen=True)
class Detection:
    class_id: int
    class_name: str
    conf: float
    bbox_xyxy: tuple[float, float, float, float]
    track_id: Optional[int] = None


class PPETrackerEngine:
    """Independent per-camera Ultralytics YOLO26 + ByteTrack engine with lazy weight loading."""

    def __init__(
        self,
        weights_path: str | None = None,
        conf: float = 0.35,
        imgsz: int = 640,
        device: str | int | None = None,
        tracker_cfg: str = "bytetrack.yaml",
    ) -> None:
        self.weights_path = weights_path or os.environ.get(
            "MODEL_WEIGHTS_PATH", "/app/weights/universal_best.pt"
        )
        self.conf = conf
        self.imgsz = imgsz
        self.device = device
        self.tracker_cfg = tracker_cfg
        self._model: Any = None
        self.model_name: str = Path(self.weights_path).name
        self.num_classes: int = len(CANONICAL_CLASSES)

    def _ensure_loaded(self) -> Any:
        if self._model is None:
            from ultralytics import YOLO

            wp = Path(self.weights_path)
            mtime_iso = (
                datetime.fromtimestamp(wp.stat().st_mtime, tz=timezone.utc).isoformat()
                if wp.is_file()
                else "missing"
            )
            self._model = YOLO(self.weights_path, task="detect")
            names = getattr(self._model, "names", None) or CANONICAL_CLASSES
            self.model_name = wp.name
            self.num_classes = len(names)
            logger.info(
                "Loaded YOLO weights=%s | mtime=%s | num_classes=%d | names=%s",
                wp.name,
                mtime_iso,
                self.num_classes,
                names,
            )
        return self._model

    def track_frame(self, frame: np.ndarray) -> list[Detection]:
        model = self._ensure_loaded()
        kwargs: dict[str, Any] = {
            "persist": True,
            "tracker": self.tracker_cfg,
            "conf": self.conf,
            "imgsz": self.imgsz,
            "verbose": False,
        }
        if self.device is not None:
            kwargs["device"] = self.device

        results = model.track(frame, **kwargs)
        if not results:
            return []

        res = results[0]
        names = getattr(res, "names", None) or getattr(model, "names", None) or CANONICAL_CLASSES
        boxes = res.boxes
        if boxes is None or len(boxes) == 0:
            return []

        xyxys = boxes.xyxy.cpu().numpy()
        confs = boxes.conf.cpu().numpy()
        clss = boxes.cls.cpu().numpy().astype(int)
        ids = (
            boxes.id.cpu().numpy().astype(int)
            if boxes.id is not None
            else [None] * len(clss)
        )

        detections: list[Detection] = []
        for xyxy, conf_val, cid, tid in zip(xyxys, confs, clss, ids):
            cid_int = int(cid)
            cname = str(names.get(cid_int, CANONICAL_CLASSES.get(cid_int, f"class_{cid_int}")))
            detections.append(
                Detection(
                    class_id=cid_int,
                    class_name=cname,
                    conf=float(conf_val),
                    bbox_xyxy=(float(xyxy[0]), float(xyxy[1]), float(xyxy[2]), float(xyxy[3])),
                    track_id=int(tid) if tid is not None else None,
                )
            )
        return detections
