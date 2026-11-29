# Dual Deployment Guide — Manufacturing Lab PPE Compliance System

The exact same deterministic vision engine (`YOLO26 + ByteTrack + Anatomical IoA + Polygon ROI + 2.0s 75% Hysteresis + Pre-Write Face Blur`) supports two deployment topologies:

| Dimension | Method 1: Local PC Server | Method 2: Online Cloud Server + Lab Capture Agent |
| :--- | :--- | :--- |
| **Where GPU Inference Runs** | On-premise Windows 11 PC (NVIDIA RTX 3050 6GB) | Remote GPU VM / Cloud Server (Docker + NVIDIA Container Toolkit) |
| **Lab Hardware Needed** | RTX 3050 PC connected to webcam / LAN RTSP camera | Any zero-GPU laptop, NUC, or Raspberry Pi running `capture_agent/agent.py` |
| **Transport & Security** | Localhost / LAN RTSP (`MediaMTX` or direct webcam) | Automatic TLS (`Caddy` HTTPS + `WSS /ws/ingest/{camera_id}` + `X-API-Key`) |
| **Best For** | Offline campus labs, low latency, zero cloud cost | Multi-lab centralized monitoring, remote supervisor dashboards |

---

## Method 1 — Local PC Server (Windows 11 + RTX 3050)

### Option A: One-Command PowerShell Launcher (Recommended)
```powershell
# Run with local demo video loop
.\03_deployment\start_local.ps1 -Source demo -CameraId lathe_bay_01

# Run with USB webcam (index 0)
.\03_deployment\start_local.ps1 -Source webcam -CameraId lathe_bay_01

# Run with local RTSP camera / MediaMTX stream
.\03_deployment\start_local.ps1 -Source rtsp -CameraId lathe_bay_01 -RtspUrl rtsp://127.0.0.1:8554/lathe_bay_01
```

### Option B: Direct Python Launcher
```powershell
venv_cuda\Scripts\python.exe 03_deployment/scripts/run_local_server.py --source demo --camera-id lathe_bay_01
```

Live local URLs:
- **Dashboard:** `http://localhost:8501`
- **API Docs:** `http://localhost:8000/docs`
- **Live Anonymized MJPEG:** `http://localhost:8001/stream/lathe_bay_01`

---

## Method 2 — Online Cloud Server + Zero-GPU Lab Capture Agent

### Step 1: Configure `.env` on the Cloud GPU Server
```bash
cp .env.example .env
# Set:
#   DEPLOYMENT_MODE=cloud
#   DOMAIN=ppe.your-domain.com
#   INTERNAL_API_KEY=<strong-random-secret>
#   TELEGRAM_BOT_TOKEN=<optional>
#   TELEGRAM_CHAT_ID=<optional>
```

### Step 2: Launch the Cloud Stack (Caddy TLS + Safety API + Cloud Edge Worker + Dashboard)
```bash
cd 03_deployment
docker compose -f docker-compose.cloud.yml up -d --build
```
- Only Caddy exposes ports `80` and `443`; `safety-api`, `edge-worker`, and `dashboard` stay on the internal Docker bridge network.

### Step 3: Start the Zero-GPU Capture Agent in the Lab
```bash
pip install -r 03_deployment/capture_agent/requirements.txt

# Stream USB webcam (0) over WSS with X-API-Key authentication
python 03_deployment/capture_agent/agent.py \
  --source 0 \
  --camera-id lathe_bay_01 \
  --url wss://ppe.your-domain.com/ws/ingest/{camera_id} \
  --fps 4 \
  --jpeg-quality 75 \
  --max-width 960 \
  --api-key "<INTERNAL_API_KEY>"
```
