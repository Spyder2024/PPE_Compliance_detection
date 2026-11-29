# Viva Demo Runbook — Manufacturing Lab PPE Compliance System

Foolproof step-by-step guide for demonstrating the **Real-Time Manufacturing Lab PPE Compliance System** (COEP Technological University 6-Credit B.Tech Project) on **Windows 11 + NVIDIA RTX 3050 6GB**.

---

## 1. 5-Minute Pre-Viva Setup Checklist

Run these quick checks in PowerShell from the repository root (`CONSTRUCTION_PPE\`):

```powershell
# 1. Verify venv_cuda + RTX 3050 CUDA readiness + universal_best.pt weights
.\venv_cuda\Scripts\python.exe -c "import torch; from pathlib import Path; print('CUDA:', torch.cuda.is_available(), torch.cuda.get_device_name(0)); print('Weights OK:', Path('02_model_training/weights/universal_best.pt').is_file())"

# 2. Verify .env exists (never display secret values on projector)
Test-Path .env

# 3. Verify 30-second offline demo video exists
Get-Item 03_deployment\storage\demo_lab_feed.mp4 | Select-Object Name, Length

# 4. (Optional) Start with a clean SQLite DB + empty evidence folder before examiner arrives
Remove-Item 03_deployment\storage\db\safety_events.db* -ErrorAction SilentlyContinue
Get-ChildItem 03_deployment\storage\evidence\*.jpg -ErrorAction SilentlyContinue | Remove-Item
```

> **Optional Telegram Check:** If `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set in `.env` and college Wi-Fi is active, confirmed violations will automatically push blurred evidence JPEGs to your phone. If Wi-Fi is offline or tokens are empty, the backend gracefully logs `[DRY-RUN]` without blocking the demo.

---

## 2. Exact Copy-Paste Launch Commands (All 3 Demo Modes)

### Demo A (Recommended Primary — Zero-Failure Offline Lab Loop)
Works **100% offline** even if college Wi-Fi drops, using the verified 30-second held-out `demo_lab_feed.mp4` loop:
```powershell
.\03_deployment\start_local.ps1 -Source demo -CameraId lathe_bay_01
```
Wait ~10–15 seconds for all 3 services to boot, then open:
- **Monitoring Dashboard:** http://localhost:8501
- **FastAPI Swagger Docs:** http://localhost:8000/docs
- **Live Blurred MJPEG Feed:** http://localhost:8001/stream/lathe_bay_01

Press `Ctrl+C` in PowerShell to stop all 3 services cleanly.

---

### Demo B (Live Webcam Proof — Face Blur & 2.0s Hysteresis)
```powershell
.\03_deployment\start_local.ps1 -Source webcam -CameraId lathe_bay_01 -WebcamIndex 0
```
**What to do in front of the webcam for the examiner:**
1. Point out the live feed at `http://localhost:8501` (or `http://localhost:8001/stream/lathe_bay_01`): your **face/head is automatically Gaussian-blurred** in real time and labeled only with an anonymous session ID (`Track_1`) — **zero facial recognition**.
2. Step into the yellow **Polygon Hazard ROI** briefly (< 1.5s) and step out -> **no false alert fires** (proves the 2.0s 75% sliding-window hysteresis filters transient flicker).
3. Stand inside the ROI without safety glasses/apron for **> 2.5 seconds** -> a confirmed violation fires, saves a pre-blurred JPEG to `03_deployment/storage/evidence/`, appears in the Incident Triage Feed, and enters a **60-second per-track cooldown** so it doesn't spam.

---

### Demo C (Method 2 — Online Cloud / Remote Capture Agent Demo)
Demonstrates a **zero-GPU lab PC** streaming frames over WebSocket (`WS /ws/ingest/lathe_bay_01` with `X-API-Key`) to the GPU server running in `DEPLOYMENT_MODE=cloud`:

**Terminal 1 — GPU Server (`safety-api` + `edge-worker` in Cloud Ingest Mode):**
```powershell
$env:DEPLOYMENT_MODE="cloud"
$env:INTERNAL_API_KEY="viva-demo-secret-key"
$env:MODEL_WEIGHTS_PATH="$PWD\02_model_training\weights\universal_best.pt"
$env:SAFETY_API_URL="http://127.0.0.1:8000"
$env:DATABASE_PATH="$PWD\03_deployment\storage\db\safety_events.db"
$env:EVIDENCE_DIR="$PWD\03_deployment\storage\evidence"
$env:CAMERAS_CONFIG="$PWD\03_deployment\configs\cameras.yaml"

Start-Process -NoNewWindow .\venv_cuda\Scripts\python.exe -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8000" -WorkingDirectory "03_deployment\backend"
.\venv_cuda\Scripts\python.exe -m src.main
```
*(Run `.\venv_cuda\Scripts\python.exe -m src.main` from `03_deployment\edge_worker` or set `PYTHONPATH=03_deployment\edge_worker`.)*

**Terminal 2 — Zero-GPU Lab Capture Agent:**
```powershell
.\venv_cuda\Scripts\python.exe 03_deployment\capture_agent\agent.py `
  --source 03_deployment\storage\demo_lab_feed.mp4 `
  --camera-id lathe_bay_01 `
  --url ws://127.0.0.1:8001/ws/ingest/{camera_id} `
  --fps 4 `
  --jpeg-quality 75 `
  --max-width 960 `
  --api-key "viva-demo-secret-key"
```
*(In production cloud deployment, `docker compose -f 03_deployment/docker-compose.cloud.yml up -d --build` puts Caddy automatic HTTPS/WSS in front so the agent connects to `wss://<your-domain>/ws/ingest/lathe_bay_01`.)*

---

## 3. Step-by-Step 5-Minute Examiner Walkthrough

| Time | Where to Click | What to Highlight & Say |
| :--- | :--- | :--- |
| **Minute 1** | Open **http://localhost:8501** -> **Operations Overview** | Show the live anonymized MJPEG stream, Polygon Hazard ROI, live RTX 3050 FPS & VRAM telemetry (`~530 MB` VRAM, well under 1.5 GB budget). Emphasize **privacy-by-design**: anonymous ByteTrack IDs (`Track_N`), zero facial recognition, and pre-write Gaussian face blur. |
| **Minute 2** | **Incident Triage Feed** -> click a blurred evidence snapshot -> click **Acknowledge** / **Mark False Positive** | Show that the persisted JPEG is already blurred on disk before storage or transmission. Explain **SQLite WAL concurrency** (dashboard reads never lock edge writes) and **60s per-`(camera, track, violation)` cooldown deduplication** (98.24% alert reduction in our ablation study). |
| **Minute 3** | **Compliance Analytics** -> click **Generate Shift Audit Summary** & **Export CSV** | Show the decoupled deterministic/optional-Ollama shift summary (never runs inside the vision hot path) and formula-injection-safe CSV export. |
| **Minute 4** | Open **http://localhost:8000/docs** -> inspect `GET /health`, `GET /metrics`, and `POST /api/events` | Show SQLite `journal_mode: "wal"`, live NVML GPU VRAM + worker FPS telemetry, path-traversal-hardened `/api/evidence/{filename}`, and `X-API-Key` protection on mutating endpoints. |
| **Minute 5** | Phone (Telegram) or **Method 2 Architecture** | Show the Telegram alert carrying the blurred snapshot (if Wi-Fi/token configured), or explain how **Method 2** (`capture_agent/agent.py` -> Caddy TLS -> `WS /ws/ingest/{camera_id}`) scales the exact same engine to remote zero-GPU labs. |

---

## 4. Emergency Troubleshooting Table

| Issue | Instant One-Line Fix (PowerShell) |
| :--- | :--- |
| **Port `8000`, `8001`, or `8501` already in use** | `Get-NetTCPConnection -LocalPort 8000,8001,8501 -State Listen -ErrorAction SilentlyContinue \| ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }` |
| **Webcam index `0` opens wrong camera or fails** | Pass `-WebcamIndex 1`: `.\03_deployment\start_local.ps1 -Source webcam -WebcamIndex 1` |
| **College Wi-Fi down / Telegram slow or failing** | Leave `TELEGRAM_BOT_TOKEN=` blank in `.env` (or ignore—alerts run asynchronously in FastAPI `BackgroundTasks` and fall back to `[DRY-RUN]` without affecting FPS). |
| **Clean reset of DB, retry queue & evidence JPEGs** | `Remove-Item 03_deployment\storage\db\*.db*, 03_deployment\storage\retry_queue.jsonl, 03_deployment\storage\evidence\*.jpg -ErrorAction SilentlyContinue` |
| **Need to verify stack silently before viva** | `.\venv_cuda\Scripts\python.exe 03_deployment\scripts\run_e2e_smoke_test.py` |
