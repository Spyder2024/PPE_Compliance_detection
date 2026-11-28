---
name: backend-fastapi-edge
description: Enforces production FastAPI, SQLite WAL concurrency, alerting deduplication, observability, and thin-frontend standards for 03_deployment/backend/ and 03_deployment/frontend/.
---

# Backend FastAPI & Edge Service Standards

Apply these rules whenever editing `03_deployment/backend/`, `03_deployment/frontend/`, or `03_deployment/docker-compose.yml`.

## 1. SQLite Concurrency (WAL Mode)
- Every SQLite connection in `03_deployment/backend/app/database.py` MUST execute:
  ```sql
  PRAGMA journal_mode=WAL;
  PRAGMA synchronous=NORMAL;
  PRAGMA busy_timeout=5000;
  ```
- This guarantees concurrent dashboard reads never block edge-worker writes (`database is locked`).

## 2. Schemas, Async I/O & Resilience
- **Strict Pydantic v2 schemas:** Validate all event payloads, camera configs, and shift audit records in `app/models.py` with explicit bounds (`ge=0.0, le=1.0`, non-empty IDs).
- **Non-blocking async I/O:** Use `httpx.AsyncClient` for Telegram/Ollama/API calls and `aiosqlite` or threadpool offload (`asyncio.to_thread` / `BackgroundTasks`) for blocking disk or DB operations.
- **Alert deduplication:** Enforce per-`(camera_id, track_id, violation_type)` cooldown (default **60s**) before dispatching Telegram alerts.
- **Disk retry queue:** On transient Safety API failures, the edge worker must buffer unsent event JSONs to a local retry queue on disk and replay them once connectivity recovers instead of dropping incidents.

## 3. Mandatory Observability Endpoints
- `GET /health`: Returns service liveness and DB reachability.
- `GET /metrics`: Returns total/per-camera event counts plus rolling **FPS**, **inference latency (ms)**, **dropped frames**, and **GPU VRAM usage** (via `pynvml`, with graceful CPU fallback when no GPU is present).

## 4. Thin Monitoring Frontend Boundary
- `03_deployment/frontend/` MUST contain **zero ML or OpenCV imports** (no `ultralytics`, `torch`, `cv2`, `onnxruntime`).
- The dashboard is a pure HTTP/WebSocket client querying FastAPI endpoints only.
