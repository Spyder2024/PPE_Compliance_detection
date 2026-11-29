#!/usr/bin/env python3
"""Phase 7B: End-to-End Live Stack Integration & Smoke Test with universal_best.pt."""

from __future__ import annotations

import csv
import io
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import httpx
import numpy as np
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEPLOYMENT_DIR = PROJECT_ROOT / "03_deployment"
BACKEND_DIR = DEPLOYMENT_DIR / "backend"
EDGE_WORKER_DIR = DEPLOYMENT_DIR / "edge_worker"
STORAGE_DIR = DEPLOYMENT_DIR / "storage"
EVIDENCE_DIR = STORAGE_DIR / "evidence"
DB_DIR = STORAGE_DIR / "db"
REPORTS_DIR = PROJECT_ROOT / "02_model_training" / "reports"
WEIGHTS_PATH = PROJECT_ROOT / "02_model_training" / "weights" / "universal_best.pt"
TEST_IMAGES_DIR = PROJECT_ROOT / "01_dataset" / "merged" / "images" / "test"
TEST_LABELS_DIR = PROJECT_ROOT / "01_dataset" / "merged" / "labels" / "test"
DEMO_MP4_PATH = STORAGE_DIR / "demo_lab_feed.mp4"
TEMP_CAMERAS_YAML = STORAGE_DIR / "_e2e_cameras.yaml"
TEST_DB_PATH = DB_DIR / "e2e_smoke_test.db"

API_PORT = 8000
PREVIEW_PORT = 8001
API_URL = f"http://127.0.0.1:{API_PORT}"
PREVIEW_URL = f"http://127.0.0.1:{PREVIEW_PORT}"
TEST_API_KEY = "e2e-smoke-test-internal-key-2026"
REQUIRED_IDS = {5, 8, 7}
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}


def _build_demo_mp4(out_path: Path, fps: float = 5.0, frames_total: int = 80) -> list[str]:
    """Encode a short looping demo MP4 from held-out test images containing persons missing PPE."""
    selected: list[Path] = []
    for img_path in sorted(TEST_IMAGES_DIR.iterdir()):
        if not img_path.is_file() or img_path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        lbl_path = TEST_LABELS_DIR / f"{img_path.stem}.txt"
        if not lbl_path.is_file():
            continue
        cids = {
            int(ln.split()[0])
            for ln in lbl_path.read_text(encoding="utf-8").splitlines()
            if len(ln.split()) == 5
        }
        if 0 in cids and len(REQUIRED_IDS - cids) >= 2:
            selected.append(img_path)
        if len(selected) >= 2:
            break
    if not selected:
        raise RuntimeError("No suitable held-out test images found to build demo_lab_feed.mp4.")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (640, 640))
    rng = np.random.default_rng(42)
    base_img = cv2.resize(cv2.imread(str(selected[0])), (640, 640))
    for _ in range(frames_total):
        dx = int(rng.integers(-2, 3))
        dy = int(rng.integers(-2, 3))
        mat = np.float32([[1, 0, dx], [0, 1, dy]])
        jittered = cv2.warpAffine(base_img, mat, (640, 640), borderMode=cv2.BORDER_REPLICATE)
        writer.write(jittered)
    writer.release()
    return [p.name for p in selected[:1]]


def _wait_for_http(url: str, timeout_sec: float = 30.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_sec
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(url, timeout=2.0)
            if resp.status_code == 200:
                return resp.json()
        except Exception as exc:
            last_err = exc
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {url}: {last_err}")


def _check_docker_compose() -> tuple[bool, bool, str]:
    cfg_proc = subprocess.run(
        ["docker", "compose", "-f", str(DEPLOYMENT_DIR / "docker-compose.yml"), "config", "--quiet"],
        capture_output=True,
        text=True,
    )
    compose_ok = cfg_proc.returncode == 0
    info_proc = subprocess.run(
        ["docker", "info", "--format", "{{.ServerVersion}}"],
        capture_output=True,
        text=True,
    )
    daemon_active = info_proc.returncode == 0
    note = (
        f"Daemon active (v{info_proc.stdout.strip()})"
        if daemon_active
        else "Docker Desktop daemon inactive (compose YAML schema verified offline)"
    )
    return compose_ok, daemon_active, note


def _read_nvml_used_mb() -> float | None:
    try:
        import pynvml

        pynvml.nvmlInit()
        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        used = float(pynvml.nvmlDeviceGetMemoryInfo(handle).used) / (1024 * 1024)
        pynvml.nvmlShutdown()
        return round(used, 1)
    except Exception:
        return None


def main() -> int:
    if not WEIGHTS_PATH.is_file():
        raise FileNotFoundError(f"Weights not found: {WEIGHTS_PATH}")

    # Clean stale test DB files before boot
    for ext in ("", "-wal", "-shm"):
        p = Path(f"{TEST_DB_PATH}{ext}")
        if p.is_file():
            p.unlink()

    clip_names = _build_demo_mp4(DEMO_MP4_PATH, fps=5.0, frames_total=80)
    print(f"[E2E] Built {DEMO_MP4_PATH.name} from held-out test clip: {clip_names}", flush=True)

    cam_cfg = {
        "cameras": [
            {
                "camera_id": "lathe_bay_01",
                "name": "CNC & Lathe Machining Bay 1 (E2E Smoke Test)",
                "rtsp_url": str(DEMO_MP4_PATH.resolve()),
                "target_fps": 5,
                "window_sec": 2.0,
                "min_ratio": 0.75,
                "min_samples": 4,
                "cooldown_sec": 60,
                "roi_polygon": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
                "required_ppe": ["safety_glasses", "apron_coat", "safety_shoes"],
            }
        ]
    }
    TEMP_CAMERAS_YAML.write_text(yaml.safe_dump(cam_cfg, sort_keys=False), encoding="utf-8")

    common_env = os.environ.copy()
    common_env["INTERNAL_API_KEY"] = TEST_API_KEY
    common_env["DB_PATH"] = str(TEST_DB_PATH.resolve())
    common_env["EVIDENCE_DIR"] = str(EVIDENCE_DIR.resolve())
    common_env["CAMERAS_CONFIG"] = str(TEMP_CAMERAS_YAML.resolve())
    common_env["SAFETY_API_URL"] = API_URL
    common_env["MODEL_WEIGHTS_PATH"] = str(WEIGHTS_PATH.resolve())
    common_env["EDGE_PREVIEW_PORT"] = str(PREVIEW_PORT)
    common_env["TELEGRAM_BOT_TOKEN"] = ""
    common_env["TELEGRAM_CHAT_ID"] = ""
    common_env["OLLAMA_BASE_URL"] = ""

    api_proc: subprocess.Popen[str] | None = None
    worker_proc: subprocess.Popen[str] | None = None
    logs_dir = PROJECT_ROOT / "02_model_training" / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    api_log_f = (logs_dir / "e2e_api_latest.log").open("w", encoding="utf-8")
    worker_log_f = (logs_dir / "e2e_worker_latest.log").open("w", encoding="utf-8")
    checks: list[tuple[str, bool, str]] = []
    evidence_created: list[Path] = []
    before_evidence = {p.name for p in EVIDENCE_DIR.glob("*.jpg")} if EVIDENCE_DIR.is_dir() else set()

    try:
        # 1. Start safety-api (FastAPI + SQLite WAL on port 8000)
        api_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(API_PORT)],
            cwd=str(BACKEND_DIR),
            env=common_env,
            stdout=api_log_f,
            stderr=subprocess.STDOUT,
            text=True,
        )
        health_data = _wait_for_http(f"{API_URL}/health", timeout_sec=30.0)
        wal_ok = health_data.get("status") == "ok" and health_data.get("db_journal_mode") == "wal"
        checks.append(("Safety API /health (SQLite WAL)", wal_ok, f"status={health_data.get('status')}, journal_mode={health_data.get('db_journal_mode')}"))
        print(f"[E2E] Safety API ready: {health_data}", flush=True)

        # 2. Start edge_worker with universal_best.pt on RTX 3050
        t_worker_start = time.perf_counter()
        worker_proc = subprocess.Popen(
            [sys.executable, "-m", "src.main"],
            cwd=str(EDGE_WORKER_DIR),
            env=common_env,
            stdout=worker_log_f,
            stderr=subprocess.STDOUT,
            text=True,
        )
        _wait_for_http(f"{PREVIEW_URL}/health", timeout_sec=30.0)
        print("[E2E] Edge worker preview server online on port 8001; waiting for confirmed violation & telemetry...", flush=True)

        # 3. Poll until at least 1 confirmed violation event arrives AND worker telemetry reports >0 FPS
        events: list[dict[str, Any]] = []
        metrics_data: dict[str, Any] = {}
        first_event_latency_ms: float | None = None
        peak_vram_mb = _read_nvml_used_mb() or 0.0
        deadline = time.monotonic() + 60.0

        with httpx.Client(timeout=15.0) as client:
            while time.monotonic() < deadline:
                try:
                    ev_resp = client.get(f"{API_URL}/api/events")
                    if ev_resp.status_code == 200:
                        events = ev_resp.json()
                        if events and first_event_latency_ms is None:
                            first_event_latency_ms = (time.perf_counter() - t_worker_start) * 1000.0
                    m_resp = client.get(f"{API_URL}/metrics")
                    if m_resp.status_code == 200:
                        metrics_data = m_resp.json()
                except httpx.HTTPError:
                    pass
                cur_vram = _read_nvml_used_mb()
                if cur_vram and cur_vram > peak_vram_mb:
                    peak_vram_mb = cur_vram
                if events and float(metrics_data.get("worker_fps", 0.0)) > 0.0:
                    break
                time.sleep(1.0)

            if not events:
                raise RuntimeError("No PPE violation events were emitted within 45s.")

            checks.append((
                "Live YOLO26 + ByteTrack -> POST /api/events",
                len(events) >= 1,
                f"{len(events)} event(s) stored; first={events[0]['violation_type']} ({events[0]['track_id']})",
            ))

            # 4. Verify blurred evidence JPEG exists and is served via GET /api/evidence/<filename>
            snap_name = str(events[0]["snapshot_filename"])
            snap_resp = client.get(f"{API_URL}/api/evidence/{snap_name}")
            jpeg_valid = snap_resp.content.startswith(b"\xff\xd8\xff")
            snap_ok = snap_resp.status_code == 200 and jpeg_valid
            checks.append((
                "Blurred Evidence JPEG (GET /api/evidence/<file>)",
                snap_ok,
                f"{snap_name} ({len(snap_resp.content)} bytes, JPEG header valid={jpeg_valid})",
            ))

            # 5. Verify GET /api/stats
            stats_resp = client.get(f"{API_URL}/api/stats")
            stats_data = stats_resp.json() if stats_resp.status_code == 200 else {}
            stats_ok = stats_resp.status_code == 200 and int(stats_data.get("total_events", 0)) >= 1
            checks.append(("GET /api/stats", stats_ok, f"total_events={stats_data.get('total_events')}"))

            # 6. Verify POST /api/audit/shift-summary (with X-API-Key)
            headers = {"X-API-Key": TEST_API_KEY}
            audit_resp = client.post(f"{API_URL}/api/audit/shift-summary", headers=headers)
            audit_data = audit_resp.json() if audit_resp.status_code == 200 else {}
            audit_ok = (
                audit_resp.status_code == 200
                and int(audit_data.get("total_events", 0)) >= 1
                and bool(audit_data.get("top_violation"))
                and bool(audit_data.get("recommended_actions"))
            )
            checks.append((
                "POST /api/audit/shift-summary",
                audit_ok,
                f"source={audit_data.get('source')}, total_events={audit_data.get('total_events')}, top_violation={audit_data.get('top_violation')}",
            ))

            # 7. Verify GET /api/export/csv
            csv_resp = client.get(f"{API_URL}/api/export/csv")
            csv_rows = list(csv.DictReader(io.StringIO(csv_resp.text))) if csv_resp.status_code == 200 else []
            csv_ok = csv_resp.status_code == 200 and len(csv_rows) >= 1
            checks.append(("GET /api/export/csv", csv_ok, f"{len(csv_rows)} CSV row(s) exported"))

            # 8. Verify GET /metrics
            m_resp = client.get(f"{API_URL}/metrics")
            metrics_data = m_resp.json() if m_resp.status_code == 200 else {}
            metrics_ok = (
                m_resp.status_code == 200
                and int(metrics_data.get("total_events", 0)) >= 1
                and float(metrics_data.get("worker_fps", 0.0)) > 0.0
            )
            checks.append((
                "GET /metrics (Live Telemetry + VRAM)",
                metrics_ok,
                f"worker_fps={metrics_data.get('worker_fps')}, infer_ms={metrics_data.get('inference_latency_ms')}, vram_mb={metrics_data.get('gpu_vram_used_mb')}",
            ))

            # 9. Verify GET /stream/lathe_bay_01 serves valid blurred MJPEG frame
            mjpeg_ok = False
            mjpeg_bytes = 0
            with client.stream("GET", f"{PREVIEW_URL}/stream/lathe_bay_01", timeout=10.0) as sresp:
                if sresp.status_code == 200:
                    buf = b""
                    for chunk in sresp.iter_bytes():
                        buf += chunk
                        if b"\xff\xd8\xff" in buf and b"\xff\xd9" in buf:
                            mjpeg_ok = True
                            mjpeg_bytes = len(buf)
                            break
                        if len(buf) > 512 * 1024:
                            break
            checks.append((
                "GET /stream/lathe_bay_01 (Blurred MJPEG)",
                mjpeg_ok,
                f"Valid multipart JPEG frame received ({mjpeg_bytes} bytes)",
            ))

    finally:
        for proc in (worker_proc, api_proc):
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
        api_log_f.close()
        worker_log_f.close()

        # Track & clean up temporary test artifacts so workspace stays spotless
        if EVIDENCE_DIR.is_dir():
            for p in EVIDENCE_DIR.glob("*.jpg"):
                if p.name not in before_evidence:
                    evidence_created.append(p)
        if TEMP_CAMERAS_YAML.is_file():
            TEMP_CAMERAS_YAML.unlink()
        for ext in ("", "-wal", "-shm"):
            p = Path(f"{TEST_DB_PATH}{ext}")
            if p.is_file():
                p.unlink()

    compose_ok, daemon_active, docker_note = _check_docker_compose()
    checks.append(("docker compose config validation", compose_ok, docker_note))

    all_passed = all(ok for _, ok, _ in checks)
    live_fps = float(metrics_data.get("worker_fps", 0.0))
    infer_ms = float(metrics_data.get("inference_latency_ms", 0.0))
    vram_report = metrics_data.get("gpu_vram_used_mb") or peak_vram_mb

    md_lines = [
        "# End-to-End Live Stack Integration Summary",
        "",
        f"Generated (UTC): `{datetime.now(timezone.utc).isoformat()}` | Weights: `02_model_training/weights/universal_best.pt`",
        "",
        "## 1. Live Telemetry (RTX 3050 6GB)",
        "",
        "| Metric | Measured Value |",
        "| :--- | ---: |",
        f"| **Worker Throughput (Capped 5 FPS Demo)** | `{live_fps:.2f} FPS` |",
        f"| **Mean Inference Latency** | `{infer_ms:.2f} ms` |",
        f"| **Startup-to-First-Confirmed-Event Latency** | `{first_event_latency_ms:.1f} ms` |" if first_event_latency_ms else "| **Startup-to-First-Confirmed-Event Latency** | `n/a` |",
        f"| **Peak GPU VRAM (NVML System Used)** | `{vram_report} MB` |",
        f"| **Blurred Evidence Snapshots Generated** | `{len(evidence_created)}` |",
        f"| **Overall Status** | `{'PASS' if all_passed else 'FAIL'}` |",
        "",
        "## 2. Verification Checklist",
        "",
        "| Check | Status | Details |",
        "| :--- | :---: | :--- |",
    ]
    for name, ok, detail in checks:
        md_lines.append(f"| {name} | {'PASS' if ok else 'FAIL'} | {detail} |")

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    summary_path = REPORTS_DIR / "e2e_integration_summary.md"
    summary_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print("\n=== E2E INTEGRATION SUMMARY ===", flush=True)
    for name, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)
    print(f"Saved report -> {summary_path}", flush=True)
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
