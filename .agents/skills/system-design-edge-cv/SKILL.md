---
name: system-design-edge-cv
description: Enforces real-time edge computer vision architecture standards for Windows 11 + NVIDIA RTX 3050 (6GB VRAM) across 02_model_training/ and 03_deployment/edge_worker/.
---

# System Design — Edge Computer Vision (RTX 3050 6GB)

Apply these rules whenever designing, modifying, or diagramming the vision pipeline or inference runtime.

## 1. Strict Hot-Path vs. Async-Worker Separation
- **Deterministic Hot Path (`03_deployment/edge_worker/`):**
  1. **MediaMTX RTSP Broker** -> threaded OpenCV grabber (`rtsp_reader.py`) with a **drop-oldest ring buffer (`maxsize=1`)** and auto-reconnect.
  2. **Frame pacing:** Cap inference at **3–5 FPS** per stream to preserve GPU headroom and prevent queue buildup.
  3. **Tracking & Detection:** Ultralytics **YOLO26 + ByteTrack** (`tracker_engine.py`) with persistent per-stream track IDs.
  4. **Spatial-Temporal Compliance (`compliance_rules.py`):** Anatomical Intersection-over-Area (**IoA** for Head/Torso/Hands/Feet) + **Polygon Hazard ROI** + **2.0s 75% sliding-window hysteresis**.
  5. **Pre-write Privacy Blur (`privacy_blur.py`):** Blur face/head boxes before saving any evidence JPEG.
- **Asynchronous Workers (never on the hot path):**
  - FastAPI event ingestion & SQLite WAL logging (`03_deployment/backend/app/main.py`).
  - Telegram Bot alert dispatch (`alerts.py`).
  - Optional shift audit / Ollama LLM summarization (`audit_worker.py`).

## 2. Single Runtime & VRAM Discipline
- **Single inference runtime only:** Use **PyTorch/Ultralytics** or exported **ONNX / TensorRT FP16** exclusively. Never mix TensorFlow and PyTorch CUDA contexts in the same process or deployment stack.
- **VRAM budget:** Keep the vision worker under **~1.5 GB VRAM** on the NVIDIA RTX 3050 (6GB) so the OS, MediaMTX, and optional background services remain stable.
- **No synchronous LLM calls:** Never call Ollama or any LLM synchronously inside the frame inference loop.

## 3. Architecture & Diagram Hygiene
- **Training vs. Inference boundary:** Never include `Augment` (mosaic, HSV jitter, flips) or `Annotation Parsing` inside any inference architecture, runtime code, or deployment diagram.
- All canonical class IDs and names must come from `01_dataset/configs/class_mapping.yaml`.
