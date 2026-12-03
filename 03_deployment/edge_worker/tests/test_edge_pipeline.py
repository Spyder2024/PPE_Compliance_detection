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

from src.compliance_rules import ComplianceRuleEngine, ComplianceState, ConfirmedViolation, anatomical_zone_box, compute_ioa
from src.main import DiskRetryQueue, _save_anonymized_evidence, render_annotated_preview
from src.privacy_blur import anonymize_frame
from src.rtsp_reader import RTSPStreamReader, redact_stream_url
from src.tracker_engine import Detection


class TestPrivacyBlur(unittest.TestCase):
    def test_face_head_blur_and_upper25_fallback_preserve_background(self) -> None:
        # High-contrast checkerboard synthetic frame so Gaussian blur measurably reduces variance
        rng = np.random.default_rng(42)
        frame = rng.integers(0, 256, size=(400, 600, 3), dtype=np.uint8)

        # Person 1 has an explicit face detection (ID 1 in 10-class schema)
        p1 = Detection(0, "person", 0.95, (50, 50, 170, 350), track_id=1)
        f1 = Detection(1, "face", 0.90, (80, 60, 140, 120), track_id=None)
        # Person 2 has NO face detection -> must trigger upper-25% fallback (y: 50..125)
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

        # Safety glasses placed on Head zone (top 30%: y=200..380) -> matches
        glasses_head = Detection(4, "safety_glasses", 0.85, (440, 240, 520, 280))
        # Safety shoes placed wrongly on Head zone -> must NOT match Feet zone (bottom 25%: y=650..800)
        shoes_wrong = Detection(7, "safety_shoes", 0.85, (440, 240, 520, 280))
        # Apron placed on Torso zone (middle 45%: y=350..620) -> matches
        apron_torso = Detection(5, "apron_coat", 0.88, (420, 380, 540, 600))
        # Visible bare foot anchor in bottom 25% -> confirms safety_shoes is VIOLATION (not NOT_VISIBLE)
        bare_foot = Detection(3, "foot", 0.86, (440, 740, 520, 795))

        self.assertGreaterEqual(compute_ioa(glasses_head.bbox_xyxy, anatomical_zone_box(inside.bbox_xyxy, "safety_glasses")), 0.9)
        missing = engine.check_person_missing_ppe(inside, [inside, glasses_head, shoes_wrong, apron_torso, bare_foot])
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
        face = Detection(1, "face", 0.91, (240, 115, 320, 175))
        glasses = Detection(4, "safety_glasses", 0.88, (240, 120, 320, 160))

        # Feed 5 frames over 1.6s: V, V, COMPLIANT_BLIP, V, V -> ratio = 4/5 = 0.80 >= 0.75
        sequence = [
            (0.0, [person, face]),
            (0.4, [person, face]),
            (0.8, [person, face, glasses]),  # single compliant frame must NOT reset hysteresis
            (1.2, [person, face]),
            (1.6, [person, face]),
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
        viols_cd, _ = engine.evaluate([person, face], 10.0, (600, 800))
        self.assertEqual(len(viols_cd), 0)

        # After 60s cooldown (t=62.0s..63.6s): allowed to alert again
        re_triggered = []
        for ts in (62.0, 62.4, 62.8, 63.2):
            v, _ = engine.evaluate([person, face], ts, (600, 800))
            re_triggered.extend(v)
        self.assertEqual(len(re_triggered), 1)

    def test_half_human_bottom_edge_crop_no_shoe_alert(self) -> None:
        engine = ComplianceRuleEngine(
            camera_id="lathe_bay_01",
            required_ppe=["safety_shoes"],
            roi_polygon=[],
            window_sec=2.0,
            min_ratio=0.75,
            min_samples=4,
            edge_margin_px=15,
        )
        # Frame 600x800, person y2=590 >= 600 - 15 -> cropped at bottom edge
        waist_up = Detection(0, "person", 0.95, (200, 120, 380, 590), track_id=21)
        self.assertEqual(
            engine.evaluate_item_state(waist_up, "safety_shoes", [waist_up], (600, 800)),
            ComplianceState.NOT_VISIBLE,
        )
        alerts = []
        for ts in (0.0, 0.5, 1.0, 1.5, 2.0):
            viols, missing_map = engine.evaluate([waist_up], ts, (600, 800))
            alerts.extend(viols)
            self.assertEqual(missing_map.get("Track_21"), [])
        self.assertEqual(len(alerts), 0)

    def test_workbench_occlusion_no_foot_no_shoe_alert(self) -> None:
        engine = ComplianceRuleEngine(
            camera_id="lathe_bay_01",
            required_ppe=["safety_shoes"],
            roi_polygon=[],
            window_sec=2.0,
            min_ratio=0.75,
            min_samples=4,
            edge_margin_px=15,
        )
        # Person well inside frame (y2=450 < 585), but neither foot nor safety_shoes detected
        occluded = Detection(0, "person", 0.93, (200, 100, 360, 450), track_id=22)
        self.assertEqual(
            engine.evaluate_item_state(occluded, "safety_shoes", [occluded], (600, 800)),
            ComplianceState.NOT_VISIBLE,
        )
        alerts = []
        for ts in (0.0, 0.5, 1.0, 1.5, 2.0):
            viols, _ = engine.evaluate([occluded], ts, (600, 800))
            alerts.extend(viols)
        self.assertEqual(len(alerts), 0)

    def test_visible_bare_foot_triggers_shoe_violation(self) -> None:
        engine = ComplianceRuleEngine(
            camera_id="lathe_bay_01",
            required_ppe=["safety_shoes"],
            roi_polygon=[],
            window_sec=2.0,
            min_ratio=0.75,
            min_samples=4,
            edge_margin_px=15,
        )
        person = Detection(0, "person", 0.95, (200, 80, 380, 520), track_id=23)
        bare_foot = Detection(3, "foot", 0.89, (250, 470, 320, 515))
        self.assertEqual(
            engine.evaluate_item_state(person, "safety_shoes", [person, bare_foot], (600, 800)),
            ComplianceState.VIOLATION,
        )
        alerts = []
        for ts in (0.0, 0.5, 1.0, 1.5, 2.0):
            viols, _ = engine.evaluate([person, bare_foot], ts, (600, 800))
            alerts.extend(viols)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].violation_type, "missing_safety_shoes")

    def test_strict_or_logic_single_missing_item_triggers_alert(self) -> None:
        engine = ComplianceRuleEngine(
            camera_id="lathe_bay_01",
            required_ppe=["safety_glasses", "apron_coat", "gloves", "safety_shoes"],
            roi_polygon=[],
            window_sec=2.0,
            min_ratio=0.75,
            min_samples=4,
            edge_margin_px=15,
        )
        person = Detection(0, "person", 0.96, (200, 60, 400, 540), track_id=24)
        face = Detection(1, "face", 0.92, (260, 75, 340, 145))
        apron = Detection(5, "apron_coat", 0.90, (220, 190, 380, 390))
        gloves = Detection(6, "gloves", 0.88, (210, 320, 260, 380))
        shoes = Detection(7, "safety_shoes", 0.91, (250, 470, 340, 535))
        dets = [person, face, apron, gloves, shoes]

        alerts = []
        for ts in (0.0, 0.5, 1.0, 1.5, 2.0):
            viols, missing_map = engine.evaluate(dets, ts, (600, 800))
            alerts.extend(viols)
            self.assertEqual(missing_map.get("Track_24"), ["safety_glasses"])
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].violation_type, "missing_safety_glasses")

    def test_apron_coat_relaxed_torso_overlap_prevents_false_positive(self) -> None:
        engine = ComplianceRuleEngine(
            camera_id="lathe_bay_01",
            required_ppe=["apron_coat"],
            roi_polygon=[],
            window_sec=2.0,
            min_ratio=0.75,
            min_samples=4,
            edge_margin_px=15,
        )
        # Person height 400px -> expanded torso zone is y=160..440
        person = Detection(0, "person", 0.94, (200, 100, 380, 500), track_id=30)
        # Long lab coat extending below waist with conf=0.28
        long_coat = Detection(5, "apron_coat", 0.28, (215, 190, 365, 480))
        self.assertEqual(
            engine.evaluate_item_state(person, "apron_coat", [person, long_coat], (600, 800)),
            ComplianceState.COMPLIANT,
        )

    def test_waist_up_webcam_outstretched_hands_triggers_missing_gloves_not_shoes(self) -> None:
        engine = ComplianceRuleEngine(
            camera_id="live_camera_01",
            required_ppe=["gloves", "safety_shoes"],
            roi_polygon=[[0.05, 0.10], [0.95, 0.10], [0.95, 0.95], [0.05, 0.95]],
            window_sec=2.0,
            min_ratio=0.75,
            min_samples=4,
            edge_margin_px=15,
        )
        # Seated waist-up webcam person touching bottom edge (y2 == 480 == frame_h)
        person = Detection(0, "person", 0.92, (200, 80, 440, 480), track_id=41)
        # Outstretched bare hand slightly past right edge of person box (x=420..470, conf=0.19 >= 0.18)
        outstretched_hand = Detection(2, "hands", 0.19, (420, 260, 470, 330))

        self.assertTrue(engine.is_in_roi(person.bbox_xyxy, 640, 480))
        self.assertEqual(
            engine.evaluate_item_state(person, "safety_shoes", [person, outstretched_hand], (480, 640)),
            ComplianceState.NOT_VISIBLE,
        )
        self.assertEqual(
            engine.evaluate_item_state(person, "gloves", [person, outstretched_hand], (480, 640)),
            ComplianceState.VIOLATION,
        )

        alerts = []
        for ts in (0.0, 0.5, 1.0, 1.5, 2.0):
            viols, missing_map = engine.evaluate([person, outstretched_hand], ts, (480, 640))
            alerts.extend(viols)
            self.assertEqual(missing_map.get("Track_41"), ["gloves"])
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].violation_type, "missing_gloves")

    def test_closeup_webcam_visible_face_and_torso_triggers_glasses_and_apron_or_logic(self) -> None:
        engine = ComplianceRuleEngine(
            camera_id="live_camera_01",
            required_ppe=["safety_glasses", "apron_coat", "gloves"],
            roi_polygon=[[0.01, 0.01], [0.99, 0.01], [0.99, 0.99], [0.01, 0.99]],
            window_sec=2.0,
            min_ratio=0.75,
            min_samples=4,
            edge_margin_px=15,
        )
        # Close-up seated person (y1=4 near top edge, y2=480 bottom edge) with visible face box
        person = Detection(0, "person", 0.94, (180, 4, 460, 480), track_id=42)
        face = Detection(1, "face", 0.85, (250, 20, 390, 130))

        alerts = []
        for ts in (0.0, 0.5, 1.0, 1.5, 2.0):
            viols, missing_map = engine.evaluate([person, face], ts, (480, 640))
            alerts.extend(viols)
            self.assertEqual(sorted(missing_map.get("Track_42", [])), ["apron_coat", "safety_glasses"])

        emitted_types = sorted(v.violation_type for v in alerts)
        self.assertEqual(emitted_types, ["missing_apron_coat", "missing_safety_glasses"])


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

    def test_retry_queue_bounded_drop_oldest(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            q_path = Path(tmpdir) / "bounded_queue.jsonl"
            rq = DiskRetryQueue(q_path, max_entries=3)
            for i in range(6):
                rq.enqueue({"event_id": f"evt_{i}"})
            self.assertEqual(rq.pending_count(), 3)
            content = q_path.read_text(encoding="utf-8")
            self.assertNotIn("evt_0", content)
            self.assertIn("evt_5", content)


class TestSecurityAndEgressPrivacy(unittest.TestCase):
    def test_rtsp_url_redaction(self) -> None:
        self.assertEqual(
            redact_stream_url("rtsp://labuser:pass123@192.168.1.50:554/ch01"),
            "rtsp://***:***@192.168.1.50:554/ch01",
        )
        self.assertEqual(
            redact_stream_url("rtsp://mediamtx:8554/lathe_bay_01"),
            "rtsp://mediamtx:8554/lathe_bay_01",
        )

    def test_prewrite_blur_on_saved_snapshot_and_mjpeg_preview(self) -> None:
        import cv2

        rng = np.random.default_rng(7)
        raw = rng.integers(0, 256, size=(320, 480, 3), dtype=np.uint8)
        person = Detection(0, "person", 0.94, (100, 40, 220, 280), track_id=5)
        face = Detection(1, "face", 0.91, (130, 50, 190, 110), track_id=None)

        blurred = anonymize_frame(raw, [person, face], kernel_size=(51, 51))
        preview = render_annotated_preview(blurred, [person, face], [], {"Track_5": ["safety_glasses"]})

        # Preview face region must remain blurred compared to raw
        self.assertLess(float(np.std(preview[55:105, 135:185])), float(np.std(raw[55:105, 135:185])) * 0.5)

        # Saved evidence JPEG must be written strictly inside evidence dir and remain blurred
        with tempfile.TemporaryDirectory() as tmpdir:
            ev_dir = Path(tmpdir)
            viol = ConfirmedViolation(
                camera_id="../evil/lathe_bay_01",
                track_id="Track_5",
                violation_type="missing_safety_glasses",
                confidence=0.94,
                duration_sec=2.1,
                hysteresis_ratio=0.85,
                person_bbox=person.bbox_xyxy,
            )
            fname = _save_anonymized_evidence(blurred, ev_dir, viol)
            saved_path = (ev_dir / fname).resolve()
            self.assertEqual(saved_path.parent, ev_dir.resolve())
            self.assertTrue(saved_path.is_file())
            reloaded = cv2.imread(str(saved_path))
            self.assertIsNotNone(reloaded)
            self.assertLess(float(np.std(reloaded[55:105, 135:185])), float(np.std(raw[55:105, 135:185])) * 0.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
