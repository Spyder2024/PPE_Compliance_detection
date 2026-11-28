#!/usr/bin/env python3
"""Phase 2A: Comprehensive audit of raw PPE datasets in 01_dataset/raw/."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from PIL import Image, UnidentifiedImageError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_ROOT = PROJECT_ROOT / "01_dataset" / "raw"
DEFAULT_REPORT = RAW_ROOT / "audit_report.json"
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}

SH17_DEFAULT_NAMES = {
    0: "person",
    1: "ear",
    2: "ear-mufs",
    3: "face",
    4: "face-guard",
    5: "face-mask",
    6: "foot",
    7: "tool",
    8: "glasses",
    9: "gloves",
    10: "helmet",
    11: "hands",
    12: "head",
    13: "medical-suit",
    14: "shoes",
    15: "safety-suit",
    16: "safety-vest",
}


def _load_original_classes(dataset_dir: Path, manifest_datasets: dict[str, Any]) -> dict[int, str]:
    for filename in ("data.yaml", "sh17.yaml"):
        cfg_path = dataset_dir / filename
        if cfg_path.is_file():
            cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
            names = cfg.get("names")
            if isinstance(names, list):
                return {i: str(n) for i, n in enumerate(names)}
            if isinstance(names, dict):
                return {int(k): str(v) for k, v in sorted(names.items(), key=lambda x: int(x[0]))}
    entry = manifest_datasets.get(dataset_dir.name, {})
    orig_map = entry.get("original_class_mapping")
    if isinstance(orig_map, dict) and orig_map:
        return {int(k): str(v) for k, v in sorted(orig_map.items(), key=lambda x: int(x[0]))}
    if dataset_dir.name == "sh17":
        return dict(SH17_DEFAULT_NAMES)
    return {}


def _expected_label_path(image_path: Path) -> Path:
    parts = list(image_path.parts)
    for idx in range(len(parts) - 1, -1, -1):
        if parts[idx] == "images":
            return Path(*(parts[:idx] + ["labels"] + parts[idx + 1 :])).with_suffix(".txt")
    return image_path.with_suffix(".txt")


def _is_image_corrupt(image_path: Path) -> bool:
    try:
        with Image.open(image_path) as img:
            img.verify()
        return False
    except (UnidentifiedImageError, OSError, ValueError):
        return True


def audit_dataset(dataset_dir: Path, manifest_datasets: dict[str, Any]) -> dict[str, Any]:
    names = _load_original_classes(dataset_dir, manifest_datasets)

    images = sorted(
        p
        for p in dataset_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
    )
    label_files = sorted(
        p
        for label_dir in dataset_dir.rglob("labels")
        if label_dir.is_dir() and not label_dir.is_symlink()
        for p in label_dir.rglob("*.txt")
        if p.is_file()
    )

    label_set = {p.resolve() for p in label_files}
    matched_labels: set[Path] = set()
    missing_labels: list[str] = []
    corrupt_images: list[str] = []

    for img in images:
        if _is_image_corrupt(img):
            corrupt_images.append(img.relative_to(dataset_dir).as_posix())
        lbl = _expected_label_path(img).resolve()
        if lbl in label_set:
            matched_labels.add(lbl)
        else:
            missing_labels.append(img.relative_to(dataset_dir).as_posix())

    orphan_labels = [
        p.relative_to(dataset_dir).as_posix()
        for p in label_files
        if p.resolve() not in matched_labels
    ]

    class_counts: Counter[str] = Counter()
    empty_label_files = 0
    bbox_lines = 0
    polygon_lines = 0
    malformed_lines = 0
    out_of_range_class_ids = 0
    out_of_bounds_coords = 0

    for lbl in label_files:
        text = lbl.read_text(encoding="utf-8", errors="ignore").strip()
        if not text:
            empty_label_files += 1
            continue
        for line in text.splitlines():
            parts = line.strip().split()
            if not parts:
                continue
            if len(parts) < 5:
                malformed_lines += 1
                continue
            try:
                cid = int(float(parts[0]))
                coords = [float(x) for x in parts[1:]]
            except ValueError:
                malformed_lines += 1
                continue

            if len(parts) == 5:
                bbox_lines += 1
            else:
                polygon_lines += 1

            if any(c < 0.0 or c > 1.0 for c in coords):
                out_of_bounds_coords += 1

            if names and cid not in names:
                out_of_range_class_ids += 1
            cls_name = names.get(cid, f"unknown_class_{cid}")
            class_counts[cls_name] += 1

    return {
        "dataset": dataset_dir.name,
        "image_count": len(images),
        "label_count": len(label_files),
        "missing_label_count": len(missing_labels),
        "orphan_label_count": len(orphan_labels),
        "empty_label_files": empty_label_files,
        "corrupt_image_count": len(corrupt_images),
        "corrupt_images_sample": corrupt_images[:10],
        "original_classes": {str(k): v for k, v in sorted(names.items())},
        "annotation_stats": {
            "total_instances": bbox_lines + polygon_lines,
            "bbox_lines_5val": bbox_lines,
            "polygon_lines_gt5val": polygon_lines,
            "malformed_lines": malformed_lines,
            "out_of_range_class_ids": out_of_range_class_ids,
            "out_of_bounds_coords": out_of_bounds_coords,
        },
        "class_distribution": dict(class_counts.most_common()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit raw PPE datasets in 01_dataset/raw/.")
    parser.add_argument("--raw-dir", type=Path, default=RAW_ROOT)
    parser.add_argument("--out", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()

    manifest_path = args.raw_dir / "manifest.json"
    manifest_datasets: dict[str, Any] = {}
    if manifest_path.is_file():
        manifest_datasets = json.loads(manifest_path.read_text(encoding="utf-8")).get("datasets", {})

    reports: dict[str, Any] = {}
    for subdir in sorted(args.raw_dir.iterdir()):
        if not subdir.is_dir() or subdir.name.startswith("."):
            continue
        rep = audit_dataset(subdir, manifest_datasets)
        reports[subdir.name] = rep
        ann = rep["annotation_stats"]
        print(f"\n=== {subdir.name} ===")
        print(
            f"Images: {rep['image_count']} | Labels: {rep['label_count']} | "
            f"Missing: {rep['missing_label_count']} | Orphan: {rep['orphan_label_count']} | "
            f"Empty: {rep['empty_label_files']} | Corrupt: {rep['corrupt_image_count']}"
        )
        print(
            f"BBox(5): {ann['bbox_lines_5val']} | Polygon(>5): {ann['polygon_lines_gt5val']} | "
            f"Malformed: {ann['malformed_lines']} | OOB coords: {ann['out_of_bounds_coords']}"
        )
        for cls_name, cnt in rep["class_distribution"].items():
            print(f"  - {cls_name}: {cnt}")

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_dir": str(args.raw_dir),
        "datasets": reports,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nAudit report written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
