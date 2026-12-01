#!/usr/bin/env python3
"""Phase 3B: BlackBook quantitative evaluation on the held-out test split."""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from process_logger import ProcessLogger

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORTS_DIR = PROJECT_ROOT / "02_model_training" / "reports"
PLOTS_DIR = REPORTS_DIR / "plots"
DEFAULT_WEIGHTS = PROJECT_ROOT / "02_model_training" / "weights" / "universal_best.pt"
DEFAULT_DATA = PROJECT_ROOT / "01_dataset" / "merged" / "data.yaml"
DEFAULT_TRAIN_RUN = PROJECT_ROOT / "02_model_training" / "runs" / "universal_yolo26s"


def evaluate_test_split(weights: Path, data_yaml: Path, train_run_dir: Path, tag: str = "") -> dict[str, Any]:
    from ultralytics import YOLO

    if not weights.is_file():
        raise FileNotFoundError(f"Weights not found: {weights}")
    if not data_yaml.is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data_yaml}")

    suffix = f"_{tag}" if tag else ""
    plots_dir = REPORTS_DIR / (f"plots{suffix}" if tag else "plots")

    print(f"[EVAL] Evaluating {weights.name} on held-out TEST split of {data_yaml}...", flush=True)
    model = YOLO(str(weights))
    metrics = model.val(
        data=str(data_yaml),
        split="test",
        imgsz=640,
        batch=16,
        device=0,
        plots=True,
        project=str(REPORTS_DIR / "eval_runs"),
        name=f"universal_test_eval{suffix}",
        exist_ok=True,
    )

    names = getattr(metrics, "names", {}) or {}
    box = metrics.box

    overall_p = float(box.mp)
    overall_r = float(box.mr)
    overall_f1 = (2.0 * overall_p * overall_r / (overall_p + overall_r)) if (overall_p + overall_r) > 0 else 0.0
    overall = {
        "map50": round(float(box.map50), 4),
        "map50_95": round(float(box.map), 4),
        "precision": round(overall_p, 4),
        "recall": round(overall_r, 4),
        "f1": round(overall_f1, 4),
    }

    ap_indices = [int(i) for i in getattr(box, "ap_class_index", [])]
    idx_to_pos = {cid: pos for pos, cid in enumerate(ap_indices)}

    per_class: list[dict[str, Any]] = []
    for cid in sorted(int(k) for k in names.keys()):
        cname = str(names[cid])
        if cid in idx_to_pos:
            p, r, ap50, ap50_95 = box.class_result(idx_to_pos[cid])
            p_f, r_f, ap50_f, ap50_95_f = float(p), float(r), float(ap50), float(ap50_95)
            f1_f = (2.0 * p_f * r_f / (p_f + r_f)) if (p_f + r_f) > 0 else 0.0
        else:
            p_f = r_f = f1_f = ap50_f = ap50_95_f = 0.0

        per_class.append(
            {
                "class_id": cid,
                "class_name": cname,
                "precision": round(p_f, 4),
                "recall": round(r_f, 4),
                "f1": round(f1_f, 4),
                "ap50": round(ap50_f, 4),
                "ap50_95": round(ap50_95_f, 4),
            }
        )

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "weights": weights.resolve().relative_to(PROJECT_ROOT).as_posix(),
        "data_yaml": data_yaml.resolve().relative_to(PROJECT_ROOT).as_posix(),
        "split": "test",
        "overall": overall,
        "per_class": per_class,
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    plots_dir.mkdir(parents=True, exist_ok=True)

    json_path = REPORTS_DIR / f"eval_test{suffix}_metrics.json"
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    # Copy evaluation plots & training results.png into reports/plots[_v2]/
    eval_save_dir = Path(metrics.save_dir)
    copied_plots: list[str] = []
    for plot_name in ("confusion_matrix_normalized.png", "BoxPR_curve.png", "BoxF1_curve.png"):
        src = eval_save_dir / plot_name
        if src.is_file():
            shutil.copy2(src, plots_dir / plot_name)
            copied_plots.append(plot_name)
    results_png = train_run_dir / "results.png"
    if results_png.is_file():
        shutil.copy2(results_png, plots_dir / "results.png")
        copied_plots.append("results.png")

    # Build BlackBook-ready Markdown summary
    per_class_map = {row["class_name"]: row for row in per_class}
    n_cls = len(per_class)
    md_lines = [
        f"# Model 1{(' ' + tag.upper()) if tag else ''} (Universal YOLO26s) — Held-Out Test Set Evaluation",
        "",
        f"Generated (UTC): `{payload['generated_at_utc']}` | Weights: `{payload['weights']}` | Split: `test`",
        "",
        "## 1. Overall Held-Out Test Metrics",
        "",
        "| Metric | Value |",
        "| :--- | ---: |",
        f"| **mAP@0.5** | `{overall['map50']:.4f}` |",
        f"| **mAP@0.5:0.95** | `{overall['map50_95']:.4f}` |",
        f"| **Mean Precision** | `{overall['precision']:.4f}` |",
        f"| **Mean Recall** | `{overall['recall']:.4f}` |",
        f"| **Macro F1** | `{overall['f1']:.4f}` |",
        "",
        f"## 2. Per-Class Performance Breakdown ({n_cls} Canonical Classes)",
        "",
        "### 2A. Visibility Anchors",
        "",
        "| Class ID | Canonical Class | Precision | Recall | F1 | AP@0.5 | AP@0.5:0.95 |",
        "| :---: | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    anchor_names = {"person", "face", "hands", "foot", "head"}
    for row in per_class:
        if row["class_name"] in anchor_names:
            md_lines.append(
                f"| `{row['class_id']}` | `{row['class_name']}` | {row['precision']:.4f} | "
                f"{row['recall']:.4f} | {row['f1']:.4f} | {row['ap50']:.4f} | {row['ap50_95']:.4f} |"
            )

    md_lines.extend(
        [
            "",
            "### 2B. Manufacturing Lab PPE Classes",
            "",
            "| Class ID | Canonical Class | Precision | Recall | F1 | AP@0.5 | AP@0.5:0.95 |",
            "| :---: | :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in per_class:
        if row["class_name"] not in anchor_names:
            md_lines.append(
                f"| `{row['class_id']}` | `{row['class_name']}` | {row['precision']:.4f} | "
                f"{row['recall']:.4f} | {row['f1']:.4f} | {row['ap50']:.4f} | {row['ap50_95']:.4f} |"
            )

    v1_metrics_path = REPORTS_DIR / "eval_test_metrics.json"
    if tag and v1_metrics_path.is_file():
        v1 = json.loads(v1_metrics_path.read_text(encoding="utf-8")).get("overall", {})
        if v1:
            d_map50 = overall["map50"] - float(v1.get("map50", 0.0))
            d_map = overall["map50_95"] - float(v1.get("map50_95", 0.0))
            d_f1 = overall["f1"] - float(v1.get("f1", 0.0))
            md_lines.extend(
                [
                    "",
                    "## 3. Model v1 (12-Class) vs. v2 (10-Class) Delta",
                    "",
                    f"- **mAP@0.5:** `{float(v1.get('map50', 0.0)):.4f}` -> `{overall['map50']:.4f}` (`{d_map50:+.4f}`)",
                    f"- **mAP@0.5:0.95:** `{float(v1.get('map50_95', 0.0)):.4f}` -> `{overall['map50_95']:.4f}` (`{d_map:+.4f}`)",
                    f"- **Macro F1:** `{float(v1.get('f1', 0.0)):.4f}` -> `{overall['f1']:.4f}` (`{d_f1:+.4f}`)",
                ]
            )

    md_lines.extend(
        [
            "",
            "## 4. Saved Evaluation Plots",
            "",
            *(f"- `{plots_dir.relative_to(PROJECT_ROOT).as_posix()}/{p}`" for p in copied_plots),
        ]
    )

    md_path = REPORTS_DIR / f"eval_test{suffix}_summary.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(
        f"[EVAL DONE] mAP@0.5={overall['map50']:.4f} | mAP@0.5:0.95={overall['map50_95']:.4f} | "
        f"P={overall['precision']:.4f} | R={overall['recall']:.4f} | F1={overall['f1']:.4f}",
        flush=True,
    )
    print(f"[EVAL DONE] Reports: {json_path.name}, {md_path.name} | Plots: {copied_plots}", flush=True)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate universal_best.pt on held-out test split.")
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--train-run-dir", type=Path, default=DEFAULT_TRAIN_RUN)
    parser.add_argument("--tag", type=str, default="", help="Optional report suffix tag (e.g. v2).")
    args = parser.parse_args()

    tag = args.tag.strip() or ("v2" if "v2" in args.weights.stem.lower() else "")
    log_step = f"evaluate_{tag}" if tag else "evaluate"
    with ProcessLogger(log_step):
        evaluate_test_split(args.weights, args.data, args.train_run_dir, tag=tag)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
