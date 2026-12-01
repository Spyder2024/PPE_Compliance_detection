#!/usr/bin/env python3
"""Phase 3A: Reproducible Ultralytics YOLO26s training runner with OOM fallback & process logging."""

from __future__ import annotations

import argparse
import gc
import random
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import torch
import yaml

from process_logger import ProcessLogger, register_epoch_telemetry

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "02_model_training" / "configs" / "train_universal_3050.yaml"
WEIGHTS_DIR = PROJECT_ROOT / "02_model_training" / "weights"


def _seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def _resolve_path(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (PROJECT_ROOT / p)


def _run_training(model_arg: str, train_kwargs: dict[str, Any]) -> Any:
    from ultralytics import YOLO

    model = YOLO(model_arg)
    register_epoch_telemetry(model, int(train_kwargs.get("epochs", 35)))
    return model.train(**train_kwargs)


def train_from_config(config_path: Path, resume: bool = False) -> Path | None:
    cfg: dict[str, Any] = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    seed = int(cfg.get("seed", 42))
    _seed_everything(seed)

    model_spec = str(cfg.pop("model", "yolo26s.pt"))
    output_weight_name = str(cfg.pop("output_weight_name", "universal_best.pt"))
    output_last_name = str(cfg.pop("output_last_name", "universal_last.pt"))

    data_path = _resolve_path(str(cfg["data"]))
    if not data_path.is_file():
        raise FileNotFoundError(
            f"Dataset YAML not found: {data_path}. Run 01_dataset/scripts/merge_and_remap.py first."
        )
    cfg["data"] = str(data_path)
    if "project" in cfg:
        cfg["project"] = str(_resolve_path(str(cfg["project"])))

    if resume:
        last_candidate = Path(cfg["project"]) / str(cfg.get("name", "universal_yolo26s")) / "weights" / "last.pt"
        if not last_candidate.is_file():
            last_candidate = WEIGHTS_DIR / output_last_name
        if not last_candidate.is_file():
            raise FileNotFoundError(f"--resume requested but no last.pt found at {last_candidate}")
        model_arg = str(last_candidate)
        cfg["resume"] = True
        print(f"[TRAIN] Resuming from checkpoint: {model_arg}", flush=True)
    else:
        model_path = _resolve_path(model_spec)
        model_arg = str(model_path) if model_path.is_file() else model_spec

    print(
        f"[TRAIN] model={model_arg} | config={config_path.name} | "
        f"epochs={cfg.get('epochs')} | batch={cfg.get('batch')} | imgsz={cfg.get('imgsz')} | seed={seed}",
        flush=True,
    )

    try:
        results = _run_training(model_arg, dict(cfg))
    except torch.cuda.OutOfMemoryError:
        orig_batch = int(cfg.get("batch", 16))
        fallback_batch = max(4, orig_batch // 2) if orig_batch >= 16 else 8
        print(
            f"\n[OOM FALLBACK] torch.cuda.OutOfMemoryError at batch={orig_batch}. "
            f"Clearing CUDA cache and retrying automatically with batch={fallback_batch}...",
            flush=True,
        )
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        cfg["batch"] = fallback_batch
        cfg.pop("resume", None)
        results = _run_training(model_arg, dict(cfg))

    save_dir = Path(getattr(results, "save_dir", ""))
    best_pt = save_dir / "weights" / "best.pt"
    last_pt = save_dir / "weights" / "last.pt"

    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    saved_best: Path | None = None
    if best_pt.is_file():
        saved_best = WEIGHTS_DIR / output_weight_name
        shutil.copy2(best_pt, saved_best)
        print(f"[TRAIN] Copied best weights -> {saved_best}", flush=True)
        if output_weight_name != "universal_best.pt":
            deploy_best = WEIGHTS_DIR / "universal_best.pt"
            shutil.copy2(best_pt, deploy_best)
            print(f"[TRAIN] Updated deployment weights -> {deploy_best}", flush=True)
    if last_pt.is_file():
        saved_last = WEIGHTS_DIR / output_last_name
        shutil.copy2(last_pt, saved_last)
        print(f"[TRAIN] Copied last weights -> {saved_last}", flush=True)
    return saved_best


def main() -> int:
    parser = argparse.ArgumentParser(description="Train universal YOLO26s PPE compliance model.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--resume", action="store_true", help="Resume training from last.pt checkpoint.")
    args = parser.parse_args()

    log_step = "train_v2" if "v2" in args.config.stem.lower() else "train"
    with ProcessLogger(log_step):
        train_from_config(args.config, resume=args.resume)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
