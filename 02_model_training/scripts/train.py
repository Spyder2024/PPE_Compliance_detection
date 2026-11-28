#!/usr/bin/env python3
"""Reproducible Ultralytics YOLO26 training runner."""

from __future__ import annotations

import argparse
import random
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "02_model_training" / "configs" / "train_universal_3050.yaml"
WEIGHTS_DIR = PROJECT_ROOT / "02_model_training" / "weights"


def _seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except ImportError:
        pass


def _resolve_path(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (PROJECT_ROOT / p)


def train_from_config(config_path: Path) -> Path | None:
    cfg: dict[str, Any] = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    seed = int(cfg.get("seed", 42))
    _seed_everything(seed)

    model_spec = str(cfg.pop("model", "yolo26n.pt"))
    output_weight_name = str(cfg.pop("output_weight_name", "universal_best.pt"))

    data_path = _resolve_path(str(cfg["data"]))
    if not data_path.is_file():
        raise FileNotFoundError(
            f"Dataset YAML not found: {data_path}. Run 01_dataset/scripts/merge_and_remap.py first."
        )
    cfg["data"] = str(data_path)
    if "project" in cfg:
        cfg["project"] = str(_resolve_path(str(cfg["project"])))

    model_path = _resolve_path(model_spec)
    model_arg = str(model_path) if model_path.is_file() else model_spec

    from ultralytics import YOLO

    print(f"[TRAIN] Loading model={model_arg} | config={config_path.name} | seed={seed}")
    model = YOLO(model_arg)
    results = model.train(**cfg)

    save_dir = Path(getattr(results, "save_dir", ""))
    best_pt = save_dir / "weights" / "best.pt"
    if best_pt.is_file():
        WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
        dst = WEIGHTS_DIR / output_weight_name
        shutil.copy2(best_pt, dst)
        print(f"[TRAIN] Saved best checkpoint to {dst}")
        return dst
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Train YOLO26 PPE compliance model.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    train_from_config(args.config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
