import unittest
from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Alert, PredictionRecord, Zone
from app.db.session import Base
from app.prediction.model import FlatPriorModel
from app.prediction.scoring import ThreatScoringEngine
from app.prediction.service import PredictionService
from app.prediction.timeutil import IST, to_ist


class ForecastFixTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.session = sessionmaker(bind=engine)()
        self.session.add_all([
            Zone(id="GOOD", name="Good", active=True),
            Zone(id="BAD", name="Bad", active=True),
        ])
        self.session.commit()
        self.service = PredictionService()
        self.service.weapon_model = FlatPriorModel("weapon")
        self.service.violence_model = FlatPriorModel("violence")

    def tearDown(self):
        self.session.close()

    def test_sqlite_prediction_datetimes_round_trip_as_ist(self):
        target = datetime(2026, 11, 17, 0, 30, tzinfo=IST)
        self.service.predict_for(self.session, "GOOD", target)
        self.session.commit()
        record = self.session.query(PredictionRecord).first()
        self.assertEqual(IST, record.target_start.tzinfo)
        self.assertEqual(IST, record.created_at.tzinfo)

    def test_overlap_filter_covers_window_straddling_midnight(self):
        created = to_ist(datetime.now(IST))
        self.session.add(PredictionRecord(
            zone_id="GOOD",
            created_at=created,
            target_start=datetime(2026, 11, 17, 23, 30, tzinfo=IST),
            target_end=datetime(2026, 11, 18, 0, 30, tzinfo=IST),
            type="composite",
            probability=0.2,
            level="Low",
            model_version="test",
            is_forecast=True,
        ))
        self.session.commit()
        self.assertTrue(self.service.prediction_covers(
            self.session,
            "GOOD",
            datetime(2026, 11, 17, 23, 45, tzinfo=IST),
            datetime(2026, 11, 18, 0, 15, tzinfo=IST),
        ))

    def test_absolute_levels_are_deterministic(self):
        engine = ThreatScoringEngine()
        self.assertEqual("Medium", engine.level_for_type(1.20, "weapon", "has_signal"))
        self.assertEqual("Medium", engine.level_for_type(1.20, "weapon", "has_signal"))
        self.assertEqual("High", engine.level_for_type(1.60, "violence", "has_signal"))
        self.assertEqual("Low", engine.level_for_type(1.60, "weapon", "pilot_no_signal"))

    def test_face_match_levels_use_confirmed_matches_only(self):
        engine = ThreatScoringEngine()
        ref = datetime(2026, 11, 17, 12, 0, tzinfo=IST)
        self.assertEqual("Low", engine.compute_face_match_level(self.session, "GOOD", ref)[0])
        for _ in range(1):
            self.session.add(Alert(
                camera_id="CAM-TEST",
                zone_id="GOOD",
                type="Face Match",
                severity="observe",
                confidence=80,
                human_confirmed=True,
                timestamp=ref.replace(tzinfo=None),
            ))
            self.session.commit()
        self.assertEqual("Medium", engine.compute_face_match_level(self.session, "GOOD", ref)[0])
        self.session.add(Alert(
            camera_id="CAM-TEST",
            zone_id="GOOD",
            type="Face Match",
            severity="observe",
            confidence=80,
            human_confirmed=True,
            timestamp=ref.replace(tzinfo=None),
        ))
        self.session.commit()
        self.assertEqual("High", engine.compute_face_match_level(self.session, "GOOD", ref)[0])

    def test_one_bad_zone_does_not_abort_cycle(self):
        original = self.service.persist_zone_prediction

        def persist(db, zone, **kwargs):
            if zone.id == "BAD":
                raise RuntimeError("test zone failure")
            return original(db, zone, **kwargs)

        self.service.persist_zone_prediction = persist
        result = self.service.run_cycle(self.session)
        self.assertEqual(2, result["processed_zones"])
        self.assertEqual(3, self.session.query(PredictionRecord).filter_by(zone_id="GOOD").count())
        self.assertEqual(0, self.session.query(PredictionRecord).filter_by(zone_id="BAD").count())


if __name__ == "__main__":
    unittest.main()
