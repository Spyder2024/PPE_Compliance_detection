#!/usr/bin/env python3
"""Build a 40-second, 10 FPS (400-frame) industrial + welding demo video at
03_deployment/storage/demo_lab_feed.mp4 from held-out 01_dataset/merged/images/test/.

Mix (0% medical/clinical ppe_by_laboratory):
  - 45% (180 frames / 6 scenes) ppe_welding (weld_*)
  - 35% (140 frames / 5 scenes) sh17 industrial floor (sh17_*)
  - 20% (80 frames / 3 scenes) ppe_detection_ua / masters_lab_ppe workshop aprons (ua_*, mlab_*)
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
    if len(workshop_pool) < 3:
        workshop_pool = [p for p in all_imgs if p.name.startswith("ua_") or p.name.startswith("mlab_")]

    rng.shuffle(weld_pool)
    rng.shuffle(sh17_pool)
    rng.shuffle(workshop_pool)

    # 14 scenes totaling exactly 400 frames (40.0s @ 10 FPS)
    weld_scenes = [(p, 30, "ppe_welding") for p in weld_pool[:6]]           # 180 frames = 45.0%
    sh17_scenes = [(p, 28, "sh17") for p in sh17_pool[:5]]                  # 140 frames = 35.0%
    workshop_scenes = [
        (workshop_pool[0], 27, "workshop_apron"),
        (workshop_pool[1], 27, "workshop_apron"),
        (workshop_pool[2], 26, "workshop_apron"),
    ]                                                                       # 80 frames = 20.0%

    # Interleave scenes so the demo alternates naturally across industrial bays
    schedule: list[tuple[Path, int, str]] = []
    for i in range(6):
        if i < len(weld_scenes):
            schedule.append(weld_scenes[i])
        if i < len(sh17_scenes):
            schedule.append(sh17_scenes[i])
        if i < len(workshop_scenes):
            schedule.append(workshop_scenes[i])

    OUT_VIDEO.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(
        str(OUT_VIDEO),
        cv2.VideoWriter_fourcc(*"mp4v"),
        float(FPS),
        (FRAME_W, FRAME_H),
    )
    if not writer.isOpened():
        raise RuntimeError(f"Could not open VideoWriter at {OUT_VIDEO}")

    counts: dict[str, int] = {"ppe_welding": 0, "sh17": 0, "workshop_apron": 0, "ppe_by_laboratory": 0}
    total_frames = 0
    try:
        for img_path, hold_frames, group in schedule:
            img = cv2.imread(str(img_path))
            if img is None:
                continue
            base = _letterbox(img)
            for f_idx in range(hold_frames):
                # Subtle 1px horizontal pan jitter every 10 frames for natural ByteTrack motion
                dx = (f_idx % 3) - 1
                frame = np.roll(base, dx, axis=1)
                writer.write(frame)
                counts[group] += 1
                total_frames += 1
    finally:
        writer.release()

    print(
        f"[DEMO] Built {OUT_VIDEO} | {total_frames} frames ({total_frames / FPS:.1f}s @ {FPS} FPS) | "
        f"breakdown={counts}",
        flush=True,
    )
    return counts


if __name__ == "__main__":
    build_demo_video()
