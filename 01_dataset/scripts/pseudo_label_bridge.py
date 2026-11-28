#!/usr/bin/env python3
"""Phase 2D & 2E: Train temporary SH17 Teacher A, bridge partial annotations on train split only,
validate 01_dataset/merged/, and generate BlackBook-ready merge_summary.md.
"""

from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_ROOT = PROJECT_ROOT / "01_dataset"
MERGED_DIR = DATASET_ROOT / "merged"
CONFIG_PATH = DATASET_ROOT / "configs" / "class_mapping.yaml"
WEIGHTS_DIR = PROJECT_ROOT / "02_model_training" / "weights"
TEACHER_WEIGHTS = WEIGHTS_DIR / "teacher_sh17_temp.pt"
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}


def _iou_xywh(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ax1, ay1 = a[0] - a[2] / 2.0, a[1] - a[3] / 2.0
    ax2, ay2 = a[0] + a[2] / 2.0, a[1] + a[3] / 2.0
    bx1, by1 = b[0] - b[2] / 2.0, b[1] - b[3] / 2.0
    bx2, by2 = b[0] + b[2] / 2.0, b[1] + b[3] / 2.0
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - inter
    return (inter / union) if union > 0.0 else 0.0


def _resolve_base_weights() -> str:
    candidates = [
        WEIGHTS_DIR / "yolo26n.pt",
        PROJECT_ROOT / "_legacy_archive" / "yolo26n.pt",
        PROJECT_ROOT / "_legacy_archive" / "weights" / "yolo26n.pt",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    return "yolo26n.pt"


def _build_sh17_subset_yaml(merged_dir: Path, canonical_classes: dict[int, str]) -> Path:
    tmp_dir = merged_dir / "_teacher_sh17_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    train_imgs = sorted(
        str(p.resolve())
        for p in (merged_dir / "images" / "train").iterdir()
        if p.is_file() and p.name.startswith("sh17_") and p.suffix.lower() in IMAGE_SUFFIXES
    )
    val_imgs = sorted(
        str(p.resolve())
        for p in (merged_dir / "images" / "val").iterdir()
        if p.is_file() and p.name.startswith("sh17_") and p.suffix.lower() in IMAGE_SUFFIXES
    )

    train_txt = tmp_dir / "sh17_train.txt"
    val_txt = tmp_dir / "sh17_val.txt"
    train_txt.write_text("\n".join(train_imgs) + "\n", encoding="utf-8")
    val_txt.write_text("\n".join(val_imgs) + "\n", encoding="utf-8")

    data_yaml_path = tmp_dir / "sh17_teacher.yaml"
    data_yaml = {
        "train": str(train_txt.resolve()),
        "val": str(val_txt.resolve()),
        "nc": len(canonical_classes),
        "names": canonical_classes,
    }
    data_yaml_path.write_text(yaml.safe_dump(data_yaml, sort_keys=False), encoding="utf-8")
    return data_yaml_path


def train_teacher_sh17(
    merged_dir: Path,
    canonical_classes: dict[int, str],
    epochs: int = 10,
    batch: int = 16,
    imgsz: int = 640,
) -> Path:
    from ultralytics import YOLO

    subset_yaml = _build_sh17_subset_yaml(merged_dir, canonical_classes)
    base_weights = _resolve_base_weights()
    print(f"[TEACHER A] Training {base_weights} on SH17 train split for {epochs} epochs...")

    model = YOLO(base_weights)
    results = model.train(
        data=str(subset_yaml),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        device=0,
        workers=4,
        amp=True,
        seed=42,
        deterministic=True,
        project=str(PROJECT_ROOT / "02_model_training" / "reports" / "teacher_runs"),
        name="teacher_sh17_temp",
        exist_ok=True,
        plots=False,
        save=True,
    )

    best_pt = Path(results.save_dir) / "weights" / "best.pt"
    if not best_pt.is_file():
        best_pt = Path(results.save_dir) / "weights" / "last.pt"
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_pt, TEACHER_WEIGHTS)
    print(f"[TEACHER A] Saved weights -> {TEACHER_WEIGHTS}")
    return TEACHER_WEIGHTS


def apply_pseudo_labels(
    teacher_weights: Path,
    merged_dir: Path,
    cfg: dict[str, Any],
    conf_thresh: float = 0.60,
    iou_thresh: float = 0.45,
) -> dict[str, Any]:
    from ultralytics import YOLO

    canonical_classes: dict[int, str] = {int(k): str(v) for k, v in cfg["canonical_classes"].items()}
    sh17_classes = set(cfg["datasets"]["sh17"]["annotated_canonical_classes"])

    # Determine which canonical class names are missing from each non-SH17 dataset
    prefix_to_missing: dict[str, tuple[str, set[str]]] = {}
    for ds_name, ds_cfg in cfg["datasets"].items():
        if ds_name == "sh17":
            continue
        prefix = str(ds_cfg["prefix"])
        annotated = set(ds_cfg["annotated_canonical_classes"])
        missing = sh17_classes - annotated
        prefix_to_missing[prefix] = (ds_name, missing)

    train_img_dir = merged_dir / "images" / "train"
    train_lbl_dir = merged_dir / "labels" / "train"

    target_images: list[tuple[Path, str, set[str]]] = []
    for img_path in sorted(train_img_dir.iterdir()):
        if not img_path.is_file() or img_path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        for prefix, (ds_name, missing) in prefix_to_missing.items():
            if img_path.name.startswith(f"{prefix}_"):
                target_images.append((img_path, ds_name, missing))
                break

    print(
        f"[PSEUDO-LABEL] Running Teacher A on {len(target_images)} train images "
        f"(conf>={conf_thresh}, IoU<{iou_thresh}; val/test untouched)..."
    )

    model = YOLO(str(teacher_weights))
    added_by_dataset: dict[str, Counter[str]] = {
        ds_name: Counter() for _, (ds_name, _) in prefix_to_missing.items()
    }
    images_augmented: Counter[str] = Counter()

    batch_size = 32
    for start in range(0, len(target_images), batch_size):
        chunk = target_images[start : start + batch_size]
        paths = [str(item[0]) for item in chunk]
        preds = model.predict(paths, imgsz=640, conf=conf_thresh, device=0, verbose=False)

        for (img_path, ds_name, missing_classes), res in zip(chunk, preds):
            if res.boxes is None or len(res.boxes) == 0:
                continue
            lbl_path = train_lbl_dir / f"{img_path.stem}.txt"
            existing_lines = (
                lbl_path.read_text(encoding="utf-8").splitlines() if lbl_path.is_file() else []
            )
            existing_boxes: list[tuple[int, float, float, float, float]] = []
            for line in existing_lines:
                parts = line.strip().split()
                if len(parts) == 5:
                    existing_boxes.append(
                        (int(parts[0]), float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4]))
                    )

            xywhn = res.boxes.xywhn.cpu().numpy()
            clss = res.boxes.cls.cpu().numpy().astype(int)
            confs = res.boxes.conf.cpu().numpy()

            new_lines: list[str] = []
            for box_xywh, cid, conf in zip(xywhn, clss, confs):
                if float(conf) < conf_thresh:
                    continue
                cname = canonical_classes.get(int(cid))
                if cname not in missing_classes:
                    continue
                cx, cy, w, h = (
                    min(max(float(box_xywh[0]), 0.0), 1.0),
                    min(max(float(box_xywh[1]), 0.0), 1.0),
                    min(max(float(box_xywh[2]), 0.0), 1.0),
                    min(max(float(box_xywh[3]), 0.0), 1.0),
                )
                if w <= 0.002 or h <= 0.002:
                    continue
                overlaps = any(
                    ex[0] == int(cid) and _iou_xywh((cx, cy, w, h), ex[1:]) >= iou_thresh
                    for ex in existing_boxes
                )
                if overlaps:
                    continue
                existing_boxes.append((int(cid), cx, cy, w, h))
                new_lines.append(f"{int(cid)} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
                added_by_dataset[ds_name][cname] += 1

            if new_lines:
                images_augmented[ds_name] += 1
                combined = [ln for ln in existing_lines if ln.strip()] + new_lines
                lbl_path.write_text("\n".join(combined) + "\n", encoding="utf-8")

    # Clean up temporary subset folder
    tmp_dir = merged_dir / "_teacher_sh17_tmp"
    if tmp_dir.is_dir():
        shutil.rmtree(tmp_dir)

    summary = {
        "teacher_weights": str(teacher_weights),
        "conf_threshold": conf_thresh,
        "iou_threshold": iou_thresh,
        "target_train_images_scanned": len(target_images),
        "images_augmented_by_dataset": dict(images_augmented),
        "added_boxes_by_dataset": {
            ds: dict(cnt.most_common()) for ds, cnt in added_by_dataset.items()
        },
        "total_pseudo_boxes_added": sum(sum(c.values()) for c in added_by_dataset.values()),
    }
    print(f"[PSEUDO-LABEL] Added {summary['total_pseudo_boxes_added']} high-confidence boxes across train split.")
    return summary


def validate_and_write_summary(merged_dir: Path, canonical_classes: dict[int, str], pseudo_info: dict[str, Any]) -> None:
    report_path = merged_dir / "merge_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))

    validation: dict[str, Any] = {
        "splits": {},
        "total_out_of_range_class_ids": 0,
        "total_invalid_coords": 0,
        "total_pairing_mismatches": 0,
    }
    class_counts_after: Counter[str] = Counter()
    valid_cids = set(canonical_classes.keys())

    for split in ("train", "val", "test"):
        img_dir = merged_dir / "images" / split
        lbl_dir = merged_dir / "labels" / split
        imgs = {p.stem for p in img_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES}
        lbls = {p.stem for p in lbl_dir.glob("*.txt") if p.is_file()}
        missing_lbl = len(imgs - lbls)
        orphan_lbl = len(lbls - imgs)
        validation["total_pairing_mismatches"] += missing_lbl + orphan_lbl

        split_boxes = 0
        for lbl_file in lbl_dir.glob("*.txt"):
            for line in lbl_file.read_text(encoding="utf-8").splitlines():
                parts = line.strip().split()
                if not parts:
                    continue
                if len(parts) != 5:
                    validation["total_invalid_coords"] += 1
                    continue
                cid = int(parts[0])
                coords = [float(x) for x in parts[1:]]
                if cid not in valid_cids:
                    validation["total_out_of_range_class_ids"] += 1
                if any(c < 0.0 or c > 1.0 for c in coords):
                    validation["total_invalid_coords"] += 1
                class_counts_after[canonical_classes[cid]] += 1
                split_boxes += 1

        validation["splits"][split] = {
            "images": len(imgs),
            "labels": len(lbls),
            "missing_labels": missing_lbl,
            "orphan_labels": orphan_lbl,
            "total_boxes": split_boxes,
        }

    report["pseudo_labeling"] = pseudo_info
    report["class_counts_after_pseudo"] = dict(class_counts_after.most_common())
    report["validation"] = validation
    report["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    # Build BlackBook-ready Markdown summary
    before_counts: dict[str, int] = report.get("class_counts_before_pseudo", {})
    after_counts: dict[str, int] = report.get("class_counts_after_pseudo", {})

    lines = [
        "# Merged Manufacturing Lab PPE Dataset Summary",
        "",
        f"Generated (UTC): `{report['updated_at_utc']}` | Seed: `{report['seed']}`",
        "",
        "## 1. Per-Source Dataset Breakdown & Stratified Splits (80/10/10)",
        "",
        "| Source Dataset | Prefix | Raw Scanned | Valid Annotated | Kept After Cap | Train | Val | Test |",
        "| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    tot_raw = tot_valid = tot_kept = tot_tr = tot_va = tot_te = 0
    for ds_name, info in report["sources"].items():
        sp = info["splits"]
        tot_raw += info["raw_images_scanned"]
        tot_valid += info["valid_unique_annotated"]
        tot_kept += info["kept_after_cap"]
        tot_tr += sp["train"]
        tot_va += sp["val"]
        tot_te += sp["test"]
        lines.append(
            f"| `{ds_name}` | `{info['prefix']}` | {info['raw_images_scanned']} | "
            f"{info['valid_unique_annotated']} | {info['kept_after_cap']} | "
            f"{sp['train']} | {sp['val']} | {sp['test']} |"
        )
    lines.append(
        f"| **Total** | — | **{tot_raw}** | **{tot_valid}** | **{tot_kept}** | "
        f"**{tot_tr}** | **{tot_va}** | **{tot_te}** |"
    )

    lines.extend(
        [
            "",
            "## 2. Canonical Class Distribution (Before vs. After SH17 Teacher A Pseudo-Labeling)",
            "",
            "| Class ID | Canonical Class | Instances (Before) | Pseudo-Labels Added (Train Only) | Instances (After) |",
            "| :---: | :--- | ---: | ---: | ---: |",
        ]
    )
    sum_b = sum_a = 0
    for cid in sorted(canonical_classes.keys()):
        cname = canonical_classes[cid]
        b = int(before_counts.get(cname, 0))
        a = int(after_counts.get(cname, 0))
        sum_b += b
        sum_a += a
        lines.append(f"| `{cid}` | `{cname}` | {b} | +{a - b} | {a} |")
    lines.append(f"| — | **Total** | **{sum_b}** | **+{sum_a - sum_b}** | **{sum_a}** |")

    lines.extend(
        [
            "",
            "## 3. Pseudo-Labeling Breakdown by Target Dataset (Train Split Only)",
            "",
            f"- Teacher A: `yolo26n.pt` trained 10 epochs on `sh17` train split (`conf >= {pseudo_info['conf_threshold']}`, `IoU < {pseudo_info['iou_threshold']}`).",
            f"- Total pseudo-labels appended: **{pseudo_info['total_pseudo_boxes_added']}** (validation and test splits remain 100% ground-truth).",
            "",
            "| Target Dataset | Train Images Augmented | Added Pseudo-Labels by Class |",
            "| :--- | ---: | :--- |",
        ]
    )
    for ds_name, cls_map in pseudo_info["added_boxes_by_dataset"].items():
        aug_cnt = pseudo_info["images_augmented_by_dataset"].get(ds_name, 0)
        detail = ", ".join(f"`{k}`: {v}" for k, v in cls_map.items()) if cls_map else "None"
        lines.append(f"| `{ds_name}` | {aug_cnt} | {detail} |")

    lines.extend(
        [
            "",
            "## 4. Sanitization & Integrity Verification",
            "",
            f"- Polygons converted to tight YOLO boxes: **{report['polygons_converted']}**",
            f"- Duplicate images skipped (SHA-256): **{report['duplicates_images_skipped']}**",
            f"- Duplicate boxes removed (`IoU > 0.95`): **{report['duplicate_boxes_removed']}**",
            f"- Degenerate boxes dropped (`w/h <= 0.002`): **{report['degenerate_boxes_dropped']}**",
            f"- Pairing mismatches across train/val/test: **{validation['total_pairing_mismatches']}**",
            f"- Out-of-range class IDs: **{validation['total_out_of_range_class_ids']}**",
            f"- Out-of-bounds coordinates (`<0` or `>1`): **{validation['total_invalid_coords']}**",
        ]
    )

    summary_md = merged_dir / "merge_summary.md"
    summary_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[VERIFY] Validation complete: mismatches={validation['total_pairing_mismatches']}, "
          f"oob_cls={validation['total_out_of_range_class_ids']}, bad_coords={validation['total_invalid_coords']}")
    print(f"[SUMMARY] BlackBook summary written to {summary_md}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Train SH17 Teacher A & bridge partial annotations.")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--conf", type=float, default=0.60)
    parser.add_argument("--iou", type=float, default=0.45)
    parser.add_argument("--skip-train", action="store_true", help="Reuse existing teacher_sh17_temp.pt")
    args = parser.parse_args()

    cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    canonical_classes: dict[int, str] = {int(k): str(v) for k, v in cfg["canonical_classes"].items()}

    if args.skip_train and TEACHER_WEIGHTS.is_file():
        weights = TEACHER_WEIGHTS
    else:
        weights = train_teacher_sh17(MERGED_DIR, canonical_classes, epochs=args.epochs, batch=args.batch)

    pseudo_info = apply_pseudo_labels(weights, MERGED_DIR, cfg, conf_thresh=args.conf, iou_thresh=args.iou)
    validate_and_write_summary(MERGED_DIR, canonical_classes, pseudo_info)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
