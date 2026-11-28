#!/usr/bin/env python3
"""Deduplicate, remap class IDs, handle partial annotations, and build 01_dataset/merged/."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_ROOT = PROJECT_ROOT / "01_dataset"
DEFAULT_CONFIG = DATASET_ROOT / "configs" / "class_mapping.yaml"
DEFAULT_RAW = DATASET_ROOT / "raw"
DEFAULT_MERGED = DATASET_ROOT / "merged"
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_source_names(dataset_dir: Path, fallback_remap: dict[str, Any]) -> dict[int, str]:
    for filename in ("data.yaml", "sh17.yaml"):
        cfg_path = dataset_dir / filename
        if cfg_path.is_file():
            cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
            names = cfg.get("names")
            if isinstance(names, list):
                return {i: str(n) for i, n in enumerate(names)}
            if isinstance(names, dict):
                return {int(k): str(v) for k, v in names.items()}
    return {i: name for i, name in enumerate(fallback_remap.keys())}


def _find_label_for_image(image_path: Path) -> Path | None:
    parts = list(image_path.parts)
    for idx in range(len(parts) - 1, -1, -1):
        if parts[idx] == "images":
            label_parts = parts[:idx] + ["labels"] + parts[idx + 1 :]
            candidate = Path(*label_parts).with_suffix(".txt")
            if candidate.is_file():
                return candidate
    sibling = image_path.with_suffix(".txt")
    return sibling if sibling.is_file() else None


def _remap_label_lines(
    label_path: Path,
    source_names: dict[int, str],
    remap_dict: dict[str, str | None],
    canonical_name_to_id: dict[str, int],
) -> tuple[list[str], Counter[str]]:
    remapped: list[str] = []
    counts: Counter[str] = Counter()
    for raw_line in label_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = raw_line.strip().split()
        if len(parts) < 5:
            continue
        try:
            src_id = int(float(parts[0]))
        except ValueError:
            continue
        src_name = source_names.get(src_id)
        if src_name is None:
            continue
        target_name = remap_dict.get(src_name)
        if not target_name or target_name not in canonical_name_to_id:
            continue
        target_id = canonical_name_to_id[target_name]
        remapped.append(f"{target_id} " + " ".join(parts[1:5]))
        counts[target_name] += 1
    return remapped, counts


def merge_datasets(config_path: Path, raw_dir: Path, merged_dir: Path) -> None:
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    canonical_classes: dict[int, str] = {
        int(k): str(v) for k, v in cfg["canonical_classes"].items()
    }
    canonical_name_to_id = {v: k for k, v in canonical_classes.items()}
    ratios = cfg.get("split_ratios", {"train": 0.8, "val": 0.1, "test": 0.1})
    rng = random.Random(int(cfg.get("seed", 42)))

    for split in ("train", "val", "test"):
        (merged_dir / "images" / split).mkdir(parents=True, exist_ok=True)
        (merged_dir / "labels" / split).mkdir(parents=True, exist_ok=True)

    seen_hashes: set[str] = set()
    duplicates_skipped = 0
    total_counts: Counter[str] = Counter()
    split_counts: Counter[str] = Counter()
    dataset_records: list[dict[str, Any]] = []

    for ds_name, ds_cfg in cfg.get("datasets", {}).items():
        ds_dir = raw_dir / ds_name
        if not ds_dir.is_dir():
            print(f"[SKIP] Missing raw dataset: {ds_dir}")
            continue

        remap_dict: dict[str, str | None] = ds_cfg.get("remap", {})
        source_names = _load_source_names(ds_dir, remap_dict)
        images = sorted(
            p
            for p in ds_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
        )
        rng.shuffle(images)

        kept = 0
        for img_path in images:
            lbl_path = _find_label_for_image(img_path)
            if lbl_path is None:
                continue
            remapped_lines, box_counts = _remap_label_lines(
                lbl_path, source_names, remap_dict, canonical_name_to_id
            )
            if not remapped_lines:
                continue

            digest = _sha256_file(img_path)
            if digest in seen_hashes:
                duplicates_skipped += 1
                continue
            seen_hashes.add(digest)

            r = rng.random()
            if r < ratios["train"]:
                split = "train"
            elif r < ratios["train"] + ratios["val"]:
                split = "val"
            else:
                split = "test"

            stem = f"{ds_name}_{digest[:12]}"
            dst_img = merged_dir / "images" / split / f"{stem}{img_path.suffix.lower()}"
            dst_lbl = merged_dir / "labels" / split / f"{stem}.txt"
            shutil.copy2(img_path, dst_img)
            dst_lbl.write_text("\n".join(remapped_lines) + "\n", encoding="utf-8")

            kept += 1
            split_counts[split] += 1
            total_counts.update(box_counts)

        dataset_records.append(
            {
                "dataset": ds_name,
                "kept_images": kept,
                "annotated_canonical_classes": ds_cfg.get(
                    "annotated_canonical_classes", []
                ),
            }
        )
        print(f"[OK] {ds_name}: kept {kept} unique images")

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

    summary = {
        "splits": dict(split_counts),
        "duplicates_skipped": duplicates_skipped,
        "class_box_counts": dict(total_counts),
        "sources": dataset_records,
    }
    (merged_dir / "merge_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(f"\nMerged dataset written to {merged_dir}")
    print(f"Splits: {dict(split_counts)} | Duplicates skipped: {duplicates_skipped}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Merge and remap raw PPE datasets into 01_dataset/merged/."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--merged-dir", type=Path, default=DEFAULT_MERGED)
    args = parser.parse_args()
    merge_datasets(args.config, args.raw_dir, args.merged_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
