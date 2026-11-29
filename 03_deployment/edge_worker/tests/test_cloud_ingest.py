"""CPU-only verification tests for Method 2 Cloud WebSocket Ingest & Capture Agent."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

DEPLOYMENT_ROOT = Path(__file__).resolve().parents[2]
EDGE_WORKER_ROOT = DEPLOYMENT_ROOT / "edge_worker"
CAPTURE_AGENT_ROOT = DEPLOYMENT_ROOT / "capture_agent"

for p in (EDGE_WORKER_ROOT, CAPTURE_AGENT_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import agent as capture_agent  # noqa: E402
from src import main as edge_main  # noqa: E402
from src.compliance_rules import ComplianceRuleEngine  # noqa: E402
from src.tracker_engine import Detection  # noqa: E402


class _MockTracker:
    """Deterministic CPU-only mock detector returning a person with face but missing safety_glasses."""

    def track_frame(self, frame: np.ndarray) -> list[Detection]:
        h, w = frame.shape[:2]
        return [
            Detection(
                class_id=0,
                class_name="person",
                conf=0.92,
                bbox_xyxy=(w * 0.2, h * 0.1, w * 0.8, h * 0.9),
                track_id=14,
            ),
            Detection(
                class_id=2,
                class_name="face",
                conf=0.90,
                bbox_xyxy=(w * 0.4, h * 0.14, w * 0.6, h * 0.30),
                track_id=None,
            ),
        ]


class TestCloudIngest(unittest.TestCase):
    def test_ws_ingest_rejects_unauthorized_when_api_key_set(self) -> None:
        with patch.dict(os.environ, {"INTERNAL_API_KEY": "super-secret-cloud-key"}):
            client = TestClient(edge_main.preview_app)

            # Missing header -> 1008 Policy Violation
            with self.assertRaises(WebSocketDisconnect) as exc_missing:
                with client.websocket_connect("/ws/ingest/lathe_bay_01"):
                    pass
            self.assertEqual(exc_missing.exception.code, 1008)

            # Wrong header -> 1008 Policy Violation
            with self.assertRaises(WebSocketDisconnect) as exc_wrong:
                with client.websocket_connect(
                    "/ws/ingest/lathe_bay_01", headers={"X-API-Key": "wrong-key"}
                ):
                    pass
            self.assertEqual(exc_wrong.exception.code, 1008)

    def test_ws_ingest_pipeline_processes_capture_agent_jpegs_and_updates_preview(self) -> None:
        camera_id = "lathe_bay_01"
        with edge_main._jpegs_lock:
            edge_main._latest_jpegs.pop(camera_id, None)

        tracker = _MockTracker()
        roi = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
        rules = ComplianceRuleEngine(
            camera_id=camera_id,
            required_ppe=["safety_glasses"],
            roi_polygon=roi,
            window_sec=2.0,
            min_ratio=0.75,
            min_samples=4,
            cooldown_sec=60.0,
        )

        confirmed_all = []
        blurred_frames = []
        frame_counter = {"n": 0}

        def _hook(cid: str, frame: np.ndarray, _rx_ts: float) -> None:
            sim_ts = 1000.0 + frame_counter["n"] * 0.25
            frame_counter["n"] += 1
            viols, blurred, _ = edge_main.process_frame_sync(cid, frame, sim_ts, tracker, rules, roi)
            confirmed_all.extend(viols)
            blurred_frames.append(blurred)

        # High-contrast synthetic frame (>960px wide to verify capture_agent resize)
        raw_frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        raw_frame[100:260, 500:780] = 255
        raw_frame[150:200, 600:650] = 0
        jpeg_payload = capture_agent.encode_frame_jpeg(raw_frame, max_width=960, jpeg_quality=75)
        self.assertTrue(jpeg_payload.startswith(b"\xff\xd8\xff"))

        decoded_check = cv2.imdecode(np.frombuffer(jpeg_payload, dtype=np.uint8), cv2.IMREAD_COLOR)
        self.assertIsNotNone(decoded_check)
        self.assertEqual(decoded_check.shape[1], 960)

        with patch.dict(os.environ, {"INTERNAL_API_KEY": "test-cloud-key-123"}):
            with patch.object(edge_main, "_cloud_frame_hook", _hook):
                client = TestClient(edge_main.preview_app)
                with client.websocket_connect(
                    f"/ws/ingest/{camera_id}", headers={"X-API-Key": "test-cloud-key-123"}
                ) as ws:
                    for _ in range(6):
                        ws.send_bytes(jpeg_payload)

        self.assertEqual(len(confirmed_all), 1)
        self.assertEqual(confirmed_all[0].violation_type, "missing_safety_glasses")
        self.assertEqual(confirmed_all[0].track_id, "Track_14")

        self.assertTrue(len(blurred_frames) > 0)
        self.assertFalse(np.array_equal(decoded_check, blurred_frames[-1]))

        with edge_main._jpegs_lock:
            self.assertIn(camera_id, edge_main._latest_jpegs)
            self.assertTrue(edge_main._latest_jpegs[camera_id].startswith(b"\xff\xd8\xff"))

    def test_cloud_docker_compose_config_valid(self) -> None:
        compose_file = DEPLOYMENT_ROOT / "docker-compose.cloud.yml"
        self.assertTrue(compose_file.is_file())
        proc = subprocess.run(
            ["docker", "compose", "-f", str(compose_file), "config", "--quiet"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"docker compose config failed: {proc.stderr}")


if __name__ == "__main__":
    unittest.main()
