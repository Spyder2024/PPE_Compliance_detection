#!/usr/bin/env python3
"""Evaluate YOLO26 weights on in-distribution test split and Apd 300 OOD benchmark."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORTS_DIR = PROJECT_ROOT / "02_model_training" / "reports"
DEFAULT_DATA = PROJECT_ROOT / "01_dataset" / "merged" / "data.yaml"
DEFAULT_OOD_DATA = PROJECT_ROOT / "01_dataset" / "ood_benchmark" / "data.yaml"


def _run_eval(weights: Path, data_yaml: Path, split: str, tag: str) -> dict[str, Any]:
    from ultralytics import YOLO

    model = YOLO(str(weights))
    metrics = model.val(
        data=str(data_yaml),
        split=split,
        imgsz=640,
        plots=True,
        project=str(REPORTS_DIR / "eval_runs"),
        name=tag,
        exist_ok=True,
    )

    names = getattr(metrics, "names", {}) or {}
    per_class: list[dict[str, Any]] = []
    box = metrics.box
    for idx, cls_id in enumerate(getattr(box, "ap_class_index", [])):
        p, r, ap50, ap50_95 = box.class_result(idx)
        f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0
        per_class.append(
            {
                "class_id": int(cls_id),
                "class_name": str(names.get(int(cls_id), f"class_{cls_id}")),
                "precision": round(float(p), 4),
                "recall": round(float(r), 4),
                "f1": round(float(f1), 4),
                "map50": round(float(ap50), 4),
                "map50_95": round(float(ap50_95), 4),
            }
        )

    summary = {
        "tag": tag,
        "weights": str(weights),
        "data_yaml": str(data_yaml),
        "split": split,
        "map50": round(float(box.map50), 4),
        "map50_95": round(float(box.map), 4),
        "mean_precision": round(float(box.mp), 4),
        "mean_recall": round(float(box.mr), 4),
        "per_class": per_class,
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = REPORTS_DIR / f"{tag}_metrics.json"
    json_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    csv_path = REPORTS_DIR / f"{tag}_per_class.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["class_id", "class_name", "precision", "recall", "f1", "map50", "map50_95"],
        )
        writer.writeheader()
        writer.writerows(per_class)

    cm_src = Path(metrics.save_dir) / "confusion_matrix_normalized.png"
    if cm_src.is_file():
        shutil.copy2(cm_src, REPORTS_DIR / f"{tag}_confusion_matrix.png")

    print(
        f"[EVAL:{tag}] mAP@0.5={summary['map50']:.4f} | mAP@0.5:0.95={summary['map50_95']:.4f} "
        f"| P={summary['mean_precision']:.4f} | R={summary['mean_recall']:.4f}"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate YOLO26 checkpoint and Apd 300 OOD benchmark.")
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--split", type=str, default="test")
    parser.add_argument("--ood-data", type=Path, default=DEFAULT_OOD_DATA)
    args = parser.parse_args()

    if not args.weights.is_file():
        raise FileNotFoundError(f"Weights not found: {args.weights}")

    if args.data.is_file():
        _run_eval(args.weights, args.data, args.split, tag="in_dist_test")
    else:
        print(f"[SKIP] In-distribution data.yaml not found: {args.data}")

    if args.ood_data.is_file():
        _run_eval(args.weights, args.ood_data, "test", tag="apd300_ood")
    else:
        print(f"[SKIP] Apd 300 OOD data.yaml not found: {args.ood_data}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
