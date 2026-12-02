#!/usr/bin/env python3
"""Method 1: One-command Windows 11 + RTX 3050 Local PC Server launcher.

Starts:
  1. safety-api   (FastAPI + SQLite WAL on http://localhost:8000)
  2. edge-worker  (YOLO26 + ByteTrack + Privacy Blur on http://localhost:8001, DEPLOYMENT_MODE=local)
  3. dashboard    (Thin Streamlit UI on http://localhost:8501)
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEPLOYMENT_DIR = PROJECT_ROOT / "03_deployment"
BACKEND_DIR = DEPLOYMENT_DIR / "backend"
EDGE_WORKER_DIR = DEPLOYMENT_DIR / "edge_worker"
FRONTEND_DIR = DEPLOYMENT_DIR / "frontend"
STORAGE_DIR = DEPLOYMENT_DIR / "storage"
DEFAULT_CAMERAS_YAML = DEPLOYMENT_DIR / "configs" / "cameras.yaml"
RUNTIME_CAMERAS_YAML = STORAGE_DIR / "_local_runtime_cameras.yaml"
DEFAULT_WEIGHTS = PROJECT_ROOT / "02_model_training" / "weights" / "universal_best.pt"
DEMO_MP4 = STORAGE_DIR / "demo_lab_feed.mp4"


def _build_runtime_cameras(
    source_mode: str,
    camera_id: str,
    webcam_index: int,
    rtsp_url_override: str | None,
) -> Path:
    base_cfg = yaml.safe_load(DEFAULT_CAMERAS_YAML.read_text(encoding="utf-8")) or {}
    cameras: list[dict[str, Any]] = [dict(c) for c in base_cfg.get("cameras", [])]

    runtime_cams: list[dict[str, Any]] = []
    primary = next((dict(c) for c in cameras if c.get("camera_id") == camera_id), None)
    if primary is None:
        primary = {
            "camera_id": camera_id,
            "name": "Manufacturing & Welding Lab Bay",
            "target_fps": 4,
            "window_sec": 2.0,
            "min_ratio": 0.75,
            "min_samples": 4,
            "cooldown_sec": 60,
            "on_demand": False,
            "roi_polygon": [[0.05, 0.10], [0.95, 0.10], [0.95, 0.95], [0.05, 0.95]],
            "required_ppe": ["safety_glasses", "apron_coat", "gloves", "safety_shoes"],
        }

    if source_mode == "webcam":
        primary["rtsp_url"] = str(webcam_index)
        primary["on_demand"] = False
    elif source_mode == "demo":
        if not DEMO_MP4.is_file():
            raise FileNotFoundError(
                f"Demo video not found at {DEMO_MP4}. Run 03_deployment/scripts/build_demo_video.py first."
            )
        primary["rtsp_url"] = str(DEMO_MP4.resolve())
        primary["on_demand"] = False
    elif source_mode == "rtsp":
        if rtsp_url_override:
            primary["rtsp_url"] = rtsp_url_override
        elif not primary.get("rtsp_url"):
            primary["rtsp_url"] = os.environ.get("RTSP_URL", "rtsp://127.0.0.1:8554/lathe_bay_01")
        primary["on_demand"] = False
    runtime_cams.append(primary)

    # Always include on-demand webcam Bay 2 (live_camera_01) when primary is not live_camera_01
    if camera_id != "live_camera_01":
        live_cam = next((dict(c) for c in cameras if c.get("camera_id") == "live_camera_01"), None)
        if live_cam is not None:
            live_cam["rtsp_url"] = str(webcam_index)
            live_cam["on_demand"] = True
            runtime_cams.append(live_cam)

    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    RUNTIME_CAMERAS_YAML.write_text(
        yaml.safe_dump({"cameras": runtime_cams}, sort_keys=False), encoding="utf-8"
    )
    return RUNTIME_CAMERAS_YAML


def _terminate_processes(procs: list[tuple[str, subprocess.Popen[Any]]]) -> None:
    print("\n[LOCAL] Shutting down services cleanly...", flush=True)
    for name, proc in reversed(procs):
        if proc.poll() is None:
            print(f"  -> Stopping {name} (pid={proc.pid})", flush=True)
            proc.terminate()
    deadline = time.monotonic() + 5.0
    for name, proc in reversed(procs):
        remaining = max(0.2, deadline - time.monotonic())
        if proc.poll() is None:
            try:
                proc.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                print(f"  -> Force killing {name} (pid={proc.pid})", flush=True)
                proc.kill()
    if RUNTIME_CAMERAS_YAML.is_file():
        try:
            RUNTIME_CAMERAS_YAML.unlink()
        except OSError:
            pass
    print("[LOCAL] All services stopped.", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch Local PC PPE Compliance Server (Method 1).")
    parser.add_argument("--source", choices=["webcam", "rtsp", "demo"], default="demo")
    parser.add_argument("--camera-id", default="lathe_bay_01")
    parser.add_argument("--webcam-index", type=int, default=0)
    parser.add_argument("--rtsp-url", default=None, help="Optional RTSP URL override when --source rtsp.")
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    args = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")
    if not args.weights.is_file():
        print(f"[ERROR] Model weights not found: {args.weights}", file=sys.stderr)
        return 1

    runtime_cfg = _build_runtime_cameras(
        args.source, args.camera_id, args.webcam_index, args.rtsp_url
    )

    env = os.environ.copy()
    env["DEPLOYMENT_MODE"] = "local"
    env["DATABASE_PATH"] = str((STORAGE_DIR / "db" / "safety_events.db").resolve())
    env["DB_PATH"] = env["DATABASE_PATH"]
    env["EVIDENCE_DIR"] = str((STORAGE_DIR / "evidence").resolve())
    env["RETRY_QUEUE_PATH"] = str((STORAGE_DIR / "retry_queue.jsonl").resolve())
    env["CAMERAS_CONFIG"] = str(runtime_cfg.resolve())
    env["MODEL_WEIGHTS_PATH"] = str(args.weights.resolve())
    env["SAFETY_API_URL"] = "http://127.0.0.1:8000"
    env["BACKEND_URL"] = "http://127.0.0.1:8000"
    env["EDGE_PREVIEW_PORT"] = "8001"
    env["EDGE_PREVIEW_URL"] = "http://localhost:8001"
    env["VITE_BACKEND_URL"] = "http://127.0.0.1:8000"
    env["VITE_EDGE_PREVIEW_URL"] = "http://127.0.0.1:8001"
    if env.get("INTERNAL_API_KEY"):
        env["VITE_INTERNAL_API_KEY"] = env["INTERNAL_API_KEY"]

    procs: list[tuple[str, subprocess.Popen[Any]]] = []
    stop_requested = False

    def _handle_signal(_signum: int, _frame: Any) -> None:
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        api_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
            cwd=str(BACKEND_DIR),
            env=env,
        )
        procs.append(("safety-api", api_proc))
        time.sleep(2.0)

        worker_proc = subprocess.Popen(
            [sys.executable, "-m", "src.main"],
            cwd=str(EDGE_WORKER_DIR),
            env=env,
        )
        procs.append(("edge-worker", worker_proc))
        time.sleep(2.0)

        npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
        dash_proc = subprocess.Popen(
            [npm_cmd, "run", "dev", "--", "--port", "8501", "--host"],
            cwd=str(FRONTEND_DIR),
            env=env,
        )
        procs.append(("dashboard", dash_proc))

        print("\n" + "=" * 72, flush=True)
        print("  Manufacturing Lab PPE Compliance — Local PC Server (Method 1)", flush=True)
        print("=" * 72, flush=True)
        print(f"  Source Mode : {args.source} (camera_id={args.camera_id})", flush=True)
        print(f"  Dashboard   : http://localhost:8501", flush=True)
        print(f"  API Docs    : http://localhost:8000/docs", flush=True)
        print(f"  Live MJPEG  : http://localhost:8001/stream/{args.camera_id}", flush=True)
        print("  Press Ctrl+C to stop all services cleanly.", flush=True)
        print("=" * 72 + "\n", flush=True)

        while not stop_requested:
            for name, proc in procs:
                code = proc.poll()
                if code is not None:
                    print(f"[LOCAL] Service '{name}' exited unexpectedly with code {code}.", flush=True)
                    stop_requested = True
                    break
            time.sleep(0.5)
    finally:
        _terminate_processes(procs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
