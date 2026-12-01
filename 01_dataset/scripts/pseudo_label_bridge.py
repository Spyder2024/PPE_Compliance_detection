#!/usr/bin/env python3
"""Phase 4 & 5: 2-Teacher Bidirectional Pseudo-Labeling (Teacher A SH17 + Teacher B Lab Apron),
train-only cross-dataset bridging, integrity verification, and BlackBook merge_summary_v2.md.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from importlib.machinery import SourceFileLoader

_proc_logger_mod = SourceFileLoader(
    "process_logger", str(PROJECT_ROOT / "02_model_training" / "scripts" / "process_logger.py")
).load_module()
ProcessLogger = _proc_logger_mod.ProcessLogger

DATASET_ROOT = PROJECT_ROOT / "01_dataset"
RAW_DIR = DATASET_ROOT / "raw"
MERGED_DIR = DATASET_ROOT / "merged"
CONFIG_PATH = DATASET_ROOT / "configs" / "class_mapping.yaml"
WEIGHTS_DIR = PROJECT_ROOT / "02_model_training" / "weights"
TEACHER_A_WEIGHTS = WEIGHTS_DIR / "teacher_a_sh17.pt"
TEACHER_B_WEIGHTS = WEIGHTS_DIR / "teacher_b_apron.pt"
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}

TEACHER_B_SOURCES = {"ppe_by_laboratory", "ppe_detection_ua", "masters_lab_ppe"}
TEACHER_B_TARGETS = {"sh17", "ppe_welding", "kaggle_ppe_v1"}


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


def _load_provenance(merged_dir: Path) -> dict[str, dict[str, str]]:
    prov_path = merged_dir / "source_provenance.json"
    if not prov_path.is_file():
        raise FileNotFoundError(
            f"Missing {prov_path}. Run 01_dataset/scripts/merge_and_remap.py first."
        )
    return json.loads(prov_path.read_text(encoding="utf-8"))


def _build_subset_yaml(
    merged_dir: Path,
    canonical_classes: dict[int, str],
    provenance: dict[str, dict[str, str]],
    allowed_sources: set[str],
    tag: str,
) -> Path:
    tmp_dir = merged_dir / f"_teacher_{tag}_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    train_imgs = sorted(
        str(p.resolve())
        for p in (merged_dir / "images" / "train").iterdir()
        if p.is_file()
        and p.suffix.lower() in IMAGE_SUFFIXES
        and provenance.get(p.stem, {}).get("source") in allowed_sources
    )
    val_imgs = sorted(
        str(p.resolve())
        for p in (merged_dir / "images" / "val").iterdir()
        if p.is_file()
        and p.suffix.lower() in IMAGE_SUFFIXES
        and provenance.get(p.stem, {}).get("source") in allowed_sources
    )
    if not train_imgs or not val_imgs:
        raise ValueError(f"Empty train/val subset for teacher '{tag}' (sources={allowed_sources}).")

    train_txt = tmp_dir / f"{tag}_train.txt"
    val_txt = tmp_dir / f"{tag}_val.txt"
    train_txt.write_text("\n".join(train_imgs) + "\n", encoding="utf-8")
    val_txt.write_text("\n".join(val_imgs) + "\n", encoding="utf-8")

    data_yaml_path = tmp_dir / f"{tag}_teacher.yaml"
    data_yaml = {
        "train": str(train_txt.resolve()),
        "val": str(val_txt.resolve()),
        "nc": len(canonical_classes),
        "names": canonical_classes,
    }
    data_yaml_path.write_text(yaml.safe_dump(data_yaml, sort_keys=False), encoding="utf-8")
    print(f"[TEACHER {tag.upper()}] Subset YAML ready: train={len(train_imgs)}, val={len(val_imgs)}", flush=True)
    return data_yaml_path


def _train_teacher(
    merged_dir: Path,
    canonical_classes: dict[int, str],
    provenance: dict[str, dict[str, str]],
    allowed_sources: set[str],
    tag: str,
    out_weights: Path,
    epochs: int = 15,
    batch: int = 16,
    imgsz: int = 640,
) -> Path:
    from ultralytics import YOLO

    subset_yaml = _build_subset_yaml(merged_dir, canonical_classes, provenance, allowed_sources, tag)
    base_weights = _resolve_base_weights()
    print(f"[TEACHER {tag.upper()}] Training {base_weights} for {epochs} epochs (imgsz={imgsz}, batch={batch})...", flush=True)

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
        name=f"teacher_{tag}",
        exist_ok=True,
        plots=False,
        save=True,
    )

    best_pt = Path(results.save_dir) / "weights" / "best.pt"
    if not best_pt.is_file():
        best_pt = Path(results.save_dir) / "weights" / "last.pt"
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_pt, out_weights)
    print(f"[TEACHER {tag.upper()}] Saved weights -> {out_weights}", flush=True)
    return out_weights


def _predict_and_append(
    model_path: Path,
    targets: list[tuple[Path, str, set[str]]],
    train_lbl_dir: Path,
    canonical_classes: dict[int, str],
    conf_thresh: float,
    iou_thresh: float,
    teacher_label: str,
) -> tuple[dict[str, Counter[str]], Counter[str]]:
    from ultralytics import YOLO

    added_by_dataset: dict[str, Counter[str]] = {}
    images_augmented: Counter[str] = Counter()
    if not targets:
        return added_by_dataset, images_augmented

    print(
        f"[{teacher_label}] Predicting on {len(targets)} train images "
        f"(conf>={conf_thresh}, IoU<{iou_thresh}; val/test untouched)...",
        flush=True,
    )
    model = YOLO(str(model_path))
    batch_size = 32
    for start in range(0, len(targets), batch_size):
        chunk = targets[start : start + batch_size]
        paths = [str(item[0]) for item in chunk]
        preds = model.predict(paths, imgsz=640, conf=conf_thresh, device=0, verbose=False)

        for (img_path, ds_name, allowed_classes), res in zip(chunk, preds):
            added_by_dataset.setdefault(ds_name, Counter())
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
                if cname not in allowed_classes:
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

    return added_by_dataset, images_augmented


def _auto_label_spearpath(
    teacher_a_weights: Path,
    teacher_b_weights: Path,
    merged_dir: Path,
    canonical_classes: dict[int, str],
    conf_thresh: float = 0.55,
    iou_thresh: float = 0.45,
) -> dict[str, Any]:
    from ultralytics import YOLO

    spear_dir = RAW_DIR / "spearpath_ppe_2"
    if not spear_dir.is_dir():
        print("[SKIP] spearpath_ppe_2 not present in 01_dataset/raw/; skipping auto-labeling.", flush=True)
        return {"present": False, "images_added": 0, "boxes_added": {}}

    imgs = sorted(
        p for p in spear_dir.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
    )
    if not imgs:
        print("[SKIP] spearpath_ppe_2 directory has 0 images; skipping.", flush=True)
        return {"present": True, "images_added": 0, "boxes_added": {}}

    model_a = YOLO(str(teacher_a_weights))
    model_b = YOLO(str(teacher_b_weights))
    train_img_dir = merged_dir / "images" / "train"
    train_lbl_dir = merged_dir / "labels" / "train"

    added_images = 0
    boxes_added: Counter[str] = Counter()

    for start in range(0, len(imgs), 32):
        chunk = imgs[start : start + 32]
        paths = [str(p) for p in chunk]
        preds_a = model_a.predict(paths, imgsz=640, conf=conf_thresh, device=0, verbose=False)
        preds_b = model_b.predict(paths, imgsz=640, conf=conf_thresh, device=0, verbose=False)

        for img_path, res_a, res_b in zip(chunk, preds_a, preds_b):
            kept_boxes: list[tuple[int, float, float, float, float]] = []
            for res, allowed in ((res_a, set(canonical_classes.values()) - {"apron_coat"}), (res_b, {"apron_coat"})):
                if res.boxes is None or len(res.boxes) == 0:
                    continue
                for box_xywh, cid, conf in zip(
                    res.boxes.xywhn.cpu().numpy(),
                    res.boxes.cls.cpu().numpy().astype(int),
                    res.boxes.conf.cpu().numpy(),
                ):
                    if float(conf) < conf_thresh:
                        continue
                    cname = canonical_classes.get(int(cid))
                    if cname not in allowed:
                        continue
                    cx, cy, w, h = (
                        min(max(float(box_xywh[0]), 0.0), 1.0),
                        min(max(float(box_xywh[1]), 0.0), 1.0),
                        min(max(float(box_xywh[2]), 0.0), 1.0),
                        min(max(float(box_xywh[3]), 0.0), 1.0),
                    )
                    if w <= 0.002 or h <= 0.002:
                        continue
                    if any(ex[0] == int(cid) and _iou_xywh((cx, cy, w, h), ex[1:]) >= iou_thresh for ex in kept_boxes):
                        continue
                    kept_boxes.append((int(cid), cx, cy, w, h))

            if kept_boxes:
                stem = f"spear_{img_path.stem}"
                shutil.copy2(img_path, train_img_dir / f"{stem}{img_path.suffix.lower()}")
                lines = [f"{cid} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}" for cid, cx, cy, w, h in kept_boxes]
                (train_lbl_dir / f"{stem}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
                added_images += 1
                for cid, *_ in kept_boxes:
                    boxes_added[canonical_classes[cid]] += 1

    print(f"[SPEARPATH] Added {added_images} auto-labeled frames to train split only.", flush=True)
    return {"present": True, "images_added": added_images, "boxes_added": dict(boxes_added.most_common())}


def apply_bidirectional_pseudo_labels(
    teacher_a_weights: Path,
    teacher_b_weights: Path,
    merged_dir: Path,
    cfg: dict[str, Any],
    provenance: dict[str, dict[str, str]],
    conf_thresh: float = 0.65,
    iou_thresh: float = 0.45,
) -> dict[str, Any]:
    canonical_classes: dict[int, str] = {int(k): str(v) for k, v in cfg["canonical_classes"].items()}
    sh17_classes = set(cfg["datasets"]["sh17"]["annotated_canonical_classes"]) - {"apron_coat"}

    train_img_dir = merged_dir / "images" / "train"
    train_lbl_dir = merged_dir / "labels" / "train"

    targets_a: list[tuple[Path, str, set[str]]] = []
    targets_b: list[tuple[Path, str, set[str]]] = []

    for img_path in sorted(train_img_dir.iterdir()):
        if not img_path.is_file() or img_path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        prov = provenance.get(img_path.stem)
        if not prov:
            continue
        ds_name = prov["source"]
        ds_cfg = cfg["datasets"].get(ds_name)
        if not ds_cfg:
            continue
        annotated = set(ds_cfg["annotated_canonical_classes"])

        if ds_name != "sh17":
            missing_from_a = sh17_classes - annotated
            if missing_from_a:
                targets_a.append((img_path, ds_name, missing_from_a))

        if ds_name in TEACHER_B_TARGETS and "apron_coat" not in annotated:
            targets_b.append((img_path, ds_name, {"apron_coat"}))

    added_a, aug_a = _predict_and_append(
        teacher_a_weights, targets_a, train_lbl_dir, canonical_classes, conf_thresh, iou_thresh, "TEACHER A -> LAB/KAG/WELD"
    )
    added_b, aug_b = _predict_and_append(
        teacher_b_weights, targets_b, train_lbl_dir, canonical_classes, conf_thresh, iou_thresh, "TEACHER B -> SH17/KAG/WELD"
    )

    spear_info = _auto_label_spearpath(
        teacher_a_weights, teacher_b_weights, merged_dir, canonical_classes, conf_thresh=0.55, iou_thresh=iou_thresh
    )

    # Combine per-dataset counts
    combined_added: dict[str, Counter[str]] = {}
    combined_aug: Counter[str] = Counter()
    for d in (added_a, added_b):
        for ds, cnt in d.items():
            combined_added.setdefault(ds, Counter()).update(cnt)
    combined_aug.update(aug_a)
    combined_aug.update(aug_b)

    for tag in ("a_sh17", "b_apron"):
        tmp_dir = merged_dir / f"_teacher_{tag}_tmp"
        if tmp_dir.is_dir():
            shutil.rmtree(tmp_dir)

    total_boxes = sum(sum(c.values()) for c in combined_added.values()) + sum(spear_info.get("boxes_added", {}).values())
    summary = {
        "teacher_a_weights": str(teacher_a_weights),
        "teacher_b_weights": str(teacher_b_weights),
        "conf_threshold": conf_thresh,
        "iou_threshold": iou_thresh,
        "teacher_a_targets_scanned": len(targets_a),
        "teacher_b_targets_scanned": len(targets_b),
        "images_augmented_by_dataset": dict(combined_aug),
        "added_boxes_by_dataset": {ds: dict(cnt.most_common()) for ds, cnt in combined_added.items()},
        "spearpath_ppe_2": spear_info,
        "total_pseudo_boxes_added": total_boxes,
    }
    print(f"[PSEUDO-LABEL] Total bidirectional pseudo-boxes added on train split: {total_boxes}", flush=True)
    return summary


def validate_and_write_summary(merged_dir: Path, canonical_classes: dict[int, str], pseudo_info: dict[str, Any]) -> None:
    report_v2_path = merged_dir / "merge_report_v2.json"
    report_path = merged_dir / "merge_report.json"
    src_report = report_v2_path if report_v2_path.is_file() else report_path
    report = json.loads(src_report.read_text(encoding="utf-8"))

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
                    continue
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
    report_json = json.dumps(report, indent=2) + "\n"
    report_v2_path.write_text(report_json, encoding="utf-8")
    report_path.write_text(report_json, encoding="utf-8")

    before_counts: dict[str, int] = report.get("class_counts_before_pseudo", {})
    after_counts: dict[str, int] = report.get("class_counts_after_pseudo", {})

    lines = [
        "# Merged Manufacturing Lab PPE Dataset Summary (v2 — 10-Class 6-Source + 2-Teacher)",
        "",
        f"Generated (UTC): `{report['updated_at_utc']}` | Seed: `{report['seed']}`",
        "",
        "## 1. Per-Source Dataset Breakdown & Stratified Splits (80/10/10)",
        "",
        "| Source Dataset | Prefix | Raw Scanned | Valid Unique | Kept After Cap | Train | Val | Test |",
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
            "## 2. Canonical 10-Class Distribution (Before vs. After 2-Teacher Pseudo-Labeling)",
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
            "## 3. Bidirectional 2-Teacher Pseudo-Labeling (Train Split Only)",
            "",
            f"- **Teacher A (`teacher_a_sh17.pt`):** `yolo26n.pt` trained 15 epochs on `sh17` train split (`conf >= {pseudo_info['conf_threshold']}`, `IoU < {pseudo_info['iou_threshold']}`).",
            f"- **Teacher B (`teacher_b_apron.pt`):** `yolo26n.pt` trained 15 epochs on `ppe_by_laboratory + ppe_detection_ua + masters_lab_ppe` train splits for `apron_coat` (`conf >= {pseudo_info['conf_threshold']}`, `IoU < {pseudo_info['iou_threshold']}`).",
            f"- **Total pseudo-labels appended:** **{pseudo_info['total_pseudo_boxes_added']}** (validation & test splits remain 100% ground-truth).",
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
            "## 4. Dropped Raw Classes (Audit Transparency)",
            "",
            "| Raw Class Name | Dropped Instances |",
            "| :--- | ---: |",
        ]
    )
    for raw_cls, cnt in report.get("dropped_class_counts", {}).items():
        lines.append(f"| `{raw_cls}` | {cnt} |")

    lines.extend(
        [
            "",
            "## 5. Sanitization & Integrity Verification",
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

    summary_v2_md = merged_dir / "merge_summary_v2.md"
    summary_md = merged_dir / "merge_summary.md"
    md_text = "\n".join(lines) + "\n"
    summary_v2_md.write_text(md_text, encoding="utf-8")
    summary_md.write_text(md_text, encoding="utf-8")
    print(
        f"[VERIFY] Validation complete: mismatches={validation['total_pairing_mismatches']}, "
        f"oob_cls={validation['total_out_of_range_class_ids']}, bad_coords={validation['total_invalid_coords']}",
        flush=True,
    )
    print(f"[SUMMARY] Summary written to {summary_v2_md}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="2-Teacher Bidirectional Pseudo-Labeling & v2 Merge Summary.")
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--conf", type=float, default=0.65)
    parser.add_argument("--iou", type=float, default=0.45)
    parser.add_argument("--skip-train", action="store_true", help="Reuse existing teacher_a_sh17.pt and teacher_b_apron.pt")
    args = parser.parse_args()

    with ProcessLogger("pseudo_label_v2"):
        cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
        canonical_classes: dict[int, str] = {int(k): str(v) for k, v in cfg["canonical_classes"].items()}
        provenance = _load_provenance(MERGED_DIR)

        if args.skip_train and TEACHER_A_WEIGHTS.is_file():
            weights_a = TEACHER_A_WEIGHTS
            print(f"[TEACHER A] Reusing existing weights: {weights_a}", flush=True)
        else:
            weights_a = _train_teacher(
                MERGED_DIR, canonical_classes, provenance, {"sh17"}, "a_sh17", TEACHER_A_WEIGHTS,
                epochs=args.epochs, batch=args.batch,
            )

        if args.skip_train and TEACHER_B_WEIGHTS.is_file():
            weights_b = TEACHER_B_WEIGHTS
            print(f"[TEACHER B] Reusing existing weights: {weights_b}", flush=True)
        else:
            weights_b = _train_teacher(
                MERGED_DIR, canonical_classes, provenance, TEACHER_B_SOURCES, "b_apron", TEACHER_B_WEIGHTS,
                epochs=args.epochs, batch=args.batch,
            )

        pseudo_info = apply_bidirectional_pseudo_labels(
            weights_a, weights_b, MERGED_DIR, cfg, provenance, conf_thresh=args.conf, iou_thresh=args.iou
        )
        validate_and_write_summary(MERGED_DIR, canonical_classes, pseudo_info)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
