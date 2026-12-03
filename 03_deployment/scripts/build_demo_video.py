#!/usr/bin/env python3
"""Build a 150-second (2.5-minute), 10 FPS (1,500-frame) industrial + welding demo video
at 03_deployment/storage/demo_lab_feed.mp4 from 50 diverse held-out test images in
01_dataset/merged/images/test/ (filtering to images containing >=1 person label).

Exact 50-scene mix (3.0s = 30 frames per scene @ 10 FPS; 0% clinical ppe_by_laboratory):
  - 40% (20 scenes / 600 frames) ppe_welding (weld_*)
  - 30% (15 scenes / 450 frames) sh17 industrial floor (sh17_*)
  - 20% (10 scenes / 300 frames) ppe_detection_ua & masters_lab_ppe (ua_*, mlab_*)
  - 10% ( 5 scenes / 150 frames) kaggle_ppe_v1 (kag_*)
"""

from __future__ import annotations

import random
from pathlib import Path

import cv2
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEST_IMG_DIR = PROJECT_ROOT / "01_dataset" / "merged" / "images" / "test"
TEST_LBL_DIR = PROJECT_ROOT / "01_dataset" / "merged" / "labels" / "test"
OUT_VIDEO = PROJECT_ROOT / "03_deployment" / "storage" / "demo_lab_feed.mp4"

FPS = 10
HOLD_FRAMES = 30  # 3.0 seconds per scene @ 10 FPS
FRAME_W, FRAME_H = 1280, 720
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".webp"}


def _letterbox(img: np.ndarray, w: int = FRAME_W, h: int = FRAME_H) -> np.ndarray:
    ih, iw = img.shape[:2]
    scale = min(w / iw, h / ih)
    nw, nh = int(round(iw * scale)), int(round(ih * scale))
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((h, w, 3), dtype=np.uint8)
    x0 = (w - nw) // 2
    y0 = (h - nh) // 2
    canvas[y0 : y0 + nh, x0 : x0 + nw] = resized
    return canvas


def _has_person_box(lbl_path: Path) -> bool:
    if not lbl_path.is_file():
        return False
    for ln in lbl_path.read_text(encoding="utf-8").splitlines():
        parts = ln.strip().split()
        if len(parts) >= 5 and parts[0] == "0":
            return True
    return False


def build_demo_video(seed: int = 42) -> dict[str, int]:
    if not TEST_IMG_DIR.is_dir():
        raise FileNotFoundError(f"Test images directory not found: {TEST_IMG_DIR}")

    rng = random.Random(seed)
    all_imgs = sorted(
        p for p in TEST_IMG_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
    )

    weld_pool = [p for p in all_imgs if p.name.startswith("weld_") and _has_person_box(TEST_LBL_DIR / f"{p.stem}.txt")]
    sh17_pool = [p for p in all_imgs if p.name.startswith("sh17_") and _has_person_box(TEST_LBL_DIR / f"{p.stem}.txt")]
    workshop_pool = [
        p for p in all_imgs
        if (p.name.startswith("ua_") or p.name.startswith("mlab_"))
        and _has_person_box(TEST_LBL_DIR / f"{p.stem}.txt")
    ]
    kaggle_pool = [p for p in all_imgs if p.name.startswith("kag_") and _has_person_box(TEST_LBL_DIR / f"{p.stem}.txt")]

    rng.shuffle(weld_pool)
    rng.shuffle(sh17_pool)
    rng.shuffle(workshop_pool)
    rng.shuffle(kaggle_pool)

    # 50 scenes totaling 1,500 frames (150.0s = 2.5 min @ 10 FPS)
    schedule: list[tuple[Path, int, str]] = (
        [(p, HOLD_FRAMES, "ppe_welding") for p in weld_pool[:20]]
        + [(p, HOLD_FRAMES, "sh17") for p in sh17_pool[:15]]
        + [(p, HOLD_FRAMES, "workshop_apron") for p in workshop_pool[:10]]
        + [(p, HOLD_FRAMES, "kaggle_ppe_v1") for p in kaggle_pool[:5]]
    )
    rng.shuffle(schedule)

    OUT_VIDEO.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(
        str(OUT_VIDEO),
        cv2.VideoWriter_fourcc(*"mp4v"),
        float(FPS),
        (FRAME_W, FRAME_H),
    )
    if not writer.isOpened():
        raise RuntimeError(f"Could not open VideoWriter at {OUT_VIDEO}")

    scene_counts: dict[str, int] = {
        "ppe_welding": 0,
        "sh17": 0,
        "workshop_apron": 0,
        "kaggle_ppe_v1": 0,
        "ppe_by_laboratory": 0,
    }
    total_frames = 0
    try:
        for img_path, hold_frames, group in schedule:
            img = cv2.imread(str(img_path))
            if img is None:
                continue
            base = _letterbox(img)
            scene_counts[group] += 1
            for f_idx in range(hold_frames):
                # Subtle 1px horizontal pan jitter for natural ByteTrack motion
                dx = (f_idx % 3) - 1
                frame = np.roll(base, dx, axis=1)
                writer.write(frame)
                total_frames += 1
    finally:
        writer.release()

    total_scenes = sum(scene_counts.values())
    print(
        f"[DEMO] Built {OUT_VIDEO} | {total_scenes} scenes | {total_frames} frames "
        f"({total_frames / FPS:.1f}s @ {FPS} FPS) | scenes={scene_counts}",
        flush=True,
    )
    return scene_counts


if __name__ == "__main__":
    build_demo_video()
