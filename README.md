# Manufacturing Lab PPE Compliance System

Real-time PPE compliance monitoring for manufacturing and university laboratories using **YOLO26 + ByteTrack**, **RTSP (MediaMTX)**, **FastAPI + SQLite (WAL)**, **Telegram Alerts**, and a **Thin Monitoring Dashboard**.

---

## 3-Part Monorepo Architecture

```text
├── 01_dataset/          # PART 1: Dataset staging, auditing, class remapping & merging
├── 02_model_training/   # PART 2: YOLO26 training (RTX 3050 6GB), evaluation, ablation & ONNX/TRT export
├── 03_deployment/       # PART 3: Production stack (MediaMTX + Edge Worker + FastAPI + Thin Dashboard)
└── _legacy_archive/     # Non-destructive archive of earlier project files (gitignored)
```

### Part 1 — Dataset Pipeline (`01_dataset/`)
- `raw/`: Staged raw datasets (`sh17`, `ppe_by_laboratory`, `ppe_detection_ua`, `ppe_welding`).
- `ood_benchmark/`: Strictly held-out **Apd 300** dataset for out-of-distribution generalization testing.
- `college_lab/`: Campus manufacturing lab CCTV frames & annotations for domain adaptation (Model 2).
- `merged/`: Unified YOLO dataset (`images/{train,val,test}`, `labels/{train,val,test}`, `data.yaml`).
- `configs/class_mapping.yaml`: Canonical class taxonomy and per-dataset class remap dictionary.
- `scripts/`: `download_datasets.py`, `audit_raw_datasets.py`, `merge_and_remap.py`.

### Part 2 — Model Training & Evaluation (`02_model_training/`)
- `configs/train_universal_3050.yaml`: Universal YOLO26 training hyperparameters tuned for RTX 3050 6GB (`imgsz=640`).
- `configs/train_college_ft.yaml`: Backbone-frozen fine-tuning config for Model 2 (campus lab adaptation).
- `scripts/`: `train.py`, `evaluate.py`, `run_ablation.py`, `export_model.py`.
- `weights/` & `reports/`: Checkpoints, exported ONNX/TensorRT engines, CSV/JSON metrics, and confusion matrices.

### Part 3 — Real-Time Deployment (`03_deployment/`)
- **MediaMTX (`mediamtx.yml`)**: Local RTSP broker for IP cameras or demo video loops.
- **Edge Worker (`edge_worker/`)**: Threaded RTSP reader (`maxsize=1` drop-oldest buffer), YOLO26 + ByteTrack tracker, anatomical IoA + polygon ROI + 2.0s 75% hysteresis compliance engine, and on-the-fly face/head Gaussian privacy blur.
- **Safety API (`backend/`)**: FastAPI REST/WebSocket server, SQLite in WAL mode, Telegram Bot alert dispatcher with cooldown, and decoupled async audit worker (optional Ollama shift summaries).
- **Thin Dashboard (`frontend/`)**: Pure UI client querying FastAPI only (zero ML/OpenCV imports).

---

## Quickstart

### 1. Environment Setup
```bash
cp .env.example .env
# Populate KAGGLE_USERNAME, KAGGLE_KEY, ROBOFLOW_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
```

### 2. Part 1 — Download, Audit & Merge Datasets
```bash
python 01_dataset/scripts/download_datasets.py
python 01_dataset/scripts/audit_raw_datasets.py
python 01_dataset/scripts/merge_and_remap.py
```

### 3. Part 2 — Train, Evaluate & Export YOLO26
```bash
python 02_model_training/scripts/train.py --config 02_model_training/configs/train_universal_3050.yaml
python 02_model_training/scripts/evaluate.py --weights 02_model_training/weights/universal_best.pt
python 02_model_training/scripts/run_ablation.py --weights 02_model_training/weights/universal_best.pt
python 02_model_training/scripts/export_model.py --weights 02_model_training/weights/universal_best.pt --format onnx
```

### 4. Part 3 — Launch Real-Time Stack
```bash
cd 03_deployment
docker compose up --build
```
- **Safety API**: `http://localhost:8000/health`
- **Dashboard**: `http://localhost:8501`
- **RTSP Broker**: `rtsp://localhost:8554/lab_cam_01`
