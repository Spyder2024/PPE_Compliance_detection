#!/usr/bin/env python3
"""Phase 2C: Sanitize, remap, subsample, deduplicate, and stratified-merge PPE datasets."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from PIL import Image, UnidentifiedImageError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_ROOT = PROJECT_ROOT / "01_dataset"
DEFAULT_CONFIG = DATASET_ROOT / "configs" / "class_mapping.yaml"
DEFAULT_RAW = DATASET_ROOT / "raw"
DEFAULT_MERGED = DATASET_ROOT / "merged"
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}

MIN_BOX_DIM = 0.002
DUP_IOU_THRESHOLD = 0.95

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


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_image_valid(path: Path) -> bool:
    try:
        with Image.open(path) as img:
            img.verify()
        return True
    except (UnidentifiedImageError, OSError, ValueError):
        return False


def _load_source_names(dataset_dir: Path) -> dict[int, str]:
    for filename in ("data.yaml", "sh17.yaml"):
        cfg_path = dataset_dir / filename
        if cfg_path.is_file():
            cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
            names = cfg.get("names")
            if isinstance(names, list):
                return {i: str(n) for i, n in enumerate(names)}
            if isinstance(names, dict):
                return {int(k): str(v) for k, v in names.items()}
    if dataset_dir.name == "sh17":
        return dict(SH17_DEFAULT_NAMES)
    return {}


def _find_label_for_image(image_path: Path) -> Path | None:
    parts = list(image_path.parts)
    for idx in range(len(parts) - 1, -1, -1):
        if parts[idx] == "images":
            candidate = Path(*(parts[:idx] + ["labels"] + parts[idx + 1 :])).with_suffix(".txt")
            if candidate.is_file():
                return candidate
    sibling = image_path.with_suffix(".txt")
    return sibling if sibling.is_file() else None


def _box_iou_xywh(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ax1, ay1 = a[0] - a[2] / 2.0, a[1] - a[3] / 2.0
    ax2, ay2 = a[0] + a[2] / 2.0, a[1] + a[3] / 2.0
    bx1, by1 = b[0] - b[2] / 2.0, b[1] - b[3] / 2.0
    bx2, by2 = b[0] + b[2] / 2.0, b[1] + b[3] / 2.0

    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return (inter / union) if union > 0.0 else 0.0


def _parse_and_sanitize_label(
    label_path: Path,
    source_names: dict[int, str],
    remap_lower: dict[str, str | None],
    canonical_name_to_id: dict[str, int],
    stats: dict[str, Any],
) -> list[tuple[int, float, float, float, float]]:
    raw_boxes: list[tuple[int, float, float, float, float]] = []

    for raw_line in label_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = raw_line.strip().split()
        if len(parts) < 5:
            if parts:
                stats["malformed_lines_dropped"] += 1
            continue
        try:
            src_id = int(float(parts[0]))
            vals = [float(x) for x in parts[1:]]
        except ValueError:
            stats["malformed_lines_dropped"] += 1
            continue

        src_name = source_names.get(src_id)
        if src_name is None:
            stats["unmapped_class_drops"][f"id_{src_id}"] += 1
            continue

        target_name = remap_lower.get(src_name.strip().lower())
        if not target_name or target_name not in canonical_name_to_id:
            stats["dropped_class_counts"][src_name] += 1
            continue

        if len(vals) == 4:
            cx, cy, w, h = vals
            x1, y1 = cx - w / 2.0, cy - h / 2.0
            x2, y2 = cx + w / 2.0, cy + h / 2.0
        else:
            # Polygon (>5 values total -> >=4 coord values): convert to tight axis-aligned box
            xs = vals[0::2]
            ys = vals[1::2]
            if not xs or not ys:
                stats["malformed_lines_dropped"] += 1
                continue
            x1, x2 = min(xs), max(xs)
            y1, y2 = min(ys), max(ys)
            stats["polygons_converted"] += 1

        # Strictly clip to [0.0, 1.0]
        x1 = min(max(x1, 0.0), 1.0)
        y1 = min(max(y1, 0.0), 1.0)
        x2 = min(max(x2, 0.0), 1.0)
        y2 = min(max(y2, 0.0), 1.0)
        w = x2 - x1
        h = y2 - y1
        if w <= MIN_BOX_DIM or h <= MIN_BOX_DIM:
            stats["degenerate_boxes_dropped"] += 1
            continue

        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0
        raw_boxes.append((canonical_name_to_id[target_name], cx, cy, w, h))

    # Deduplicate overlapping boxes (IoU > 0.95, same class)
    deduped: list[tuple[int, float, float, float, float]] = []
    for box in raw_boxes:
        cls_id, cx, cy, w, h = box
        is_dup = any(
            existing[0] == cls_id and _box_iou_xywh((cx, cy, w, h), existing[1:]) > DUP_IOU_THRESHOLD
            for existing in deduped
        )
        if is_dup:
            stats["duplicate_boxes_removed"] += 1
            continue
        deduped.append(box)
    return deduped


def _safe_stem(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "img"


def _clear_merged_splits(merged_dir: Path) -> None:
    for sub in ("images", "labels"):
        for split in ("train", "val", "test"):
            target = merged_dir / sub / split
            if target.is_dir():
                for child in target.iterdir():
                    if child.name == ".gitkeep":
                        continue
                    if child.is_file():
                        child.unlink()
            else:
                target.mkdir(parents=True, exist_ok=True)


def merge_datasets(config_path: Path, raw_dir: Path, merged_dir: Path) -> dict[str, Any]:
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    canonical_classes: dict[int, str] = {int(k): str(v) for k, v in cfg["canonical_classes"].items()}
    canonical_name_to_id = {v: k for k, v in canonical_classes.items()}
    ratios = cfg.get("split_ratios", {"train": 0.80, "val": 0.10, "test": 0.10})
    seed = int(cfg.get("seed", 42))
    rng = random.Random(seed)

    _clear_merged_splits(merged_dir)

    seen_hashes: set[str] = set()
    used_filenames: set[str] = set()
    source_provenance: dict[str, dict[str, str]] = {}

    global_stats: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "split_ratios": ratios,
        "canonical_classes": {str(k): v for k, v in canonical_classes.items()},
        "duplicates_images_skipped": 0,
        "corrupt_images_skipped": 0,
        "empty_after_remap_skipped": 0,
        "polygons_converted": 0,
        "degenerate_boxes_dropped": 0,
        "duplicate_boxes_removed": 0,
        "malformed_lines_dropped": 0,
        "sources": {},
        "splits": {"train": 0, "val": 0, "test": 0},
        "class_counts_before_pseudo": Counter(),
        "class_counts_by_split_before_pseudo": {
            "train": Counter(),
            "val": Counter(),
            "test": Counter(),
        },
        "dropped_class_counts": Counter(),
        "unmapped_class_drops": Counter(),
    }

    for ds_name, ds_cfg in cfg.get("datasets", {}).items():
        ds_dir = raw_dir / ds_name
        if not ds_dir.is_dir():
            print(f"[SKIP] Missing raw dataset: {ds_dir}")
            continue

        prefix = str(ds_cfg.get("prefix", ds_name))
        max_images = ds_cfg.get("max_images")
        remap_lower = {str(k).strip().lower(): v for k, v in ds_cfg.get("remap", {}).items()}
        source_names = _load_source_names(ds_dir)

        images = sorted(
            p
            for p in ds_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
        )

        # Gather valid annotated candidates first
        candidates: list[tuple[Path, list[tuple[int, float, float, float, float]]]] = []
        ds_dropped = Counter()
        ds_stats_proxy = {
            "polygons_converted": 0,
            "degenerate_boxes_dropped": 0,
            "duplicate_boxes_removed": 0,
            "malformed_lines_dropped": 0,
            "dropped_class_counts": ds_dropped,
            "unmapped_class_drops": global_stats["unmapped_class_drops"],
        }

        for img_path in images:
            lbl_path = _find_label_for_image(img_path)
            if lbl_path is None:
                continue
            boxes = _parse_and_sanitize_label(
                lbl_path, source_names, remap_lower, canonical_name_to_id, ds_stats_proxy
            )
            if not boxes:
                global_stats["empty_after_remap_skipped"] += 1
                continue
            if not _is_image_valid(img_path):
                global_stats["corrupt_images_skipped"] += 1
                continue
            digest = _sha256_file(img_path)
            if digest in seen_hashes:
                global_stats["duplicates_images_skipped"] += 1
                continue
            seen_hashes.add(digest)
            candidates.append((img_path, boxes))

        global_stats["polygons_converted"] += ds_stats_proxy["polygons_converted"]
        global_stats["degenerate_boxes_dropped"] += ds_stats_proxy["degenerate_boxes_dropped"]
        global_stats["duplicate_boxes_removed"] += ds_stats_proxy["duplicate_boxes_removed"]
        global_stats["malformed_lines_dropped"] += ds_stats_proxy["malformed_lines_dropped"]
        global_stats["dropped_class_counts"].update(ds_dropped)

        # Deterministic shuffle & optional subsampling (e.g. ppe_welding <= 2200)
        rng.shuffle(candidates)
        total_valid_before_cap = len(candidates)
        if max_images is not None and len(candidates) > int(max_images):
            candidates = candidates[: int(max_images)]

        # Exact stratified split per source (80/10/10)
        n = len(candidates)
        n_train = int(round(n * float(ratios["train"])))
        n_val = int(round(n * float(ratios["val"])))
        split_slices = {
            "train": candidates[:n_train],
            "val": candidates[n_train : n_train + n_val],
            "test": candidates[n_train + n_val :],
        }

        ds_split_counts = {}
        ds_box_counts: Counter[str] = Counter()

        for split_name, items in split_slices.items():
            ds_split_counts[split_name] = len(items)
            global_stats["splits"][split_name] += len(items)
            for idx_item, (img_path, boxes) in enumerate(items):
                base_stem = f"{prefix}_{_safe_stem(img_path.stem)}"
                stem = base_stem
                suffix = img_path.suffix.lower()
                if f"{stem}{suffix}" in used_filenames:
                    stem = f"{base_stem}_{idx_item}"
                used_filenames.add(f"{stem}{suffix}")

                dst_img = merged_dir / "images" / split_name / f"{stem}{suffix}"
                dst_lbl = merged_dir / "labels" / split_name / f"{stem}.txt"
                shutil.copy2(img_path, dst_img)
                source_provenance[stem] = {"source": ds_name, "split": split_name}
                lines = [
                    f"{cls_id} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}"
                    for cls_id, cx, cy, w, h in boxes
                ]
                dst_lbl.write_text("\n".join(lines) + "\n", encoding="utf-8")

                for cls_id, *_ in boxes:
                    cname = canonical_classes[cls_id]
                    ds_box_counts[cname] += 1
                    global_stats["class_counts_before_pseudo"][cname] += 1
                    global_stats["class_counts_by_split_before_pseudo"][split_name][cname] += 1

        global_stats["sources"][ds_name] = {
            "prefix": prefix,
            "raw_images_scanned": len(images),
            "valid_unique_annotated": total_valid_before_cap,
            "kept_after_cap": n,
            "splits": ds_split_counts,
            "class_counts": dict(ds_box_counts.most_common()),
            "dropped_classes": dict(ds_dropped.most_common()),
        }
        print(
            f"[OK] {ds_name:18s} | scanned={len(images):4d} | valid={total_valid_before_cap:4d} "
            f"| kept={n:4d} | split={ds_split_counts}"
        )

    # Write merged/data.yaml
    data_yaml = {
        "path": str(merged_dir.resolve()),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "nc": len(canonical_classes),
        "names": canonical_classes,
    }
    (merged_dir / "data.yaml").write_text(
        yaml.safe_dump(data_yaml, sort_keys=False), encoding="utf-8"
    )

    # Serialize Counters cleanly
    report = {
        **global_stats,
        "class_counts_before_pseudo": dict(global_stats["class_counts_before_pseudo"].most_common()),
        "class_counts_by_split_before_pseudo": {
            s: dict(c.most_common())
            for s, c in global_stats["class_counts_by_split_before_pseudo"].items()
        },
        "dropped_class_counts": dict(global_stats["dropped_class_counts"].most_common()),
        "unmapped_class_drops": dict(global_stats["unmapped_class_drops"].most_common()),
    }
    provenance_path = merged_dir / "source_provenance.json"
    provenance_path.write_text(json.dumps(source_provenance, indent=2) + "\n", encoding="utf-8")

    report_path = merged_dir / "merge_report.json"
    report_v2_path = merged_dir / "merge_report_v2.json"
    report_json = json.dumps(report, indent=2) + "\n"
    report_path.write_text(report_json, encoding="utf-8")
    report_v2_path.write_text(report_json, encoding="utf-8")
    print(f"\nMerged dataset ready at {merged_dir}")
    print(f"Total splits: {report['splits']} | Provenance: {provenance_path} | Report: {report_v2_path}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge and sanitize raw PPE datasets into 01_dataset/merged/.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--merged-dir", type=Path, default=DEFAULT_MERGED)
    args = parser.parse_args()
    merge_datasets(args.config, args.raw_dir, args.merged_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
