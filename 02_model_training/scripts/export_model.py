#!/usr/bin/env python3
"""Export YOLO26 best.pt to ONNX or TensorRT FP16 and benchmark FPS & peak VRAM."""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WEIGHTS_DIR = PROJECT_ROOT / "02_model_training" / "weights"
REPORTS_DIR = PROJECT_ROOT / "02_model_training" / "reports"


def export_and_benchmark(
    weights: Path,
    export_format: str,
    imgsz: int,
    half: bool,
    warmup: int,
    runs: int,
) -> dict[str, float | str]:
    from ultralytics import YOLO

    model = YOLO(str(weights))
    exported = Path(model.export(format=export_format, imgsz=imgsz, half=half, dynamic=False))

    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    target = WEIGHTS_DIR / exported.name
    if exported.resolve() != target.resolve():
        shutil.copy2(exported, target)

    bench_model = YOLO(str(target))
    dummy = np.zeros((imgsz, imgsz, 3), dtype=np.uint8)

    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
    except ImportError:
        torch = None  # type: ignore[assignment]

    for _ in range(warmup):
        bench_model.predict(dummy, imgsz=imgsz, verbose=False)

    t0 = time.perf_counter()
    for _ in range(runs):
        bench_model.predict(dummy, imgsz=imgsz, verbose=False)
    elapsed = time.perf_counter() - t0
    fps = runs / elapsed if elapsed > 0 else 0.0
    latency_ms = (elapsed / runs) * 1000.0 if runs > 0 else 0.0

    peak_vram_mb = 0.0
    if torch is not None and torch.cuda.is_available():
        peak_vram_mb = torch.cuda.max_memory_allocated() / (1024 * 1024)

    result = {
        "source_weights": str(weights),
        "exported_model": str(target),
        "format": export_format,
        "imgsz": imgsz,
        "half": half,
        "fps": round(fps, 2),
        "latency_ms": round(latency_ms, 2),
        "peak_vram_mb": round(peak_vram_mb, 2),
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"benchmark_{target.stem}_{export_format}.json"
    report_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"[EXPORT] {target.name} | {fps:.1f} FPS | {latency_ms:.2f} ms | Peak VRAM: {peak_vram_mb:.1f} MB")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Export YOLO26 checkpoint and benchmark inference.")
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--format", choices=["onnx", "engine"], default="onnx")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--half", action="store_true", help="Enable FP16 export (recommended for TensorRT).")
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--runs", type=int, default=50)
    args = parser.parse_args()

    if not args.weights.is_file():
        raise FileNotFoundError(f"Weights not found: {args.weights}")
    export_and_benchmark(args.weights, args.format, args.imgsz, args.half, args.warmup, args.runs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
