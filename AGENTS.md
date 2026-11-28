# AGENTS.md — Manufacturing Lab PPE Compliance System

## Project Mission
Production-ready, privacy-preserving **Real-Time Manufacturing Lab PPE Compliance System** (COEP Technological University 6-credit Final-Year B.Tech Project), organized as a 3-part monorepo:

- `01_dataset/` — Dataset staging (`raw/`, `ood_benchmark/`, `college_lab/`), auditing, class remapping, and merging (`merged/`).
- `02_model_training/` — YOLO26 training (RTX 3050 6GB), evaluation (in-distribution + `Apd 300` OOD), temporal/spatial hysteresis ablation, and ONNX/TensorRT FP16 export (`weights/`, `reports/`).
- `03_deployment/` — Real-time stack: **MediaMTX** RTSP broker, **Edge Worker** (YOLO26 + ByteTrack + Anatomical IoA + Polygon ROI + 2.0s 75% hysteresis + face blur), **FastAPI + SQLite WAL + Telegram Alerts + async Audit Worker**, and **Thin Monitoring Dashboard**.

## Hardware & Environment
- **OS:** Windows 11
- **GPU:** NVIDIA RTX 3050 (6GB VRAM) — keep inference worker under ~1.5 GB VRAM.
- **Python Virtual Environment:** `venv_cuda/` (use `venv_cuda\Scripts\python.exe` for local execution & verification).

## Non-Negotiable Constraints
1. **Single Canonical Taxonomy:** All scripts and reports must match `01_dataset/configs/class_mapping.yaml`.
2. **Single Vision Runtime:** PyTorch/Ultralytics or ONNX/TensorRT FP16 only—never mix TensorFlow and PyTorch CUDA contexts; never invoke Ollama synchronously in the frame loop.
3. **Privacy-by-Design:** Zero facial recognition (anonymous ByteTrack IDs only). Mandatory pre-write Gaussian face/head blur (with upper-25% person-box fallback) and 24–72h evidence TTL retention.
4. **SQLite WAL Concurrency:** Always set `PRAGMA journal_mode=WAL;`, `PRAGMA synchronous=NORMAL;`, and `PRAGMA busy_timeout=5000;`.
5. **Thin Frontend Boundary:** Zero ML or OpenCV imports in `03_deployment/frontend/`; query FastAPI only.
6. **Zero Fabricated Metrics:** Every BlackBook table/number must come directly from `02_model_training/reports/`.

## Active Project Skills (`.agents/skills/`)

| Skill | Path | When to Invoke |
| :--- | :--- | :--- |
| `system-design-edge-cv` | `.agents/skills/system-design-edge-cv/SKILL.md` | Designing or editing RTSP ingestion, YOLO26/ByteTrack, IoA/hysteresis, or VRAM/export pipelines. |
| `backend-fastapi-edge` | `.agents/skills/backend-fastapi-edge/SKILL.md` | Building or modifying FastAPI routes, SQLite WAL, Pydantic schemas, Telegram alerts, `/metrics`, or Docker Compose. |
| `privacy-campus-surveillance` | `.agents/skills/privacy-campus-surveillance/SKILL.md` | Handling camera feeds, face anonymization blur, `.env` secrets, or evidence retention cleanup. |
| `blackbook-report-writer` | `.agents/skills/blackbook-report-writer/SKILL.md` | Drafting, updating, or auditing the 6-credit COEP B.Tech BlackBook report and metrics tables. |
| `engineering-rigor` | `.agents/skills/engineering-rigor/SKILL.md` | Every coding/refactoring task—inspect first, make non-destructive edits, verify with `venv_cuda`. |
| `security-audit` | `.agents/skills/security-audit/SKILL.md` | Reviewing API security, secret handling, container hardening, or conducting a vulnerability audit. |
| `impeccable` | `.agents/skills/impeccable/SKILL.md` | Designing, critiquing, or polishing the `03_deployment/frontend/` monitoring dashboard UI/UX. |
