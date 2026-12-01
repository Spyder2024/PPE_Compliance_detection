#!/usr/bin/env python3
"""Phase 3C: Export universal_best.pt to ONNX & TensorRT FP16 and benchmark on RTX 3050."""

from __future__ import annotations

import argparse
import gc
import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import torch

from process_logger import ProcessLogger

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WEIGHTS_DIR = PROJECT_ROOT / "02_model_training" / "weights"
REPORTS_DIR = PROJECT_ROOT / "02_model_training" / "reports"
DEFAULT_WEIGHTS = WEIGHTS_DIR / "universal_best.pt"
DEFAULT_TEST_IMAGES = PROJECT_ROOT / "01_dataset" / "merged" / "images" / "test"
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}


def _load_test_frames(test_dir: Path, imgsz: int, count: int) -> list[np.ndarray]:
    paths = sorted(
        p for p in test_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
    )
    if not paths:
        raise FileNotFoundError(f"No test images found in {test_dir}")
    frames: list[np.ndarray] = []
    for p in paths[:count]:
        img = cv2.imread(str(p))
        if img is not None:
            frames.append(cv2.resize(img, (imgsz, imgsz)))
    if not frames:
        raise RuntimeError(f"Failed to decode test images from {test_dir}")
    return frames


def _get_nvml_used_mb() -> float | None:
    try:
        import pynvml

        pynvml.nvmlInit()
        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
        return float(mem.used) / (1024 * 1024)
    except Exception:
        return None


def _benchmark_ultralytics(
    runtime_name: str,
    model_path: Path,
    frames: list[np.ndarray],
    imgsz: int,
    half: bool,
    warmup: int,
    runs: int,
) -> dict[str, Any]:
    from ultralytics import YOLO

    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()

    model = YOLO(str(model_path), task="detect")
    for i in range(warmup):
        model.predict(frames[i % len(frames)], imgsz=imgsz, device=0, half=half, verbose=False)
    if torch.cuda.is_available():
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()

    latencies_ms: list[float] = []
    peak_nvml_mb = _get_nvml_used_mb() or 0.0
    for i in range(runs):
        frame = frames[i % len(frames)]
        t0 = time.perf_counter()
        model.predict(frame, imgsz=imgsz, device=0, half=half, verbose=False)
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        if i % 40 == 0:
            cur = _get_nvml_used_mb()
            if cur is not None and cur > peak_nvml_mb:
                peak_nvml_mb = cur

    mean_ms = float(np.mean(latencies_ms))
    p95_ms = float(np.percentile(latencies_ms, 95))
    fps = 1000.0 / mean_ms if mean_ms > 0 else 0.0

    torch_peak_mb = (
        torch.cuda.max_memory_allocated() / (1024 * 1024) if torch.cuda.is_available() else 0.0
    )
    peak_vram_mb = torch_peak_mb if torch_peak_mb > 1.0 else peak_nvml_mb

    del model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    row = {
        "runtime": runtime_name,
        "artifact": model_path.name,
        "status": "ok",
        "mean_latency_ms": round(mean_ms, 2),
        "p95_latency_ms": round(p95_ms, 2),
        "throughput_fps": round(fps, 2),
        "peak_vram_mb": round(peak_vram_mb, 1),
    }
    print(
        f"[BENCH] {runtime_name:22s} | mean={mean_ms:6.2f} ms | p95={p95_ms:6.2f} ms | "
        f"FPS={fps:6.1f} | peak_vram={peak_vram_mb:6.1f} MB",
        flush=True,
    )
    return row


def _benchmark_ort_cuda(
    onnx_path: Path, frames: list[np.ndarray], imgsz: int, warmup: int, runs: int
) -> dict[str, Any]:
    import onnxruntime as ort

    providers = ort.get_available_providers()
    if "CUDAExecutionProvider" not in providers:
        return {
            "runtime": "ONNX Runtime (CUDA)",
            "artifact": onnx_path.name,
            "status": f"skipped (CUDAExecutionProvider unavailable; available={providers})",
            "mean_latency_ms": None,
            "p95_latency_ms": None,
            "throughput_fps": None,
            "peak_vram_mb": None,
        }

    session = ort.InferenceSession(str(onnx_path), providers=["CUDAExecutionProvider"])
    input_name = session.get_inputs()[0].name
    input_type = session.get_inputs()[0].type
    dtype = np.float16 if "float16" in input_type else np.float32

    tensors = [
        np.ascontiguousarray(
            np.transpose(cv2.cvtColor(f, cv2.COLOR_BGR2RGB), (2, 0, 1))[None, ...].astype(dtype) / 255.0
        )
        for f in frames
    ]

    for i in range(warmup):
        session.run(None, {input_name: tensors[i % len(tensors)]})

    latencies_ms: list[float] = []
    peak_nvml_mb = _get_nvml_used_mb() or 0.0
    for i in range(runs):
        t0 = time.perf_counter()
        session.run(None, {input_name: tensors[i % len(tensors)]})
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        if i % 40 == 0:
            cur = _get_nvml_used_mb()
            if cur is not None and cur > peak_nvml_mb:
                peak_nvml_mb = cur

    mean_ms = float(np.mean(latencies_ms))
    p95_ms = float(np.percentile(latencies_ms, 95))
    fps = 1000.0 / mean_ms if mean_ms > 0 else 0.0

    del session
    gc.collect()

    row = {
        "runtime": "ONNX Runtime (CUDA)",
        "artifact": onnx_path.name,
        "status": "ok",
        "mean_latency_ms": round(mean_ms, 2),
        "p95_latency_ms": round(p95_ms, 2),
        "throughput_fps": round(fps, 2),
        "peak_vram_mb": round(peak_nvml_mb, 1),
    }
    print(
        f"[BENCH] {'ONNX Runtime (CUDA)':22s} | mean={mean_ms:6.2f} ms | p95={p95_ms:6.2f} ms | "
        f"FPS={fps:6.1f} | peak_vram={peak_nvml_mb:6.1f} MB",
        flush=True,
    )
    return row


def export_and_benchmark(
    weights: Path, test_dir: Path, imgsz: int, warmup: int, runs: int, tag: str = ""
) -> None:
    from ultralytics import YOLO

    if not weights.is_file():
        raise FileNotFoundError(f"Weights not found: {weights}")

    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    export_notes: dict[str, str] = {}

    # 1. Export ONNX
    onnx_target = WEIGHTS_DIR / "universal_best.onnx"
    try:
        print(f"[EXPORT] Exporting ONNX (simplify=True, imgsz={imgsz})...", flush=True)
        exported_onnx = Path(YOLO(str(weights)).export(format="onnx", imgsz=imgsz, simplify=True, dynamic=False))
        if exported_onnx.resolve() != onnx_target.resolve():
            shutil.copy2(exported_onnx, onnx_target)
        export_notes["onnx"] = f"exported ({onnx_target.stat().st_size / (1024**2):.2f} MB)"
        print(f"[EXPORT] ONNX saved -> {onnx_target}", flush=True)
    except Exception as exc:
        export_notes["onnx"] = f"failed: {type(exc).__name__}: {exc}"
        print(f"[EXPORT] ONNX export failed: {exc}", flush=True)

    # 2. Export TensorRT FP16 (graceful try/except)
    engine_target = WEIGHTS_DIR / "universal_best.engine"
    try:
        print(f"[EXPORT] Attempting TensorRT FP16 export (half=True, imgsz={imgsz})...", flush=True)
        exported_engine = Path(
            YOLO(str(weights)).export(format="engine", imgsz=imgsz, half=True, device=0)
        )
        if exported_engine.resolve() != engine_target.resolve():
            shutil.copy2(exported_engine, engine_target)
        export_notes["tensorrt_fp16"] = f"exported ({engine_target.stat().st_size / (1024**2):.2f} MB)"
        print(f"[EXPORT] TensorRT FP16 saved -> {engine_target}", flush=True)
    except Exception as exc:
        export_notes["tensorrt_fp16"] = f"skipped/unavailable: {type(exc).__name__}: {exc}"
        print(f"[EXPORT] TensorRT FP16 skipped: {type(exc).__name__}: {exc}", flush=True)

    # 3. Benchmark all available runtimes on 100 warmup + 200 timed frames from test split
    frames = _load_test_frames(test_dir, imgsz=imgsz, count=min(200, max(50, runs)))
    print(f"[BENCH] Loaded {len(frames)} test frames ({imgsz}x{imgsz}); warmup={warmup}, timed={runs}", flush=True)

    rows: list[dict[str, Any]] = []
    rows.append(_benchmark_ultralytics("PyTorch FP32", weights, frames, imgsz, half=False, warmup=warmup, runs=runs))
    rows.append(_benchmark_ultralytics("PyTorch FP16", weights, frames, imgsz, half=True, warmup=warmup, runs=runs))

    if onnx_target.is_file():
        try:
            rows.append(_benchmark_ort_cuda(onnx_target, frames, imgsz, warmup=warmup, runs=runs))
        except Exception as exc:
            print(f"[BENCH] ONNX Runtime CUDA skipped: {type(exc).__name__}: {exc}", flush=True)
            rows.append(
                {
                    "runtime": "ONNX Runtime (CUDA)",
                    "artifact": onnx_target.name,
                    "status": f"skipped: {type(exc).__name__}: {exc}",
                    "mean_latency_ms": None,
                    "p95_latency_ms": None,
                    "throughput_fps": None,
                    "peak_vram_mb": None,
                }
            )

    if engine_target.is_file():
        rows.append(
            _benchmark_ultralytics("TensorRT FP16", engine_target, frames, imgsz, half=True, warmup=warmup, runs=runs)
        )
    else:
        rows.append(
            {
                "runtime": "TensorRT FP16",
                "artifact": engine_target.name,
                "status": export_notes.get("tensorrt_fp16", "not built"),
                "mean_latency_ms": None,
                "p95_latency_ms": None,
                "throughput_fps": None,
                "peak_vram_mb": None,
            }
        )

    gpu_name = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU"
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "gpu": gpu_name,
        "imgsz": imgsz,
        "warmup_frames": warmup,
        "timed_frames": runs,
        "exports": export_notes,
        "benchmarks": rows,
    }
    suffix = f"_{tag}" if tag else ""
    json_path = REPORTS_DIR / f"hardware_benchmark{suffix}.json"
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    # BlackBook Table 4 Markdown
    md_lines = [
        "# Table 4: RTX 3050 Edge Hardware Benchmark (Model 1 — Universal YOLO26s)",
        "",
        f"Generated (UTC): `{payload['generated_at_utc']}` | GPU: `{gpu_name}` | Input: `{imgsz}x{imgsz}` | Warmup: `{warmup}` | Timed: `{runs}` frames",
        "",
        "| Runtime | Artifact | Mean Latency (ms) | P95 Latency (ms) | Throughput (FPS) | Peak VRAM (MB) | Status |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | :--- |",
    ]
    for r in rows:
        mean_s = f"{r['mean_latency_ms']:.2f}" if r["mean_latency_ms"] is not None else "—"
        p95_s = f"{r['p95_latency_ms']:.2f}" if r["p95_latency_ms"] is not None else "—"
        fps_s = f"{r['throughput_fps']:.2f}" if r["throughput_fps"] is not None else "—"
        vram_s = f"{r['peak_vram_mb']:.1f}" if r["peak_vram_mb"] is not None else "—"
        md_lines.append(
            f"| {r['runtime']} | `{r['artifact']}` | {mean_s} | {p95_s} | {fps_s} | {vram_s} | {r['status']} |"
        )

    md_path = REPORTS_DIR / f"hardware_benchmark{suffix}.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"[EXPORT DONE] Saved {json_path.name} and {md_path.name}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Export universal_best.pt and benchmark RTX 3050 runtimes.")
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--test-dir", type=Path, default=DEFAULT_TEST_IMAGES)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--warmup", type=int, default=100)
    parser.add_argument("--runs", type=int, default=200)
    parser.add_argument("--tag", type=str, default="", help="Optional report suffix tag (e.g. v2).")
    args = parser.parse_args()

    tag = args.tag.strip() or ("v2" if "v2" in args.weights.stem.lower() else "")
    log_step = f"export_{tag}" if tag else "export"
    with ProcessLogger(log_step):
        export_and_benchmark(args.weights, args.test_dir, args.imgsz, args.warmup, args.runs, tag=tag)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
