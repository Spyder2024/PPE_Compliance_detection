"""100% CPU-only unit tests for Edge Worker pipeline (mocked detections, synthetic NumPy frames)."""

from __future__ import annotations

import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

import httpx
import numpy as np

EDGE_WORKER_ROOT = Path(__file__).resolve().parents[1]
if str(EDGE_WORKER_ROOT) not in sys.path:
    sys.path.insert(0, str(EDGE_WORKER_ROOT))

from src.compliance_rules import ComplianceRuleEngine, anatomical_zone_box, compute_ioa
from src.main import DiskRetryQueue
from src.privacy_blur import anonymize_frame
from src.rtsp_reader import RTSPStreamReader
from src.tracker_engine import Detection


class TestPrivacyBlur(unittest.TestCase):
    def test_face_head_blur_and_upper25_fallback_preserve_background(self) -> None:
        # High-contrast checkerboard synthetic frame so Gaussian blur measurably reduces variance
        rng = np.random.default_rng(42)
        frame = rng.integers(0, 256, size=(400, 600, 3), dtype=np.uint8)

        # Person 1 has an explicit face detection (ID 2)
        p1 = Detection(0, "person", 0.95, (50, 50, 170, 350), track_id=1)
        f1 = Detection(2, "face", 0.90, (80, 60, 140, 120), track_id=None)
        # Person 2 has NO face/head detection -> must trigger upper-25% fallback (y: 50..125)
        p2 = Detection(0, "person", 0.92, (350, 50, 470, 350), track_id=2)

        blurred = anonymize_frame(frame, [p1, f1, p2], kernel_size=(51, 51), pad_ratio=0.10)

        # 1. Explicit face region is blurred (variance drops sharply)
        orig_face_std = float(np.std(frame[60:120, 80:140]))
        blur_face_std = float(np.std(blurred[60:120, 80:140]))
        self.assertLess(blur_face_std, orig_face_std * 0.5)

        # 2. Person 2 upper-25% fallback region (y: 50..125, x: 350..470) is blurred
        orig_fb_std = float(np.std(frame[50:125, 350:470]))
        blur_fb_std = float(np.std(blurred[50:125, 350:470]))
        self.assertLess(blur_fb_std, orig_fb_std * 0.5)

        # 3. Person 2 torso below top-25% and background corner remain untouched
        np.testing.assert_array_equal(frame[150:350, 350:470], blurred[150:350, 350:470])
        np.testing.assert_array_equal(frame[0:40, 0:40], blurred[0:40, 0:40])
        np.testing.assert_array_equal(frame[360:400, 500:600], blurred[360:400, 500:600])


class TestComplianceRules(unittest.TestCase):
    def test_roi_exclusion_and_anatomical_ioa(self) -> None:
        engine = ComplianceRuleEngine(
            camera_id="lathe_bay_01",
            required_ppe=["safety_glasses", "apron_coat", "safety_shoes"],
            roi_polygon=[[0.2, 0.2], [0.8, 0.2], [0.8, 0.9], [0.2, 0.9]],
            window_sec=2.0,
            min_ratio=0.75,
            min_samples=4,
            cooldown_sec=60.0,
        )
        # Person outside ROI (foot centroid at x=50, y=500 -> norm x=0.05 < 0.2)
        outside = Detection(0, "person", 0.9, (20, 200, 80, 500), track_id=9)
        self.assertFalse(engine.is_in_roi(outside.bbox_xyxy, 1000, 1000))

        # Person inside ROI (x=400..560, y=200..800 -> foot centroid (480, 800))
        inside = Detection(0, "person", 0.95, (400, 200, 560, 800), track_id=14)
        self.assertTrue(engine.is_in_roi(inside.bbox_xyxy, 1000, 1000))

        # Safety glasses placed on Head zone (top 25%: y=200..350) -> matches
        glasses_head = Detection(5, "safety_glasses", 0.85, (440, 240, 520, 280))
        # Safety shoes placed wrongly on Head zone -> must NOT match Feet zone (bottom 20%: y=680..800)
        shoes_wrong = Detection(7, "safety_shoes", 0.85, (440, 240, 520, 280))
        # Apron placed on Torso zone (middle 45%: y=350..620) -> matches
        apron_torso = Detection(8, "apron_coat", 0.88, (420, 380, 540, 600))

        self.assertGreaterEqual(compute_ioa(glasses_head.bbox_xyxy, anatomical_zone_box(inside.bbox_xyxy, "safety_glasses")), 0.9)
        missing = engine.check_person_missing_ppe(inside, [inside, glasses_head, shoes_wrong, apron_torso])
        self.assertEqual(missing, ["safety_shoes"])

    def test_hysteresis_survives_single_compliant_blip_and_enforces_cooldown(self) -> None:
        engine = ComplianceRuleEngine(
            camera_id="lathe_bay_01",
            required_ppe=["safety_glasses"],
            roi_polygon=[],
            window_sec=2.0,
            min_ratio=0.75,
            min_samples=4,
            cooldown_sec=60.0,
        )
        person = Detection(0, "person", 0.94, (200, 100, 360, 500), track_id=7)
        glasses = Detection(5, "safety_glasses", 0.88, (240, 120, 320, 160))

        # Feed 5 frames over 1.6s: V, V, COMPLIANT_BLIP, V, V -> ratio = 4/5 = 0.80 >= 0.75
        sequence = [
            (0.0, [person]),
            (0.4, [person]),
            (0.8, [person, glasses]),  # single compliant frame must NOT reset hysteresis
            (1.2, [person]),
            (1.6, [person]),
        ]
        triggered = []
        for ts, dets in sequence:
            viols, _ = engine.evaluate(dets, ts, (600, 800))
            triggered.extend(viols)

        self.assertEqual(len(triggered), 1)
        self.assertEqual(triggered[0].track_id, "Track_7")
        self.assertEqual(triggered[0].violation_type, "missing_safety_glasses")
        self.assertGreaterEqual(triggered[0].hysteresis_ratio, 0.75)

        # Within 60s cooldown (t=10.0s): must be suppressed
        viols_cd, _ = engine.evaluate([person], 10.0, (600, 800))
        self.assertEqual(len(viols_cd), 0)

        # After 60s cooldown (t=62.0s..63.6s): allowed to alert again
        re_triggered = []
        for ts in (62.0, 62.4, 62.8, 63.2):
            v, _ = engine.evaluate([person], ts, (600, 800))
            re_triggered.extend(v)
        self.assertEqual(len(re_triggered), 1)


class TestRTSPReaderBuffer(unittest.TestCase):
    def test_drop_oldest_maxsize1_never_blocks(self) -> None:
        reader = RTSPStreamReader(source="rtsp://dummy:8554/test", target_fps=4.0)
        for i in range(10):
            f = np.full((32, 32, 3), i, dtype=np.uint8)
            reader.push_frame(f, timestamp_s=float(i))
            self.assertLessEqual(reader.queue_size(), 1)

        self.assertEqual(reader.queue_size(), 1)
        self.assertEqual(reader.dropped_frames, 9)
        item = reader.read(timeout=0.5)
        self.assertIsNotNone(item)
        assert item is not None
        ts, latest = item
        self.assertEqual(ts, 9.0)
        self.assertEqual(int(latest[0, 0, 0]), 9)


class TestDiskRetryQueue(unittest.TestCase):
    def test_enqueue_and_flush_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            q_path = Path(tmpdir) / "retry_queue.jsonl"
            rq = DiskRetryQueue(q_path)
            rq.enqueue({"event_id": "evt_q1", "camera_id": "lathe_bay_01"})
            rq.enqueue({"event_id": "evt_q2", "camera_id": "welding_bay_02"})
            self.assertEqual(rq.pending_count(), 2)

            received: list[str] = []

            def _handler(request: httpx.Request) -> httpx.Response:
                received.append(request.content.decode("utf-8"))
                return httpx.Response(200, json={"ok": True})

            async def _run_flush() -> int:
                transport = httpx.MockTransport(_handler)
                async with httpx.AsyncClient(transport=transport) as client:
                    return await rq.flush(client, "http://safety-api:8000")

            flushed = asyncio.run(_run_flush())
            self.assertEqual(flushed, 2)
            self.assertEqual(rq.pending_count(), 0)
            self.assertEqual(len(received), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
