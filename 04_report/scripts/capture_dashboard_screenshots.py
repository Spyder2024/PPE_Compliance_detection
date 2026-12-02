#!/usr/bin/env python3
"""Capture real screenshots of all 3 React Command Center tabs into 04_report/assets/figures/
using local safety-api + Vite dev server + headless Chrome DevTools Protocol (CDP).
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import websockets

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEPLOY_DIR = PROJECT_ROOT / "03_deployment"
OUT_DIR = PROJECT_ROOT / "04_report" / "assets" / "figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHROME_EXE = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


async def _cdp_call(ws, msg_id: int, method: str, params: dict | None = None) -> dict:
    await ws.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
    while True:
        raw = await ws.recv()
        data = json.loads(raw)
        if data.get("id") == msg_id:
            return data


async def _capture_tabs(cdp_port: int) -> None:
    targets = httpx.get(f"http://127.0.0.1:{cdp_port}/json/list", timeout=5.0).json()
    page = next(t for t in targets if t.get("type") == "page")
    ws_url = page["webSocketDebuggerUrl"]

    async with websockets.connect(ws_url, max_size=20 * 1024 * 1024) as ws:
        mid = 1
        await _cdp_call(ws, mid, "Page.enable"); mid += 1
        await _cdp_call(ws, mid, "Emulation.setDeviceMetricsOverride", {
            "width": 1440, "height": 900, "deviceScaleFactor": 2, "mobile": False
        }); mid += 1
        await _cdp_call(ws, mid, "Page.navigate", {"url": "http://127.0.0.1:8501"}); mid += 1
        await asyncio.sleep(3.5)

        # Switch to crisp Light Mode for print BlackBook readability!
        await _cdp_call(ws, mid, "Runtime.evaluate", {
            "expression": "localStorage.setItem('ppe_theme', 'light'); document.documentElement.classList.remove('dark');"
        }); mid += 1
        await asyncio.sleep(0.8)

        # 1. Operations Overview
        res = await _cdp_call(ws, mid, "Page.captureScreenshot", {"format": "png"}); mid += 1
        (OUT_DIR / "fig_5_1_dashboard_overview.png").write_bytes(base64.b64decode(res["result"]["data"]))
        print("[CAPTURE] Saved fig_5_1_dashboard_overview.png", flush=True)

        # 2. Incident Triage Feed
        await _cdp_call(ws, mid, "Runtime.evaluate", {
            "expression": "Array.from(document.querySelectorAll('button')).find(b => b.textContent && b.textContent.includes('Incident Triage')).click();"
        }); mid += 1
        await asyncio.sleep(1.5)
        res = await _cdp_call(ws, mid, "Page.captureScreenshot", {"format": "png"}); mid += 1
        (OUT_DIR / "fig_5_2_incident_triage.png").write_bytes(base64.b64decode(res["result"]["data"]))
        print("[CAPTURE] Saved fig_5_2_incident_triage.png", flush=True)

        # 3. Compliance Analytics & Audit
        await _cdp_call(ws, mid, "Runtime.evaluate", {
            "expression": "Array.from(document.querySelectorAll('button')).find(b => b.textContent && b.textContent.includes('Compliance Analytics')).click();"
        }); mid += 1
        await asyncio.sleep(2.0)
        res = await _cdp_call(ws, mid, "Page.captureScreenshot", {"format": "png"}); mid += 1
        (OUT_DIR / "fig_5_3_analytics_audit.png").write_bytes(base64.b64decode(res["result"]["data"]))
        print("[CAPTURE] Saved fig_5_3_analytics_audit.png", flush=True)


def main() -> None:
    env = os.environ.copy()
    env["DATABASE_PATH"] = str((DEPLOY_DIR / "storage" / "db" / "safety_events.db").resolve())
    env["EVIDENCE_DIR"] = str((DEPLOY_DIR / "storage" / "evidence").resolve())
    env["CAMERAS_CONFIG"] = str((DEPLOY_DIR / "configs" / "cameras.yaml").resolve())
    env["VITE_BACKEND_URL"] = "http://127.0.0.1:8000"
    env["VITE_EDGE_PREVIEW_URL"] = "http://127.0.0.1:8001"

    procs: list[subprocess.Popen] = []
    chrome_profile = tempfile.mkdtemp(prefix="ppe_cdp_")
    try:
        api_p = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
            cwd=str(DEPLOY_DIR / "backend"),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(api_p)

        npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
        ui_p = subprocess.Popen(
            [npm_cmd, "run", "dev", "--", "--port", "8501", "--host"],
            cwd=str(DEPLOY_DIR / "frontend"),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(ui_p)

        for _ in range(40):
            try:
                if httpx.get("http://127.0.0.1:8000/health", timeout=1.0).status_code == 200 and \
                   httpx.get("http://127.0.0.1:8501", timeout=1.0).status_code == 200:
                    break
            except Exception:
                time.sleep(0.4)

        # Post sample telemetry so top bar displays active v2 model + realistic telemetry
        httpx.post(
            "http://127.0.0.1:8000/api/worker/telemetry",
            json={"fps": 4.0, "inference_latency_ms": 17.6, "dropped_frames": 0,
                  "active_streams": 1, "model_name": "universal_v2_best.pt", "num_classes": 10},
            timeout=3.0,
        )

        chrome_p = subprocess.Popen(
            [
                str(CHROME_EXE),
                "--headless=new",
                "--disable-gpu",
                "--remote-debugging-port=9233",
                f"--user-data-dir={chrome_profile}",
                "--window-size=1440,900",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(chrome_p)
        time.sleep(2.0)

        asyncio.run(_capture_tabs(9233))
    finally:
        for p in reversed(procs):
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=3)
                except Exception:
                    p.kill()


if __name__ == "__main__":
    main()
