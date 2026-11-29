# Zero-GPU Lab Capture Agent (Method 2 — Online Cloud Server)

Lightweight camera forwarder designed to run on any low-power lab PC, laptop, or Raspberry Pi with **zero PyTorch, CUDA, or YOLO dependencies**.

## Install
```bash
pip install -r 03_deployment/capture_agent/requirements.txt
```

## Run
```bash
# Stream local USB webcam (index 0) to cloud server with TLS
python 03_deployment/capture_agent/agent.py \
  --source 0 \
  --camera-id lathe_bay_01 \
  --url wss://ppe.your-domain.com/ws/ingest/{camera_id} \
  --fps 4 \
  --jpeg-quality 75 \
  --max-width 960

# Stream local RTSP IP camera
python 03_deployment/capture_agent/agent.py \
  --source rtsp://192.168.1.50:554/stream1 \
  --camera-id welding_bay_02 \
  --url wss://ppe.your-domain.com/ws/ingest/{camera_id}
```

Set `INTERNAL_API_KEY` and `CLOUD_INGEST_URL` in `.env` (or pass `--api-key` / `--url`). Bandwidth stays under ~2 Mbps per camera at 4 FPS (`960px` max width, JPEG quality 75).
