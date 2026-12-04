import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

TEST_DB = Path(tempfile.gettempdir()) / "smart_luggage_bandstand_test.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"

from fastapi.testclient import TestClient

from app.db.models import Alert, Camera, CameraEvent, PredictionRecord, Zone, ZoneThreatHistory
from app.db.session import SessionLocal, engine
from app.main import app
from app.prediction.service import prediction_service
from app.prediction.timeutil import now_ist
from app.utils.notifier import ws_manager
from app.models.weapon import WeaponDetector


class BandstandCameraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_context = TestClient(app)
        cls.client = cls.client_context.__enter__()
        db = SessionLocal()
        try:
            cls.zone = db.query(Zone).filter(Zone.zone_code == "MH-MUM-BANDSTAND-001").one()
            cls.camera = db.query(Camera).filter(Camera.id == "CAM-BANDSTAND-TEST").one()
            # The legacy zone id "C" is deactivated by the zone migration when the
            # database is seeded more than once (e.g. another module's TestClient
            # seeds first), so pick any other active zone instead of hard-coding it.
            other_zone = db.query(Zone).filter(
                Zone.active == True, Zone.id != cls.zone.id
            ).order_by(Zone.id).first()
            cls.other_zone_id = other_zone.id
        finally:
            db.close()

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)
        engine.dispose()
        if TEST_DB.exists():
            TEST_DB.unlink()

    def event(self, event_id, **overrides):
        payload = {
            "event_id": event_id,
            "camera_id": self.camera.id,
            "weapons": [{"class": "knife", "confidence": 0.9}],
            "behavior": {"label": "Violence", "confidence": 0.9},
            "faces": [],
            "ipeto": True,
        }
        payload.update(overrides)
        return payload

    def test_bandstand_mapping_and_event_prediction_scope(self):
        db = SessionLocal()
        try:
            other_predictions_before = db.query(PredictionRecord).filter_by(
                zone_id=self.other_zone_id
            ).count()
        finally:
            db.close()

        response = self.client.post("/stream/camera-event", json=self.event("bandstand-scope"))
        self.assertEqual(response.status_code, 200)
        db = SessionLocal()
        try:
            self.assertEqual(response.json()["zone_id"], self.zone.id)
            self.assertEqual(db.query(CameraEvent).filter_by(event_id="bandstand-scope").one().zone_id, self.zone.id)
            self.assertGreaterEqual(db.query(Alert).filter_by(zone_id=self.zone.id).count(), 1)
            self.assertGreaterEqual(db.query(PredictionRecord).filter_by(zone_id=self.zone.id).count(), 1)
            self.assertGreaterEqual(db.query(ZoneThreatHistory).filter_by(zone_id=self.zone.id).count(), 1)
            self.assertEqual(
                db.query(PredictionRecord).filter_by(zone_id=self.other_zone_id).count(),
                other_predictions_before,
            )
        finally:
            db.close()

    def test_invalid_and_missing_camera_mapping_rejected(self):
        invalid = self.client.post("/stream/camera-event", json=self.event("bad-camera", camera_id="does-not-exist"))
        self.assertEqual(invalid.status_code, 400)
        missing = self.client.post("/stream/camera-event", json={"event_id": "missing-camera"})
        self.assertEqual(missing.status_code, 422)
        invalid_registration = self.client.post("/cameras", json={
            "id": "CAM-INVALID-ZONE", "name": "Invalid", "zone_id": "missing-zone"
        })
        self.assertEqual(invalid_registration.status_code, 400)

    def test_duplicate_and_stop_restart_behavior(self):
        first = self.client.post("/stream/camera-event", json=self.event("bandstand-duplicate"))
        self.assertEqual(first.status_code, 200)
        duplicate = self.client.post("/stream/camera-event", json=self.event("bandstand-duplicate"))
        self.assertEqual(duplicate.status_code, 409)
        stopped = self.client.patch(f"/cameras/{self.camera.id}/active?is_active=false")
        self.assertEqual(stopped.status_code, 200)
        blocked = self.client.post("/stream/camera-event", json=self.event("bandstand-stopped"))
        self.assertEqual(blocked.status_code, 409)
        restarted = self.client.patch(f"/cameras/{self.camera.id}/active?is_active=true")
        self.assertEqual(restarted.status_code, 200)
        accepted = self.client.post("/stream/camera-event", json=self.event("bandstand-restarted"))
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.json()["zone_id"], self.zone.id)
        db = SessionLocal()
        try:
            self.assertEqual(db.query(Camera).filter_by(id=self.camera.id).one().zone_id, self.zone.id)
        finally:
            db.close()

    def test_mapping_survives_new_database_session(self):
        db = SessionLocal()
        try:
            camera = db.query(Camera).filter_by(id=self.camera.id).one()
            zone = db.query(Zone).filter_by(id=camera.zone_id).one()
            self.assertEqual(zone.zone_code, "MH-MUM-BANDSTAND-001")
        finally:
            db.close()

    def test_bandstand_appears_in_prediction_zones_and_matches_explorer(self):
        zones_response = self.client.get("/predictions/zones")
        self.assertEqual(zones_response.status_code, 200)
        dashboard = next(item for item in zones_response.json() if item["id"] == self.zone.id)
        forecast_response = self.client.get(
            f"/predictions/zones/{self.zone.id}/forecast",
            params={"datetime": now_ist().isoformat(), "window": 60},
        )
        self.assertEqual(forecast_response.status_code, 200)
        explorer = forecast_response.json()
        self.assertEqual(dashboard["tier"], explorer["tier"])
        self.assertAlmostEqual(dashboard["score"], explorer["composite"], places=2)

    def test_broadcast_and_scheduler_keep_zone_scopes(self):
        with patch.object(ws_manager, "broadcast_json", new_callable=AsyncMock) as broadcast:
            response = self.client.post("/stream/camera-event", json=self.event("bandstand-broadcast"))
            self.assertEqual(response.status_code, 200)
            prediction_messages = [
                call.args[0] for call in broadcast.await_args_list
                if call.args and call.args[0].get("event") == "BANDSTAND_PREDICTION_UPDATED"
            ]
            self.assertEqual(len(prediction_messages), 1)
            self.assertEqual(prediction_messages[0]["data"]["zone_id"], self.zone.id)

        db = SessionLocal()
        try:
            before_other = db.query(PredictionRecord).filter_by(zone_id=self.other_zone_id).count()
            before_bandstand = db.query(PredictionRecord).filter_by(zone_id=self.zone.id).count()
            result = prediction_service.run_cycle(db)
            self.assertGreater(result["processed_zones"], 1)
            self.assertGreater(db.query(PredictionRecord).filter_by(zone_id=self.other_zone_id).count(), before_other)
            self.assertGreater(db.query(PredictionRecord).filter_by(zone_id=self.zone.id).count(), before_bandstand)
            alert = db.query(Alert).filter(Alert.zone_id == self.zone.id).order_by(Alert.id.desc()).first()
            self.assertFalse(alert.human_confirmed)
        finally:
            db.close()

    def test_weapon_detector_rejects_full_height_edge_false_positive(self):
        self.assertTrue(
            WeaponDetector._is_implausible_box(
                [0, 0, 120, 478],
                frame_width=640,
                frame_height=480,
            )
        )


if __name__ == "__main__":
    unittest.main()
