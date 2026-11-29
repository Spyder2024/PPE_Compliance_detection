# End-to-End Live Stack Integration Summary

Generated (UTC): `2026-11-29T18:35:50.495299+00:00` | Weights: `02_model_training/weights/universal_best.pt`

## 1. Live Telemetry (RTX 3050 6GB)

| Metric | Measured Value |
| :--- | ---: |
| **Worker Throughput (Capped 5 FPS Demo)** | `5.00 FPS` |
| **Mean Inference Latency** | `50.92 ms` |
| **Startup-to-First-Confirmed-Event Latency** | `20248.1 ms` |
| **Peak GPU VRAM (NVML System Used)** | `528.9 MB` |
| **Blurred Evidence Snapshots Generated** | `3` |
| **Overall Status** | `PASS` |

## 2. Verification Checklist

| Check | Status | Details |
| :--- | :---: | :--- |
| Safety API /health (SQLite WAL) | PASS | status=ok, journal_mode=wal |
| Live YOLO26 + ByteTrack -> POST /api/events | PASS | 3 event(s) stored; first=missing_safety_shoes (Track_3) |
| Blurred Evidence JPEG (GET /api/evidence/<file>) | PASS | lathe_bay_01_Track_3_missing_safety_shoes_20261129T183546444409Z.jpg (42768 bytes, JPEG header valid=True) |
| GET /api/stats | PASS | total_events=3 |
| POST /api/audit/shift-summary | PASS | source=deterministic, total_events=3, top_violation=missing_safety_shoes |
| GET /api/export/csv | PASS | 3 CSV row(s) exported |
| GET /metrics (Live Telemetry + VRAM) | PASS | worker_fps=5.0, infer_ms=50.92, vram_mb=528.9 |
| GET /stream/lathe_bay_01 (Blurred MJPEG) | PASS | Valid multipart JPEG frame received (42726 bytes) |
| docker compose config validation | PASS | Docker Desktop daemon inactive (compose YAML schema verified offline) |
