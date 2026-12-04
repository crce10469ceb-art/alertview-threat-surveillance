import unittest
from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Alert, HistoricalIncident, PredictionRecord, Zone, ZoneThreatHistory
from app.db.session import Base
from app.prediction.model import FlatPriorModel
from app.prediction.scoring import ThreatScoringEngine
from app.prediction.service import PredictionService
from app.routes.predictions import require_retraining_admin
from app.prediction import retrain
from fastapi import HTTPException


class PredictionStage2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        cls.session = sessionmaker(bind=engine)()
        cls.session.add(Zone(id="TEST", name="Test Zone", active=True))
        cls.session.commit()

    @classmethod
    def tearDownClass(cls):
        cls.session.close()

    def setUp(self):
        self.session.query(Alert).delete()
        self.session.query(HistoricalIncident).delete()
        self.session.query(PredictionRecord).delete()
        self.session.query(ZoneThreatHistory).delete()
        zone = self.session.query(Zone).filter_by(id="TEST").one()
        zone.danger_override_active = False
        zone.danger_override_started_at = None
        self.session.commit()
        self.engine = ThreatScoringEngine()

    def _add_alert(self, alert_type="Weapon", severity="warning"):
        self.session.add(
            Alert(
                camera_id="CAM-TEST",
                zone_id="TEST",
                type=alert_type,
                severity=severity,
                confidence=80,
                timestamp=datetime(2026, 11, 17, 0, 0),
            )
        )
        self.session.commit()

    def test_scoring_signals_exclude_abandoned_objects(self):
        result = self.engine.evaluate_zone(
            self.session,
            self.session.query(Zone).filter_by(id="TEST").one(),
            target_time=datetime(2026, 11, 17, 0, 30),
            weapon_model=FlatPriorModel("weapon"),
            violence_model=FlatPriorModel("violence"),
        )
        self.assertEqual(
            {"weapon", "violence", "face"},
            {signal["id"] for signal in result["signals"]},
        )

    def test_adaptation_is_neutral_until_ten_qualifying_alerts(self):
        for _ in range(9):
            self._add_alert()
        self.assertEqual(
            1.0,
            self.engine.compute_live_adaptation_multiplier(
                self.session,
                "TEST",
                "weapon",
                datetime(2026, 11, 17, 0, 30),
                expected_30d=0,
            ),
        )

    def test_adaptation_uses_required_formula_at_ten_alerts(self):
        for _ in range(10):
            self._add_alert()
        multiplier = self.engine.compute_live_adaptation_multiplier(
            self.session,
            "TEST",
            "weapon",
            datetime(2026, 11, 17, 0, 30),
            expected_30d=5,
        )
        self.assertEqual(1.5, multiplier)

    def test_active_danger_override_keeps_zone_red(self):
        zone = self.session.query(Zone).filter_by(id="TEST").one()
        zone.danger_override_active = True
        self.session.commit()
        result = self.engine.evaluate_zone(
            self.session,
            zone,
            target_time=datetime(2026, 11, 17, 0, 30),
            weapon_model=FlatPriorModel("weapon"),
            violence_model=FlatPriorModel("violence"),
        )
        self.assertTrue(result["hasConfirmedDangerOverride"])
        self.assertEqual("Red", result["tier"])

    def test_retraining_rejects_overlapping_job(self):
        self.assertTrue(retrain._retraining_lock.acquire(blocking=False))
        try:
            self.assertEqual({"status": "already_running"}, retrain.run_retraining_job())
        finally:
            retrain._retraining_lock.release()

    def test_retraining_requires_configured_admin_token(self):
        with self.assertRaises(HTTPException) as context:
            require_retraining_admin(None)
        self.assertEqual(503, context.exception.status_code)

    def test_prediction_cycle_persists_prediction_and_history(self):
        service = PredictionService()
        service.weapon_model = FlatPriorModel("weapon")
        service.violence_model = FlatPriorModel("violence")
        result = service.run_cycle(self.session)
        self.assertEqual(1, result["processed_zones"])
        self.assertEqual(3, self.session.query(PredictionRecord).count())
        self.assertEqual(1, self.session.query(ZoneThreatHistory).count())


if __name__ == "__main__":
    unittest.main()
