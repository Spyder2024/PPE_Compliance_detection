#!/usr/bin/env python3
"""Ablation study comparing:
  1) Raw single-frame YOLO alerts
  2) 15-frame consecutive counter
  3) Anatomical IoA (Head/Torso/Hands/Feet) + Polygon ROI + 2.0s 75% sliding-window hysteresis
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORTS_DIR = PROJECT_ROOT / "02_model_training" / "reports"


@dataclass
class FrameSample:
    timestamp_s: float
    track_id: int
    raw_violation: bool
    anatomical_ioa_violation: bool
    ground_truth_violation: bool


def _evaluate_binary(preds: list[bool], truth: list[bool]) -> dict[str, float]:
    tp = sum(1 for p, t in zip(preds, truth) if p and t)
    fp = sum(1 for p, t in zip(preds, truth) if p and not t)
    fn = sum(1 for p, t in zip(preds, truth) if not p and t)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def run_ablation(samples: list[FrameSample], window_sec: float = 2.0, threshold: float = 0.75) -> list[dict[str, Any]]:
    truth = [s.ground_truth_violation for s in samples]

    # Variant 1: Raw YOLO
    raw_preds = [s.raw_violation for s in samples]

    # Variant 2: 15-frame consecutive counter per track
    consec_counts: dict[int, int] = {}
    consec_preds: list[bool] = []
    for s in samples:
        if s.raw_violation:
            consec_counts[s.track_id] = consec_counts.get(s.track_id, 0) + 1
        else:
            consec_counts[s.track_id] = 0
        consec_preds.append(consec_counts[s.track_id] >= 15)

    # Variant 3: Anatomical IoA + 2.0s 75% sliding-window hysteresis
    windows: dict[int, deque[tuple[float, bool]]] = {}
    hyst_preds: list[bool] = []
    for s in samples:
        buf = windows.setdefault(s.track_id, deque())
        buf.append((s.timestamp_s, s.anatomical_ioa_violation))
        while buf and (s.timestamp_s - buf[0][0]) > window_sec:
            buf.popleft()
        ratio = sum(1 for _, v in buf if v) / len(buf) if buf else 0.0
        span = (buf[-1][0] - buf[0][0]) if len(buf) >= 2 else 0.0
        hyst_preds.append(span >= window_sec * 0.5 and ratio >= threshold)

    return [
        {"variant": "raw_yolo", **_evaluate_binary(raw_preds, truth)},
        {"variant": "consecutive_15_frames", **_evaluate_binary(consec_preds, truth)},
        {"variant": "anatomical_ioa_2s_75pct_hysteresis", **_evaluate_binary(hyst_preds, truth)},
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run PPE compliance temporal/spatial ablation study.")
    parser.add_argument("--input-json", type=Path, default=None, help="JSON list of FrameSample dicts.")
    parser.add_argument("--weights", type=Path, default=None, help="Optional weights path for metadata.")
    parser.add_argument("--out-csv", type=Path, default=REPORTS_DIR / "ablation_results.csv")
    args = parser.parse_args()

    if args.input_json and args.input_json.is_file():
        raw_items = json.loads(args.input_json.read_text(encoding="utf-8"))
        samples = [FrameSample(**item) for item in raw_items]
    else:
        print("[INFO] No --input-json provided; running dry-run synthetic verification sequence.")
        samples = [
            FrameSample(
                timestamp_s=i * 0.2,
                track_id=1,
                raw_violation=(i % 7 == 0) or (i >= 20),
                anatomical_ioa_violation=(i >= 20),
                ground_truth_violation=(i >= 20),
            )
            for i in range(60)
        ]

    rows = run_ablation(samples)
    args.out_csv.parent.mkdir(parents=True, exist_ok=True)
    with args.out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["variant", "tp", "fp", "fn", "precision", "recall", "f1"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"Ablation results written to {args.out_csv}")
    for row in rows:
        print(f"  {row['variant']:36s} | P={row['precision']:.4f} R={row['recall']:.4f} F1={row['f1']:.4f} FP={row['fp']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
