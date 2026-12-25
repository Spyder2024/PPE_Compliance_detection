# Real-Time PPE Compliance Monitoring Using Object Tracking and Visibility-Aware Video Analytics

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![YOLO26s](https://img.shields.io/badge/Detector-YOLO26s%20%2B%20ByteTrack-0D9488)](https://github.com/ultralytics/ultralytics)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%2B%20SQLite%20WAL-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React + Vite](https://img.shields.io/badge/Console-React%20%2B%20Vite-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![RTX 3050](https://img.shields.io/badge/Edge%20Throughput-63.5%20FPS%20FP32-76B900?logo=nvidia&logoColor=white)](#performance--hardware-benchmarks)
[![Alert Reduction](https://img.shields.io/badge/Alert%20Storm%20Reduction-98.24%25-1E3A5F)](#performance--hardware-benchmarks)
[![Privacy](https://img.shields.io/badge/Privacy-Zero%20Biometrics%20%7C%2051x51%20Blur-DC2626)](#privacy-by-design--security)

A production-grade, privacy-first **Personal Protective Equipment (PPE) compliance monitoring system** engineered for indoor manufacturing, machining, and welding laboratories.

Unlike naive frame-by-frame detectors that trigger alert storms on single-frame flicker, fire false `missing_safety_shoes` alarms whenever a worker's legs are occluded behind a lathe bench, and expose identifiable student faces on disk, this system combines a **10-class visibility-anchor taxonomy**, **visibility-gated strict `OR` compliance logic**, **2.0 s sliding-window hysteresis**, and **in-memory pre-write Gaussian face blurring** into a decoupled real-time edge-to-web stack.

---

## Key Engineering Highlights

- **Visibility-Aware 10-Class Taxonomy:** Explicitly separates **4 anatomical visibility anchors** (`person`, `face`, `hands`, `foot`) from **6 laboratory PPE classes** (`safety_glasses`, `apron_coat`, `gloves`, `safety_shoes`, `welding_helmet`, `earmuffs`), unified across 6 curated sources (**14,592** SHA-256 deduplicated images).
- **2-Teacher Bidirectional Pseudo-Labeling:** Bridges cross-dataset partial-annotation bias by injecting **+7,089** train-only pseudo-labels (`80,943 → 88,032` boxes) while keeping `val` (`1,460` imgs) and `test` (`1,457` imgs) **100% human-verified ground truth**.
- **Occlusion-Safe Compliance & Hysteresis:** Enforces 3-state evaluation (`COMPLIANT` / `VIOLATION` / `NOT_VISIBLE`), 15 px bottom-edge footwear guards, expanded `apron_coat` torso overlap (`0.15–0.85 h_p`), strict logical `OR` alerting, and a **2.0 s (75%) sliding window + 60 s per-track cooldown** — cutting raw alert storms by **98.24%** (`2,616 → 46`).
- **Privacy-by-Design Hot Path:** Zero facial recognition, zero biometric templates, ephemeral anonymous `Track_ID`s, mandatory **`51×51` Gaussian face blur** (with upper-25% head fallback) applied **in memory before disk or network write**, and automatic **48-hour TTL** evidence expiration.
- **Dual Deployment Topology:** Runs identically **100% offline on a local RTX 3050 PC** or in **Cloud GPU mode** fed by a zero-GPU lab capture agent over an encrypted **Caddy WSS TLS** tunnel.

---

## System Architecture

<p align="center">
  <img src="04_report/assets/figures/fig_4_1_architecture.png" alt="Decoupled Edge-to-Web Architecture" width="94%"/>
</p>

1. **Deterministic Edge Hot Path (`03_deployment/edge_worker/`):** Threaded capture with a drop-oldest ring buffer (`maxsize=1`), 4 FPS pacing, `YOLO26s + ByteTrack`, ROI-aware & visibility-gated compliance engine, and pre-write `51×51` Gaussian privacy blur.
2. **Async Safety API & Persistence (`03_deployment/backend/`):** FastAPI REST + WebSocket hub backed by **SQLite in WAL mode**, persistent `DiskRetryQueue` for outage resilience, Telegram alert dispatch, and 48-hour retention enforcement.
3. **Zero-ML React Command Center (`03_deployment/frontend/`):** Pure web client (zero OpenCV/PyTorch dependencies) providing live dual-bay anonymized MJPEG streams (`lathe_bay_01` + on-demand `live_camera_01` webcam), real-time WebSocket alerts with offline Web Audio chimes, bulk incident triage, and shift compliance analytics with CSV export.

### Live Command Center & Privacy Preview

| Operations Overview (Dual Camera Bays) | Incident Triage & Bulk Review |
| :---: | :---: |
| <img src="04_report/assets/figures/fig_5_1_dashboard_overview.png" alt="Operations Overview" width="100%"/> | <img src="04_report/assets/figures/fig_5_2_incident_triage.png" alt="Incident Triage" width="100%"/> |

| Compliance Analytics & Shift Audit | Pre-Write `51×51` Privacy Blur Overlay |
| :---: | :---: |
| <img src="04_report/assets/figures/fig_5_3_analytics_audit.png" alt="Compliance Analytics" width="100%"/> | <img src="04_report/assets/figures/fig_5_4_privacy_blur_overlay.png" alt="Privacy Blur Overlay" width="100%"/> |

---

## Dataset Curation & 10-Class Taxonomy

| Role | Class ID | Canonical Name | Purpose |
| :--- | :---: | :--- | :--- |
| **Visibility Anchor** | `0` | `person` | Primary tracked worker & ROI containment anchor |
| **Visibility Anchor** | `1` | `face` | Eyes/head visibility gate & privacy blur target |
| **Visibility Anchor** | `2` | `hands` | Bare-hand visibility gate (triggers `missing_gloves`) |
| **Visibility Anchor** | `3` | `foot` | Bare/unprotected foot visibility gate (guarded by 15 px bottom-edge cutoff) |
| **Lab PPE** | `4` | `safety_glasses` | Eye protection for machining & bench work |
| **Lab PPE** | `5` | `apron_coat` | Workshop apron / lab coat (expanded `0.15–0.85 h_p` torso overlap) |
| **Lab PPE** | `6` | `gloves` | Hand protection |
| **Lab PPE** | `7` | `safety_shoes` | Footwear protection (suppressed to `NOT_VISIBLE` when legs are occluded) |
| **Lab PPE** | `8` | `welding_helmet` | Arc-welding face & eye shield |
| **Lab PPE** | `9` | `earmuffs` | Hearing protection for high-dB bays |

- **6 Curated Sources:** `SH17`, `PPE by Laboratory`, `PPE Detection UA`, `Masters Lab PPE`, `PPE Welding`, and `Kaggle PPE v1` (`36,460` raw → **14,592** unique SHA-256 deduplicated images: `11,675` train / `1,460` val / `1,457` test).
- **2-Teacher Pseudo-Labeling:** Teacher A (SH17 specialist) + Teacher B (Lab Apron specialist, `0.977` val AP@0.5) added **+7,089** missing boxes strictly to `train/`, lifting held-out `mAP@0.5:0.95` by `+0.0166` over the v1 baseline without synthetic leakage into `val`/`test`.

---

## Performance & Hardware Benchmarks

All metrics below are measured on the **100% human-labeled held-out test set (`1,457` images)** and benchmarked on a commodity **NVIDIA RTX 3050 (6 GB VRAM)** laptop GPU.

### Held-Out Detection Metrics (`YOLO26s` Model 1 v2)

| Metric | Value | Highlighted Per-Class AP@0.5 | Value |
| :--- | :---: | :--- | :---: |
| **Overall mAP@0.5** | **`0.7004`** | `apron_coat` | **`0.9150`** |
| **Overall mAP@0.5:0.95** | **`0.5001`** | `welding_helmet` | **`0.9049`** |
| **Mean Precision** | **`0.7336`** | `gloves` | **`0.8550`** |
| **Mean Recall** | **`0.6290`** | `safety_glasses` | **`0.7295`** |

### RTX 3050 Edge Throughput & Temporal Ablation

| Benchmark | Measured Result |
| :--- | :--- |
| **FP32 Inference Throughput (`640×640`)** | **`63.50 FPS`** (`15.75 ms` mean latency) |
| **FP16 Inference Throughput (`640×640`)** | **`56.76 FPS`** (`71.3 MB` tensor VRAM) |
| **Live End-to-End Pipeline VRAM (NVML)** | **`528.9 MB`** (full stack) |
| **Temporal Hysteresis Alert Reduction** | **`98.24%`** (`2,616` raw single-frame triggers → **`46`** verified alerts) |
| **Automated Verification Suite** | **`27 / 27`** unit & integration tests passing (API, Edge Pipeline, Cloud Ingest) |

| Per-Class AP@0.5 & F1 Performance | Alert Storm Suppression Ablation |
| :---: | :---: |
| <img src="04_report/assets/figures/fig_6_4_per_class_metrics.png" alt="Per-Class Metrics" width="100%"/> | <img src="04_report/assets/figures/fig_6_5_ablation_reduction.png" alt="Ablation Chart" width="100%"/> |

---

## Privacy-by-Design & Security

- **Zero Biometric Identity:** No face embeddings, identity databases, or cross-session re-identification.
- **Pre-Write Anonymization:** Every detected `face` box (plus an upper-25% head fallback when facing away) is blurred with a `51×51` Gaussian kernel **before** JPEG encoding, MJPEG streaming, or snapshot storage.
- **Bounded Retention:** Automated 48-hour TTL cleanup purges expired evidence crops from disk.
- **Security Audit Hardened:** Remediated all 8 internal audit findings (`SEC-01`–`SEC-06`, `STG-01`, `PRV-01`), including API key/bearer auth, CORS lockdown, WebSocket token validation, and TLS termination via Caddy in cloud deployments.

---

## Repository Structure

```text
CONSTRUCTION_PPE/
├── 01_dataset/                  # 6-source staging, SHA-256 dedup, 10-class remap & 2-teacher pseudo-labeling
│   ├── configs/                 # class_mapping.yaml (canonical 10-class taxonomy)
│   └── scripts/                 # download, audit, polygon-to-box sanitization & merge pipeline
├── 02_model_training/           # YOLO26s training configs, evaluation, ablation & ONNX/TRT export
│   ├── configs/                 # train_universal_3050.yaml, train_college_ft.yaml
│   ├── reports/plots_v2/        # Training curves, confusion matrix, PR/F1 plots
│   └── scripts/                 # train.py, evaluate.py, run_ablation.py, export_model.py
├── 03_deployment/               # Production edge-to-web real-time stack
│   ├── edge_worker/             # Drop-oldest capture, YOLO26s + ByteTrack, visibility compliance & blur
│   ├── backend/                 # FastAPI REST/WebSocket server, SQLite WAL, Telegram & retention worker
│   ├── frontend/                # Zero-ML React + Vite + Tailwind Command Center
│   ├── capture_agent/           # Zero-GPU classroom/lab webcam/RTSP -> WSS TLS streaming agent
│   ├── configs/                 # cameras.yaml (bay ROIs & required PPE rules)
│   ├── start_local.ps1          # One-command Windows 11 + RTX 3050 local launcher
│   └── docker-compose.cloud.yml # Cloud GPU + Caddy WSS TLS production deployment
├── 04_report/                   # Final B.Tech BlackBook report (LaTeX + PDF) & Viva presentation script
│   ├── COEP_End_Semester_PPE_Report.pdf
│   ├── main.tex
│   ├── assets/figures/          # Publication-grade 300 DPI diagrams & screenshots
│   └── presentation/            # 18-slide Viva PPT script (Markdown + PDF)
└── 05_explainer_video/          # PaperMorph animated technical explainer sources & CDP exporter
```

---

## Quickstart & Deployment

### Prerequisites
- Python `3.11+` with CUDA-enabled PyTorch (for local GPU mode)
- Node.js `18+` (for React Command Center)
- Copy `.env.example` to `.env` and set optional `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, and API keys.

### Method 1 — Local GPU Workstation (100% Offline, Windows 11 + RTX 3050)
```powershell
# Launch with the 50-scene industrial/welding demo loop (lathe_bay_01)
.\03_deployment\start_local.ps1 -Source demo -CameraId lathe_bay_01

# Or launch directly with a live USB webcam or RTSP camera
.\03_deployment\start_local.ps1 -Source webcam -CameraId live_camera_01
.\03_deployment\start_local.ps1 -Source rtsp -CameraId lathe_bay_01 -RtspUrl "rtsp://localhost:8554/lab_cam_01"
```
- **React Command Center:** `http://localhost:5173`
- **FastAPI Safety API & Swagger Docs:** `http://localhost:8000/docs`

### Method 2 — Cloud GPU + Zero-GPU Lab Capture Agent
```bash
# On Cloud GPU Server (FastAPI + Edge Worker + Caddy WSS TLS)
docker compose -f 03_deployment/docker-compose.cloud.yml up -d --build

# On Zero-GPU Lab PC (streams frames over encrypted WSS)
python 03_deployment/capture_agent/agent.py --source 0 --camera-id lathe_bay_01 --fps 4 --jpeg-quality 75
```

### Run Verification Test Suite
```powershell
pytest 03_deployment/backend/tests/test_api.py `
       03_deployment/edge_worker/tests/test_edge_pipeline.py `
       03_deployment/backend/tests/test_cloud_ingest.py -v
```

---

## Documentation & Reports

- **Final Project Report (PDF):** [`04_report/COEP_End_Semester_PPE_Report.pdf`](04_report/COEP_End_Semester_PPE_Report.pdf)
- **Viva Presentation Script (PDF):** [`04_report/presentation/PPE_Viva_PPT_Script.pdf`](04_report/presentation/PPE_Viva_PPT_Script.pdf)
- **Animated Technical Explainer Source:** [`05_explainer_video/site/ppe-animated/ch01/index.html`](05_explainer_video/site/ppe-animated/ch01/index.html)

---

## Project Credits

Developed at the **Department of Mechanical Engineering, COEP Technological University, Pune** (B.Tech in Robotics and Artificial Intelligence) under the guidance of **Dr. S. S. Mohite**:

- **More Kshitij** (`612302037`)
- **Patadiya Vishesh** (`612302042`)
- **Tanpure Anushka** (`612302062`)
- **Waghchaure Saraswati** (`612302067`)
