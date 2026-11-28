#!/usr/bin/env python3
"""Audit staged raw PPE datasets under 01_dataset/raw/ for counts and class distributions."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_ROOT = PROJECT_ROOT / "01_dataset" / "raw"
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}


def _load_names(dataset_dir: Path) -> dict[int, str]:
    for filename in ("data.yaml", "sh17.yaml"):
        cfg_path = dataset_dir / filename
        if cfg_path.is_file():
            cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
            names = cfg.get("names")
            if isinstance(names, list):
                return {i: str(n) for i, n in enumerate(names)}
            if isinstance(names, dict):
                return {int(k): str(v) for k, v in names.items()}
    return {}


def audit_dataset(dataset_dir: Path) -> dict[str, Any]:
    names = _load_names(dataset_dir)
    images = [
        p
        for p in dataset_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
    ]
    label_files = [
        p
        for label_dir in dataset_dir.rglob("labels")
        if label_dir.is_dir()
        for p in label_dir.rglob("*.txt")
        if p.is_file()
    ]

    class_counts: Counter[str] = Counter()
    empty_labels = 0
    malformed_lines = 0

    for lbl in label_files:
        text = lbl.read_text(encoding="utf-8", errors="ignore").strip()
        if not text:
            empty_labels += 1
            continue
        for line in text.splitlines():
            parts = line.strip().split()
            if len(parts) < 5:
                malformed_lines += 1
                continue
            try:
                cid = int(float(parts[0]))
            except ValueError:
                malformed_lines += 1
                continue
            class_counts[names.get(cid, f"class_{cid}")] += 1

    return {
        "dataset": dataset_dir.name,
        "images": len(images),
        "label_files": len(label_files),
        "empty_label_files": empty_labels,
        "malformed_lines": malformed_lines,
        "total_boxes": sum(class_counts.values()),
        "class_distribution": dict(class_counts.most_common()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect image/label counts and class distributions in 01_dataset/raw/."
    )
    parser.add_argument("--raw-dir", type=Path, default=RAW_ROOT)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    if not args.raw_dir.is_dir():
        print(f"Raw dataset directory not found: {args.raw_dir}")
        return 1

    results = []
    for subdir in sorted(args.raw_dir.iterdir()):
        if not subdir.is_dir() or subdir.name.startswith("."):
            continue
        report = audit_dataset(subdir)
        results.append(report)
        print(f"\n=== {report['dataset']} ===")
        print(
            f"Images: {report['images']} | Labels: {report['label_files']} | "
            f"Empty labels: {report['empty_label_files']} | Boxes: {report['total_boxes']}"
        )
        for cls_name, count in report["class_distribution"].items():
            print(f"  - {cls_name}: {count}")

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(f"\nSaved audit report to {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
