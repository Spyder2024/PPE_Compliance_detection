"""CPU-only unit & integration tests for the FastAPI Safety API (03_deployment/backend/)."""

from __future__ import annotations

import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEPLOYMENT_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


class TestSafetyAPI(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmpdir.name)
        self.db_path = self.tmp_path / "test_safety_events.db"
        self.evidence_dir = self.tmp_path / "evidence"
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        # Create a valid dummy JPEG snapshot inside evidence dir
        self.valid_snap = self.evidence_dir / "lab_cam_01_Track_14_test.jpg"
        self.valid_snap.write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9")

        os.environ["DATABASE_PATH"] = str(self.db_path)
        os.environ["EVIDENCE_DIR"] = str(self.evidence_dir)
        os.environ["ALERT_COOLDOWN_SEC"] = "60"
        os.environ["ENABLE_OLLAMA_AUDIT"] = "false"
        os.environ.pop("INTERNAL_API_KEY", None)
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        os.environ.pop("TELEGRAM_CHAT_ID", None)

        from app.main import app, event_deduplicator

        event_deduplicator.clear()
        self.client_cm = TestClient(app)
        self.client = self.client_cm.__enter__()

    def tearDown(self) -> None:
        self.client_cm.__exit__(None, None, None)
        self._tmpdir.cleanup()

    def test_health_and_wal_mode(self) -> None:
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["db_journal_mode"], "wal")
        self.assertTrue(body["db_writable"])
        self.assertTrue(body["evidence_dir_writable"])

    def test_event_creation_dedup_and_triage(self) -> None:
        payload = {
            "event_id": "evt_test_001",
            "camera_id": "lab_cam_01",
            "track_id": "Track_14",
            "violation_type": "missing_safety_glasses",
            "confidence": 0.91,
            "duration_sec": 2.4,
            "snapshot_filename": self.valid_snap.name,
            "severity": "WARNING",
        }
        r1 = self.client.post("/api/events", json=payload)
        self.assertEqual(r1.status_code, 200)
        d1 = r1.json()
        self.assertFalse(d1["deduplicated"])
        self.assertEqual(d1["status"], "NEW")

        # Second identical (camera_id, track_id, violation_type) within cooldown must deduplicate
        payload_dup = {**payload, "event_id": "evt_test_002"}
        r2 = self.client.post("/api/events", json=payload_dup)
        self.assertEqual(r2.status_code, 200)
        self.assertTrue(r2.json()["deduplicated"])

        # Only 1 event should be persisted in SQLite
        listed = self.client.get("/api/events").json()
        self.assertEqual(len(listed), 1)

        # Triage transition: NEW -> ACKNOWLEDGED -> FALSE_POSITIVE
        t1 = self.client.patch("/api/events/evt_test_001/triage", json={"status": "ACKNOWLEDGED"})
        self.assertEqual(t1.status_code, 200)
        self.assertEqual(t1.json()["status"], "ACKNOWLEDGED")

        t2 = self.client.patch(
            "/api/events/evt_test_001/triage",
            json={"status": "FALSE_POSITIVE", "audit_summary": "Verified glare artifact"},
        )
        self.assertEqual(t2.status_code, 200)
        self.assertEqual(t2.json()["status"], "FALSE_POSITIVE")
        self.assertEqual(t2.json()["audit_summary"], "Verified glare artifact")

    def test_evidence_path_traversal_blocked(self) -> None:
        r_ok = self.client.get(f"/api/evidence/{self.valid_snap.name}")
        self.assertEqual(r_ok.status_code, 200)

        # Non-JPEG file inside evidence dir must be rejected
        non_jpg = self.evidence_dir / "cleanup_retention.py"
        non_jpg.write_text("# script", encoding="utf-8")
        r_py = self.client.get("/api/evidence/cleanup_retention.py")
        self.assertEqual(r_py.status_code, 400)

        for bad_path in (
            "/api/evidence/../../.env",
            "/api/evidence/..%2F..%2F.env",
            "/api/evidence/..\\..\\.env",
        ):
            r_bad = self.client.get(bad_path)
            self.assertIn(r_bad.status_code, (400, 404), f"Failed to block {bad_path}: {r_bad.status_code}")

    def test_api_key_enforcement(self) -> None:
        os.environ["INTERNAL_API_KEY"] = "test-secret-key-123"
        try:
            payload = {
                "event_id": "evt_auth_001",
                "camera_id": "lathe_bay_01",
                "track_id": "Track_21",
                "violation_type": "missing_apron_coat",
                "confidence": 0.89,
                "duration_sec": 2.2,
                "snapshot_filename": self.valid_snap.name,
                "severity": "WARNING",
            }
            # Missing key -> 401
            self.assertEqual(self.client.post("/api/events", json=payload).status_code, 401)
            # Wrong key -> 401
            self.assertEqual(
                self.client.post("/api/events", json=payload, headers={"X-API-Key": "wrong"}).status_code,
                401,
            )
            self.assertEqual(
                self.client.post("/api/audit/shift-summary").status_code,
                401,
            )
            # Valid key -> 200
            r_ok = self.client.post(
                "/api/events", json=payload, headers={"X-API-Key": "test-secret-key-123"}
            )
            self.assertEqual(r_ok.status_code, 200)
            r_triage_unauth = self.client.patch(
                "/api/events/evt_auth_001/triage", json={"status": "ACKNOWLEDGED"}
            )
            self.assertEqual(r_triage_unauth.status_code, 401)
            r_triage_ok = self.client.patch(
                "/api/events/evt_auth_001/triage",
                json={"status": "ACKNOWLEDGED"},
                headers={"X-API-Key": "test-secret-key-123"},
            )
            self.assertEqual(r_triage_ok.status_code, 200)
        finally:
            os.environ.pop("INTERNAL_API_KEY", None)

    def test_csv_formula_injection_neutralized(self) -> None:
        self.client.post(
            "/api/events",
            json={
                "event_id": "evt_csv_001",
                "camera_id": "lathe_bay_01",
                "track_id": "Track_99",
                "violation_type": "missing_safety_glasses",
                "confidence": 0.9,
                "duration_sec": 2.5,
                "snapshot_filename": self.valid_snap.name,
                "severity": "WARNING",
            },
        )
        self.client.patch(
            "/api/events/evt_csv_001/triage",
            json={"status": "ACKNOWLEDGED", "audit_summary": "=CMD|' /C calc'!A0"},
        )
        csv_text = self.client.get("/api/export/csv").text
        self.assertIn("'=CMD|' /C calc'!A0", csv_text)

    def test_rtsp_credential_masking_in_cameras(self) -> None:
        from app import main as app_main

        original = list(app_main.loaded_cameras)
        app_main.loaded_cameras = [
            {
                "camera_id": "secret_cam",
                "name": "Secured Bay",
                "rtsp_url": "rtsp://admin:supersecret@10.0.0.5:554/stream1",
                "required_ppe": ["helmet"],
            }
        ]
        try:
            resp = self.client.get("/api/cameras")
            self.assertEqual(resp.status_code, 200)
            cam_url = resp.json()["cameras"][0]["rtsp_url"]
            self.assertNotIn("supersecret", cam_url)
            self.assertNotIn("admin", cam_url)
            self.assertEqual(cam_url, "rtsp://***:***@10.0.0.5:554/stream1")
        finally:
            app_main.loaded_cameras = original

    def test_stats_csv_audit_cameras_and_metrics(self) -> None:
        self.client.post(
            "/api/events",
            json={
                "event_id": "evt_stats_001",
                "camera_id": "welding_bay_02",
                "track_id": "Track_07",
                "violation_type": "missing_helmet",
                "confidence": 0.88,
                "duration_sec": 3.1,
                "snapshot_filename": self.valid_snap.name,
                "severity": "CRITICAL",
            },
        )

        r_stats = self.client.get("/api/stats")
        self.assertEqual(r_stats.status_code, 200)
        self.assertEqual(r_stats.json()["total_events"], 1)

        r_cams = self.client.get("/api/cameras")
        self.assertEqual(r_cams.status_code, 200)
        self.assertGreaterEqual(r_cams.json()["count"], 1)

        r_csv = self.client.get("/api/export/csv")
        self.assertEqual(r_csv.status_code, 200)
        self.assertIn("evt_stats_001", r_csv.text)

        r_audit = self.client.post("/api/audit/shift-summary")
        self.assertEqual(r_audit.status_code, 200)
        audit = r_audit.json()
        self.assertEqual(audit["source"], "deterministic")
        self.assertEqual(audit["top_violation"], "missing_helmet")

        r_tel = self.client.post(
            "/api/worker/telemetry",
            json={"fps": 4.2, "inference_latency_ms": 18.5, "dropped_frames": 0, "active_streams": 2},
        )
        self.assertEqual(r_tel.status_code, 200)

        r_metrics = self.client.get("/metrics")
        self.assertEqual(r_metrics.status_code, 200)
        self.assertAlmostEqual(r_metrics.json()["worker_fps"], 4.2)

    def test_frontend_has_zero_ml_or_cv_imports(self) -> None:
        frontend_dir = DEPLOYMENT_ROOT / "frontend"
        pkg_json = frontend_dir / "package.json"
        self.assertTrue(pkg_json.is_file(), "Expected React frontend package.json")
        pkg_text = pkg_json.read_text(encoding="utf-8").lower()
        forbidden_js = {"opencv", "onnxruntime", "@tensorflow", "tensorflow", "mediapipe"}
        found = {pkg for pkg in forbidden_js if pkg in pkg_text}
        self.assertEqual(found, set(), f"Forbidden ML/CV dependencies in frontend/package.json: {found}")
        py_files = list(frontend_dir.glob("*.py"))
        self.assertEqual(py_files, [], f"Unexpected Python files in thin React frontend: {py_files}")

    def test_bulk_triage_and_delete_clear(self) -> None:
        for idx in range(3):
            self.client.post(
                "/api/events",
                json={
                    "event_id": f"evt_bulk_{idx}",
                    "camera_id": "lathe_bay_01",
                    "track_id": f"Track_{idx}",
                    "violation_type": "missing_apron_coat",
                    "confidence": 0.85,
                    "duration_sec": 2.2,
                    "snapshot_filename": self.valid_snap.name,
                    "severity": "WARNING",
                },
            )

        r_bulk = self.client.post(
            "/api/events/bulk-triage",
            json={"event_ids": ["evt_bulk_0", "evt_bulk_1"], "status": "ACKNOWLEDGED"},
        )
        self.assertEqual(r_bulk.status_code, 200)
        self.assertEqual(r_bulk.json()["updated_count"], 2)

        r_del = self.client.post(
            "/api/events/delete",
            json={"event_ids": ["evt_bulk_0"]},
        )
        self.assertEqual(r_del.status_code, 200)
        self.assertEqual(r_del.json()["deleted_count"], 1)

        r_clear = self.client.post(
            "/api/events/delete",
            json={"clear_all": True},
        )
        self.assertEqual(r_clear.status_code, 200)
        self.assertEqual(r_clear.json()["deleted_count"], 2)
        self.assertEqual(self.client.get("/api/stats").json()["total_events"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
