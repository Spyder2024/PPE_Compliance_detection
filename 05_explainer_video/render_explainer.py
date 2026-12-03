#!/usr/bin/env python3
"""PaperMorph-aligned 1080p (1920x1080, 30 FPS) Explainer Video Renderer
for the COEP Technological University B.Tech Capstone Project.

Reads:
  - 05_explainer_video/style.json
  - 05_explainer_video/narration.en.json
  - Verified figures in 04_report/assets/ and 02_model_training/reports/plots_v2/

Produces:
  - 05_explainer_video/PPE_Compliance_Explainer.mp4 (1920x1080, 30 FPS, -16 LUFS AAC)
  - 05_explainer_video/PPE_Compliance_Explainer.srt (synced captions)
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = Path(__file__).resolve().parent
CACHE_DIR = OUT_DIR / "cache"
AUDIO_DIR = CACHE_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

STYLE = json.loads((OUT_DIR / "style.json").read_text(encoding="utf-8"))
NARRATION = json.loads((OUT_DIR / "narration.en.json").read_text(encoding="utf-8"))

W, H = 1920, 1080
FPS = 30
LEAD_PAD = 0.35
TRAIL_PAD = 0.50
FADE_SEC = 0.35

# Palette
BG = (248, 250, 252)        # #F8FAFC
SURFACE = (255, 255, 255)   # #FFFFFF
NAVY = (30, 58, 95)         # #1E3A5F
TEAL = (13, 148, 136)       # #0D9488
CRIMSON = (220, 38, 38)     # #DC2626
AMBER = (217, 119, 6)       # #D97706
TEXT = (15, 23, 42)         # #0F172A
MUTED = (71, 85, 105)       # #475569
BORDER = (203, 213, 225)    # #CBD5E1
SOFT_BLUE = (239, 246, 255)
SOFT_TEAL = (240, 253, 250)
SOFT_RED = (254, 242, 242)

# Verified asset paths
ASSETS = {
    "logo": ROOT / "04_report/assets/coep_logo.png",
    "timeline": ROOT / "04_report/assets/figures/fig_1_1_timeline.png",
    "splits": ROOT / "04_report/assets/figures/fig_3_1_dataset_splits.png",
    "pseudo": ROOT / "04_report/assets/figures/fig_3_2_pseudo_labeling.png",
    "samples": ROOT / "04_report/assets/figures/fig_3_3_dataset_samples.png",
    "arch": ROOT / "04_report/assets/figures/fig_4_1_architecture.png",
    "topology": ROOT / "04_report/assets/figures/fig_4_2_deployment_topology.png",
    "ui_overview": ROOT / "04_report/assets/figures/fig_5_1_dashboard_overview.png",
    "ui_triage": ROOT / "04_report/assets/figures/fig_5_2_incident_triage.png",
    "ui_analytics": ROOT / "04_report/assets/figures/fig_5_3_analytics_audit.png",
    "blur": ROOT / "04_report/assets/figures/fig_5_4_privacy_blur_overlay.png",
    "per_class": ROOT / "04_report/assets/figures/fig_6_4_per_class_metrics.png",
    "ablation": ROOT / "04_report/assets/figures/fig_6_5_ablation_reduction.png",
    "cm": ROOT / "04_report/assets/figures/crop_confusion_matrix_normalized.png",
    "results": ROOT / "04_report/assets/figures/crop_results.png",
}


def _load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    fonts_dir = Path(r"C:\Windows\Fonts")
    if mono:
        candidates = [fonts_dir / "consolab.ttf", fonts_dir / "consola.ttf", fonts_dir / "courbd.ttf"]
    elif bold:
        candidates = [fonts_dir / "segoeuib.ttf", fonts_dir / "arialbd.ttf", fonts_dir / "calibrib.ttf"]
    else:
        candidates = [fonts_dir / "segoeui.ttf", fonts_dir / "arial.ttf", fonts_dir / "calibri.ttf"]
    for c in candidates:
        if c.is_file():
            return ImageFont.truetype(str(c), size=size)
    return ImageFont.load_default()


FONT_CACHE: dict[tuple[int, bool, bool], ImageFont.FreeTypeFont] = {}


def F(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, bold, mono)
    if key not in FONT_CACHE:
        FONT_CACHE[key] = _load_font(size, bold, mono)
    return FONT_CACHE[key]


def ease_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def ffprobe_duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        text=True,
    ).strip()
    return float(out)


async def generate_tts_tracks() -> list[dict]:
    """Synthesize all 9 beat narrations with Edge TTS and build synced SRT."""
    voice = NARRATION.get("voice", "en-US-AndrewNeural")
    rate = NARRATION.get("rate", "-2%")
    beats_meta: list[dict] = []

    for beat in NARRATION["beats"]:
        bid = beat["id"]
        raw_mp3 = AUDIO_DIR / f"{bid}_raw.mp3"
        padded_wav = AUDIO_DIR / f"{bid}.wav"
        if not raw_mp3.is_file() or raw_mp3.stat().st_size < 1024:
            comm = edge_tts.Communicate(beat["text"], voice=voice, rate=rate)
            await comm.save(str(raw_mp3))
        speech_dur = ffprobe_duration(raw_mp3)
        total_dur = LEAD_PAD + speech_dur + TRAIL_PAD
        # Pad with exact lead/trail silence at 48 kHz stereo PCM
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(raw_mp3),
                "-af", f"adelay={int(LEAD_PAD*1000)}|{int(LEAD_PAD*1000)},apad=pad_dur={TRAIL_PAD:.3f},atrim=0:{total_dur:.3f}",
                "-ar", "48000", "-ac", "2", str(padded_wav),
            ],
            check=True,
        )
        actual_dur = ffprobe_duration(padded_wav)
        beats_meta.append({
            "id": bid,
            "title": beat["title"],
            "text": beat["text"],
            "wav": padded_wav,
            "speech_dur": speech_dur,
            "duration": actual_dur,
        })
        print(f"[TTS] {bid}: speech={speech_dur:.2f}s -> scene={actual_dur:.2f}s", flush=True)

    # Concatenate all WAVs and apply -16 LUFS loudnorm
    concat_txt = AUDIO_DIR / "concat.txt"
    concat_txt.write_text(
        "\n".join(f"file '{m['wav'].resolve().as_posix()}'" for m in beats_meta),
        encoding="utf-8",
    )
    full_audio = AUDIO_DIR / "narration_full_norm.m4a"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            str(full_audio),
        ],
        check=True,
    )

    # Write synced SRT captions
    def _srt_ts(sec: float) -> str:
        ms = int(round(sec * 1000))
        hh, rem = divmod(ms, 3600_000)
        mm, rem = divmod(rem, 60_000)
        ss, ms = divmod(rem, 1000)
        return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"

    srt_lines: list[str] = []
    cursor = 0.0
    for idx, m in enumerate(beats_meta, start=1):
        start = cursor + LEAD_PAD
        end = cursor + LEAD_PAD + m["speech_dur"]
        srt_lines.append(f"{idx}\n{_srt_ts(start)} --> {_srt_ts(end)}\n{m['text']}\n")
        cursor += m["duration"]
    (OUT_DIR / "PPE_Compliance_Explainer.srt").write_text("\n".join(srt_lines), encoding="utf-8")
    print(f"[AUDIO] Total duration: {cursor:.2f}s ({cursor/60:.2f} min) -> {full_audio.name}", flush=True)
    return beats_meta


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        test = f"{cur} {w}".strip()
        if draw.textlength(test, font=font) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_rounded_card(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int],
                      fill=SURFACE, outline=BORDER, radius: int = 16, width: int = 2) -> None:
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def paste_fit(canvas: Image.Image, img: Image.Image, box: tuple[int, int, int, int],
              zoom: float = 1.0, border_col=BORDER, border_w: int = 2, pad: int = 10) -> None:
    x1, y1, x2, y2 = box
    bw, bh = x2 - x1 - 2 * pad, y2 - y1 - 2 * pad
    iw, ih = img.size
    scale = min(bw / iw, bh / ih) * zoom
    nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
    resized = img.resize((nw, nh), Image.Resampling.BILINEAR)
    # Center crop if zoomed > 1.0
    if nw > bw or nh > bh:
        cx1 = max(0, (nw - bw) // 2)
        cy1 = max(0, (nh - bh) // 2)
        resized = resized.crop((cx1, cy1, min(nw, cx1 + bw), min(nh, cy1 + bh)))
        nw, nh = resized.size
    px = x1 + (x2 - x1 - nw) // 2
    py = y1 + (y2 - y1 - nh) // 2
    d = ImageDraw.Draw(canvas)
    if border_col is not None:
        d.rounded_rectangle((x1, y1, x2, y2), radius=14, fill=SURFACE, outline=border_col, width=border_w)
    if resized.mode == "RGBA":
        canvas.paste(resized, (px, py), resized)
    else:
        canvas.paste(resized, (px, py))


def load_assets() -> dict[str, Image.Image]:
    loaded: dict[str, Image.Image] = {}
    for k, p in ASSETS.items():
        if not p.is_file():
            raise FileNotFoundError(f"Missing required asset: {p}")
        im = Image.open(p)
        im = im.convert("RGBA") if k == "logo" else im.convert("RGB")
        # Downscale oversized 4K PNGs once at load time for fast, crisp 1080p compositing
        if k != "logo" and max(im.size) > 1920:
            s = 1920.0 / max(im.size)
            im = im.resize((int(im.width * s), int(im.height * s)), Image.Resampling.LANCZOS)
        loaded[k] = im
    return loaded


def draw_chrome(canvas: Image.Image, logo: Image.Image, scene_idx: int, total_scenes: int,
                title: str, tag: str, global_prog: float) -> ImageDraw.ImageDraw:
    d = ImageDraw.Draw(canvas)
    # Top navy accent strip
    d.rectangle((0, 0, W, 10), fill=NAVY)
    # Scene tag pill
    d.rounded_rectangle((72, 34, 72 + 190, 74), radius=8, fill=NAVY)
    d.text((92, 42), f"SCENE {scene_idx:02d} / {total_scenes:02d}", font=F(20, bold=True, mono=True), fill=SURFACE)
    d.text((284, 42), tag.upper(), font=F(20, bold=True), fill=TEAL)
    # Title
    d.text((72, 86), title, font=F(44, bold=True), fill=NAVY)
    d.line((72, 148, W - 200, 148), fill=BORDER, width=2)
    # Top-right subtle COEP logo
    lh = 92
    lw = int(logo.width * (lh / logo.height))
    logo_sm = logo.resize((lw, lh), Image.Resampling.LANCZOS)
    canvas.paste(logo_sm, (W - lw - 56, 32), logo_sm)
    # Bottom progress bar + footer
    d.rectangle((0, H - 12, W, H), fill=(226, 232, 240))
    d.rectangle((0, H - 12, int(W * global_prog), H), fill=TEAL)
    d.text((72, H - 44), "COEP Technological University, Pune  |  Department of Mechanical Engineering  |  B.Tech Project (2026)",
           font=F(18), fill=MUTED)
    return d


def render_scene_frame(scene_idx: int, t: float, dur: float, global_prog: float,
                       imgs: dict[str, Image.Image]) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(canvas)
    p = max(0.0, min(1.0, t / max(0.1, dur)))
    logo = imgs["logo"]

    if scene_idx == 1:
        # Scene 1: Title & Hook
        d.rectangle((0, 0, 28, H), fill=NAVY)
        d.rectangle((28, 0, 38, H), fill=TEAL)
        e1 = ease_out(t / 0.8)
        e2 = ease_out((t - 0.4) / 0.8)
        e3 = ease_out((t - 0.9) / 0.8)
        # Prominent COEP Logo
        lh = 210
        lw = int(logo.width * (lh / logo.height))
        logo_big = logo.resize((lw, lh), Image.Resampling.LANCZOS)
        canvas.paste(logo_big, (110, int(90 + (1 - e1) * 30)), logo_big)
        d.text((110 + lw + 42, 125), "COEP TECHNOLOGICAL UNIVERSITY, PUNE", font=F(30, bold=True), fill=NAVY)
        d.text((110 + lw + 42, 168), "Department of Mechanical Engineering  |  B.Tech in Robotics & AI", font=F(24), fill=MUTED)
        d.rounded_rectangle((110 + lw + 42, 214, 110 + lw + 420, 256), radius=8, fill=SOFT_TEAL, outline=TEAL, width=2)
        d.text((110 + lw + 62, 222), "FINAL-YEAR CAPSTONE  ·  DEC 2026", font=F(18, bold=True, mono=True), fill=TEAL)

        # Main Title
        ty = int(350 + (1 - e2) * 35)
        d.text((110, ty), "Real-Time PPE Compliance Monitoring", font=F(62, bold=True), fill=NAVY)
        d.text((110, ty + 78), "Using Object Tracking and Visibility-Aware Video Analytics", font=F(44, bold=True), fill=TEAL)

        # Team & Guide Card
        cy = int(585 + (1 - e3) * 35)
        draw_rounded_card(d, (110, cy, W - 110, cy + 310), fill=SURFACE, outline=BORDER, radius=20, width=2)
        d.text((155, cy + 32), "PROJECT TEAM", font=F(20, bold=True, mono=True), fill=TEAL)
        team = [
            ("More Kshitij", "MIS-612302037"),
            ("Patadiya Vishesh", "MIS-612302042"),
            ("Tanpure Anushka", "MIS-612302062"),
            ("Waghchaure Saraswati", "MIS-612302067"),
        ]
        for i, (nm, mis) in enumerate(team):
            col = i % 2
            row = i // 2
            tx = 155 + col * 520
            r_y = cy + 82 + row * 72
            d.text((tx, r_y), nm, font=F(28, bold=True), fill=TEXT)
            d.text((tx, r_y + 34), mis, font=F(20, mono=True), fill=MUTED)

        d.line((1220, cy + 36, 1220, cy + 274), fill=BORDER, width=2)
        d.text((1265, cy + 32), "PROJECT GUIDE", font=F(20, bold=True, mono=True), fill=TEAL)
        d.text((1265, cy + 86), "Dr. S. S. Mohite", font=F(34, bold=True), fill=NAVY)
        d.text((1265, cy + 138), "Department of Mechanical Engineering", font=F(22), fill=MUTED)
        d.text((1265, cy + 174), "COEP Technological University, Pune", font=F(22), fill=MUTED)
        d.rectangle((0, H - 12, int(W * global_prog), H), fill=TEAL)
        return canvas

    if scene_idx == 2:
        d = draw_chrome(canvas, logo, 2, 9, "Why Naive PPE Detectors Fail in Real Workshops", "Problem Statement", global_prog)
        cards = [
            ("01", "Alert Storms from Flicker", CRIMSON, SOFT_RED,
             "Raw frame-level detectors evaluate each frame independently. Overhead fluorescent flicker and 1-frame tool occlusions emit dozens of duplicate alerts per minute.",
             "Result: Rapid instructor alert fatigue"),
            ("02", "Waist-Up False Shoe Alarms", AMBER, (255, 251, 235),
             "Fixed indoor lathe and bench cameras often capture waist-up views. Simple absence heuristics fire nonstop missing_safety_shoes alarms when feet are outside the frame.",
             "Result: Pervasive false non-compliance"),
            ("03", "Campus Privacy & Biometrics", NAVY, SOFT_BLUE,
             "Storing raw identifiable student faces or extracting Re-ID appearance embeddings violates university Privacy by Design mandates.",
             "Result: Unacceptable surveillance risk"),
        ]
        for idx, (num, head, col, bg_c, body, footer) in enumerate(cards):
            e = ease_out((t - idx * 3.0) / 0.8)
            x1 = 72 + idx * 604
            x2 = x1 + 568
            y1 = int(210 + (1 - e) * 45)
            y2 = y1 + 740
            draw_rounded_card(d, (x1, y1, x2, y2), fill=SURFACE, outline=col, radius=20, width=3)
            d.rounded_rectangle((x1 + 32, y1 + 32, x1 + 124, y1 + 92), radius=12, fill=col)
            d.text((x1 + 54, y1 + 42), num, font=F(32, bold=True, mono=True), fill=SURFACE)
            d.text((x1 + 32, y1 + 122), head, font=F(32, bold=True), fill=TEXT)
            ly = y1 + 190
            for ln in wrap_text(d, body, F(24), 500):
                d.text((x1 + 32, ly), ln, font=F(24), fill=MUTED)
                ly += 38
            d.rounded_rectangle((x1 + 32, y2 - 110, x2 - 32, y2 - 36), radius=12, fill=bg_c, outline=col, width=2)
            d.text((x1 + 52, y2 - 88), footer, font=F(22, bold=True), fill=col)
        return canvas

    if scene_idx == 3:
        d = draw_chrome(canvas, logo, 3, 9, "6-Source Dataset Curation & 10-Class Taxonomy", "Dataset Engineering", global_prog)
        # Left panel: visual alternating samples -> splits
        if p < 0.52:
            paste_fit(canvas, imgs["samples"], (72, 180, 1130, 870), zoom=1.0 + 0.04 * (p / 0.52))
            cap = "Held-Out Test Samples Across All 6 Curated Sources (Canonical 10-Class Ground Truth)"
        else:
            paste_fit(canvas, imgs["splits"], (72, 180, 1130, 870), zoom=1.0 + 0.03 * ((p - 0.52) / 0.48))
            cap = "Stratified 80/10/10 Per-Source Split: 11,675 Train / 1,460 Val / 1,457 Test"
        d.text((72, 888), cap, font=F(20, bold=True), fill=MUTED)

        # Right panel: KPIs + 10-class taxonomy
        draw_rounded_card(d, (1170, 180, W - 72, 340), fill=NAVY, outline=NAVY, radius=18)
        d.text((1205, 200), "14,592", font=F(56, bold=True, mono=True), fill=SURFACE)
        d.text((1205, 272), "Unique Deduplicated Images (from 36,460 raw)", font=F(21), fill=(203, 213, 225))

        draw_rounded_card(d, (1170, 368, W - 72, 600), fill=SOFT_BLUE, outline=NAVY, radius=18, width=2)
        d.text((1205, 392), "4 ANATOMICAL VISIBILITY ANCHORS (0-3)", font=F(20, bold=True, mono=True), fill=NAVY)
        anchors = ["0: person", "1: face (blur + head gate)", "2: hands (gloves gate)", "3: foot (safety_shoes gate)"]
        for i, a in enumerate(anchors):
            d.text((1215, 438 + i * 36), f"•  {a}", font=F(23, mono=True), fill=TEXT)

        draw_rounded_card(d, (1170, 628, W - 72, 920), fill=SOFT_TEAL, outline=TEAL, radius=18, width=2)
        d.text((1205, 652), "6 LAB PPE CLASSES (4-9)", font=F(20, bold=True, mono=True), fill=TEAL)
        ppes = ["4: safety_glasses", "5: apron_coat", "6: gloves", "7: safety_shoes", "8: welding_helmet", "9: earmuffs"]
        for i, c in enumerate(ppes):
            d.text((1215, 698 + i * 34), f"•  {c}", font=F(22, mono=True), fill=TEXT)
        return canvas

    if scene_idx == 4:
        d = draw_chrome(canvas, logo, 4, 9, "2-Teacher Bidirectional Pseudo-Labeling", "Cross-Dataset Bridging", global_prog)
        paste_fit(canvas, imgs["pseudo"], (72, 185, 1180, 910), zoom=1.0 + 0.03 * p)
        # Right cards
        draw_rounded_card(d, (1215, 185, W - 72, 390), fill=SURFACE, outline=NAVY, radius=18, width=2)
        d.text((1248, 210), "TEACHER A  (teacher_a_sh17.pt)", font=F(20, bold=True, mono=True), fill=NAVY)
        ly = 250
        for ln in wrap_text(d, "Trained on SH17 train split. Projected missing person, face, hands, safety_shoes & safety_glasses onto 5,282 non-SH17 train images.", F(22), 570):
            d.text((1248, ly), ln, font=F(22), fill=MUTED)
            ly += 32

        draw_rounded_card(d, (1215, 415, W - 72, 620), fill=SURFACE, outline=TEAL, radius=18, width=2)
        d.text((1248, 440), "TEACHER B  (0.977 val AP@0.5)", font=F(20, bold=True, mono=True), fill=TEAL)
        ly = 480
        for ln in wrap_text(d, "Trained on lab/apron splits. Projected missing apron_coat boxes onto 1,730 SH17, welding & Kaggle train images.", F(22), 570):
            d.text((1248, ly), ln, font=F(22), fill=MUTED)
            ly += 32

        draw_rounded_card(d, (1215, 645, W - 72, 910), fill=NAVY, outline=NAVY, radius=18)
        d.text((1248, 675), "+7,089 Train-Only Boxes", font=F(38, bold=True, mono=True), fill=SURFACE)
        d.text((1248, 735), "80,943  ->  88,032 Total Instances", font=F(24, bold=True), fill=(94, 234, 212))
        d.text((1248, 785), "Thresholds: conf >= 0.65, IoU < 0.45", font=F(21, mono=True), fill=(203, 213, 225))
        d.text((1248, 825), "Val & Test Splits: 100% Untouched Human Labels", font=F(21, bold=True), fill=SURFACE)
        return canvas

    if scene_idx == 5:
        d = draw_chrome(canvas, logo, 5, 9, "Visibility-Aware Compliance & 2.0s Hysteresis", "Spatial-Temporal Logic", global_prog)
        # Left: 3-state gate + rules
        states = [
            ("COMPLIANT", TEAL, SOFT_TEAL, "Required PPE matched in anatomical sub-zone (IoA >= 0.30; apron_coat Overlap_min >= 0.25 over 0.15-0.85 h_p)."),
            ("NOT_VISIBLE", MUTED, (241, 245, 249), "Edge-clipped within 15 px margin or body-part anchor absent (waist-up / bench occlusion) -> skipped cleanly."),
            ("VIOLATION", CRIMSON, SOFT_RED, "Anchor visible & required PPE absent under strict logical OR -> buffered into 2.0 s (75%) sliding window."),
        ]
        for idx, (st, col, bg_c, desc) in enumerate(states):
            y1 = 188 + idx * 185
            draw_rounded_card(d, (72, y1, 930, y1 + 162), fill=bg_c, outline=col, radius=16, width=2)
            d.rounded_rectangle((98, y1 + 22, 330, y1 + 66), radius=8, fill=col)
            d.text((116, y1 + 30), st, font=F(22, bold=True, mono=True), fill=SURFACE)
            ly = y1 + 78
            for ln in wrap_text(d, desc, F(21), 810):
                d.text((98, ly), ln, font=F(21), fill=TEXT)
                ly += 30

        draw_rounded_card(d, (72, 755, 930, 935), fill=NAVY, outline=NAVY, radius=16)
        d.text((104, 778), "HYSTERESIS & COOLDOWN CONFIRMATION", font=F(20, bold=True, mono=True), fill=(94, 234, 212))
        d.text((104, 820), "Window W = 2.0 s  |  Samples >= 4  |  Ratio >= 75%  |  Cooldown = 60 s", font=F(19, bold=True, mono=True), fill=SURFACE)
        d.text((104, 868), "Ablation Result: 98.24% Alert Reduction (2,616 -> 46 alerts)", font=F(24, bold=True), fill=(253, 224, 71))

        # Right: Ablation chart
        paste_fit(canvas, imgs["ablation"], (968, 188, W - 72, 935), zoom=1.0 + 0.04 * p)
        return canvas

    if scene_idx == 6:
        d = draw_chrome(canvas, logo, 6, 9, "Edge Architecture, Privacy Blur & Dual Mode", "System Architecture", global_prog)
        if p < 0.36:
            paste_fit(canvas, imgs["arch"], (72, 185, W - 72, 820), zoom=1.0 + 0.02 * (p / 0.36))
            note = "Deterministic 4 FPS Edge Hot Path (Ring Buffer maxsize=1) Decoupled from FastAPI SQLite WAL & React UI"
        elif p < 0.68:
            paste_fit(canvas, imgs["blur"], (72, 185, 1200, 840), zoom=1.0 + 0.03 * ((p - 0.36) / 0.32))
            draw_rounded_card(d, (1240, 185, W - 72, 840), fill=SURFACE, outline=TEAL, radius=18, width=2)
            d.text((1275, 220), "PRIVACY BY DESIGN", font=F(24, bold=True, mono=True), fill=TEAL)
            bullets = [
                "Zero facial recognition; anonymous ByteTrack Track_IDs only.",
                "Pre-write 51x51 Gaussian blur on every detected face box.",
                "Upper-25% person-box fallback if profile view misses face.",
                "48-hour automatic TTL evidence cleanup + X-API-Key auth.",
                "8/8 source-level security audit findings remediated.",
            ]
            ly = 290
            for b in bullets:
                for ln in wrap_text(d, f"•  {b}", F(23), 535):
                    d.text((1275, ly), ln, font=F(23), fill=TEXT)
                    ly += 34
                ly += 18
            note = "Pre-Write Privacy Anonymization Before Any JPEG Hits Disk, MJPEG Stream, or Telegram"
        else:
            paste_fit(canvas, imgs["topology"], (72, 185, W - 72, 820), zoom=1.0 + 0.02 * ((p - 0.68) / 0.32))
            note = "Dual Deployment Mode: Local RTX 3050 Workstation vs. Cloud GPU + Zero-GPU Classroom Capture Agent (WSS TLS)"

        draw_rounded_card(d, (72, 855, W - 72, 945), fill=NAVY, outline=NAVY, radius=14)
        d.text((104, 882), note, font=F(24, bold=True), fill=SURFACE)
        return canvas

    if scene_idx == 7:
        d = draw_chrome(canvas, logo, 7, 9, "Real-Time React Command Center", "Operations Console", global_prog)
        if p < 0.35:
            paste_fit(canvas, imgs["ui_overview"], (72, 180, W - 72, 850), zoom=1.0 + 0.02 * (p / 0.35))
            cap = "Tab 1 — Operations Overview: Live Telemetry Bar, Active v2 Model Pill, Offline Chime & Dual Camera Bays"
        elif p < 0.70:
            paste_fit(canvas, imgs["ui_triage"], (72, 180, W - 72, 850), zoom=1.0 + 0.02 * ((p - 0.35) / 0.35))
            cap = "Tab 2 — Incident Triage Feed: Blurred Evidence Thumbnails, Live WebSocket Toast & Atomic Bulk Triage / Clear"
        else:
            paste_fit(canvas, imgs["ui_analytics"], (72, 180, W - 72, 850), zoom=1.0 + 0.02 * ((p - 0.70) / 0.30))
            cap = "Tab 3 — Compliance Analytics & Audit: Lazy-Loaded Recharts (13.45 kB gzipped), Shift Summary & Safe CSV Export"
        draw_rounded_card(d, (72, 870, W - 72, 950), fill=SOFT_TEAL, outline=TEAL, radius=14, width=2)
        d.text((102, 895), cap, font=F(23, bold=True), fill=NAVY)
        return canvas

    if scene_idx == 8:
        d = draw_chrome(canvas, logo, 8, 9, "Verified Held-Out Results & RTX 3050 Benchmarks", "Experimental Evaluation", global_prog)
        kpis = [
            ("0.7004", "Held-Out mAP@0.5", NAVY),
            ("0.5001", "mAP@0.5:0.95 (+0.0166)", TEAL),
            ("63.50 FPS", "FP32 (15.75 ms) RTX 3050", NAVY),
            ("71.3 MB", "FP16 Tensor VRAM (56.76 FPS)", TEAL),
            ("25 / 25", "Automated Unit Tests Pass", TEAL),
        ]
        for i, (val, lbl, col) in enumerate(kpis):
            x1 = 72 + i * 360
            x2 = x1 + 338
            draw_rounded_card(d, (x1, 178, x2, 312), fill=col, outline=col, radius=16)
            d.text((x1 + 24, 198), val, font=F(40, bold=True, mono=True), fill=SURFACE)
            d.text((x1 + 24, 260), lbl, font=F(18, bold=True), fill=(226, 232, 240))

        paste_fit(canvas, imgs["per_class"], (72, 342, 1080, 945), zoom=1.0 + 0.02 * p)
        paste_fit(canvas, imgs["cm"], (1110, 342, W - 72, 945), zoom=1.0 + 0.02 * p)
        return canvas

    # Scene 9: Future Scope & Closing
    d = draw_chrome(canvas, logo, 9, 9, "Future Scope & Campus Deployment Roadmap", "Conclusions & Next Steps", global_prog)
    roadmap = [
        ("01", "COEP Model 2 & Apd 300", "Fine-tune on pre-blurred COEP lathe & welding clips; run Apd 300 OOD benchmark to lift eyewear & shoe recall."),
        ("02", "TensorRT FP16 Export", "Compile universal_best.engine on deployment hosts to increase concurrent multi-bay camera density."),
        ("03", "Async Qwen2.5-VL Gate", "Off-loop Vision-Language verification on post-hysteresis NEW snapshots to double-check clear safety glasses."),
        ("04", "ESP32 / MQTT Lab Beacon", "Drive physical visual stack-lights or local buzzers inside welding booths for instant floor feedback."),
    ]
    for i, (num, head, desc) in enumerate(roadmap):
        x1 = 72 + (i % 2) * 560
        y1 = 195 + (i // 2) * 245
        draw_rounded_card(d, (x1, y1, x1 + 530, y1 + 220), fill=SURFACE, outline=NAVY if i % 2 == 0 else TEAL, radius=16, width=2)
        d.text((x1 + 26, y1 + 22), f"{num}  |  {head}", font=F(24, bold=True), fill=NAVY if i % 2 == 0 else TEAL)
        ly = y1 + 72
        for ln in wrap_text(d, desc, F(21), 478):
            d.text((x1 + 26, ly), ln, font=F(21), fill=MUTED)
            ly += 31

    # Right Closing Card with COEP Logo
    draw_rounded_card(d, (1220, 195, W - 72, 920), fill=NAVY, outline=NAVY, radius=22)
    lh = 185
    lw = int(logo.width * (lh / logo.height))
    logo_c = logo.resize((lw, lh), Image.Resampling.LANCZOS)
    canvas.paste(logo_c, (1220 + (W - 72 - 1220 - lw) // 2, 240), logo_c)
    d.text((1315, 455), "Thank You for Watching", font=F(38, bold=True), fill=SURFACE)
    d.text((1268, 520), "Department of Mechanical Engineering", font=F(22), fill=(203, 213, 225))
    d.text((1272, 554), "COEP Technological University, Pune", font=F(22, bold=True), fill=(94, 234, 212))
    d.line((1270, 610, W - 122, 610), fill=(71, 85, 105), width=2)
    d.text((1270, 635), "Guide: Dr. S. S. Mohite", font=F(24, bold=True), fill=SURFACE)
    for j, member in enumerate(STYLE["team"]):
        d.text((1270, 685 + j * 38), member, font=F(20, mono=True), fill=(226, 232, 240))
    return canvas


def main() -> None:
    # Clear proxy env vars so Edge TTS connects directly over TLS
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        os.environ.pop(k, None)

    imgs = load_assets()
    logo_sm = imgs["logo"].resize((int(imgs["logo"].width * (92 / imgs["logo"].height)), 92), Image.Resampling.LANCZOS)
    imgs["_logo_sm"] = logo_sm
    print(f"[ASSETS] Verified {len(imgs)}/15 visual assets on disk.", flush=True)

    beats = asyncio.run(generate_tts_tracks())
    total_dur = sum(b["duration"] for b in beats)
    total_frames = int(round(total_dur * FPS))

    out_mp4 = OUT_DIR / "PPE_Compliance_Explainer.mp4"
    full_audio = AUDIO_DIR / "narration_full_norm.m4a"

    ffmpeg_cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-i", str(full_audio),
        "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ]
    print(f"[RENDER] Streaming {total_frames} frames ({total_dur:.2f}s @ {FPS} FPS) to {out_mp4.name}...", flush=True)
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    fade_frames = int(FADE_SEC * FPS)
    prev_last: Image.Image | None = None
    frame_cursor = 0

    for s_idx, beat in enumerate(beats, start=1):
        s_frames = int(round(beat["duration"] * FPS))
        s_dur = beat["duration"]
        print(f"  -> Scene {s_idx}/9 ({beat['id']}): {s_frames} frames ({s_dur:.2f}s)", flush=True)
        for f in range(s_frames):
            t_local = f / FPS
            g_prog = min(1.0, (frame_cursor + f) / max(1, total_frames - 1))
            frame = render_scene_frame(s_idx, t_local, s_dur, g_prog, imgs)
            if prev_last is not None and f < fade_frames:
                alpha = f / fade_frames
                frame = Image.blend(prev_last, frame, alpha)
            proc.stdin.write(frame.tobytes())
            if f == s_frames - 1:
                prev_last = frame
        frame_cursor += s_frames

    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg failed with exit code {ret}")
    print(f"[DONE] Rendered {out_mp4} ({out_mp4.stat().st_size:,} bytes)", flush=True)


if __name__ == "__main__":
    main()
