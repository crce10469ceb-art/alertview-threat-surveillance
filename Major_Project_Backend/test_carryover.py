"""
Carryover & per-type forecast component tests (Stage-2 change).

Covers:
- carryover decay math
- weapon half-life (7d) > violence half-life (3d) -> longer elevation
- future-date carryover evaluated at target time
- face_match nowcast-only (24h), never a forecast percentage
- day floor -> at least Yellow
- human-confirmed Danger override still -> Red
- no alerts -> scores unchanged from pre-carryover behaviour
- IST day handling at 00:30 and 23:30
- API response shapes (forecast/detail/zones/model-info/settings)
"""
import os
import tempfile
import unittest
import unittest.mock
from datetime import datetime, timedelta
from math import exp
from pathlib import Path

TEST_DB = Path(tempfile.gettempdir()) / "carryover_api_test.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Alert, Zone
from app.db.session import Base
from app.prediction.model import FlatPriorModel
from app.prediction.scoring import ThreatScoringEngine
from app.main import app
from app import main as app_main
from app.db.session import SessionLocal, engine as app_engine
from app.prediction.timeutil import to_ist


def make_engine():
    eng = ThreatScoringEngine()
    return eng


def expected_carry(weight: float, age_days: float, half_life_days: float) -> float:
    return 1.0 - exp(-weight * (0.5 ** (age_days / half_life_days)))


class CarryoverMathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        eng = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(eng)
        cls.session = sessionmaker(bind=eng)()
        cls.session.add(Zone(id="T", name="T Zone", active=True))
        cls.session.commit()

    @classmethod
    def tearDownClass(cls):
        cls.session.close()

    def setUp(self):
        self.session.query(Alert).delete()
        zone = self.session.query(Zone).filter_by(id="T").one()
        zone.danger_override_active = False
        zone.tier = "Green"
        self.session.commit()
        self.engine = make_engine()

    def add_alert(self, alert_type="Weapon", severity="warning", age=None, ts=None,
                  human_confirmed=False, zone_id="T"):
        ts = ts or (datetime(2026, 11, 17, 12, 0) - timedelta(days=age)) if age is not None else ts
        self.session.add(Alert(
            camera_id="CAM-TEST", zone_id=zone_id, type=alert_type, severity=severity,
            confidence=80.0, timestamp=ts, human_confirmed=human_confirmed,
        ))
        self.session.commit()

    def test_carryover_decay_math(self):
        # Single warning weapon alert 2h old, weapon half-life 7d.
        self.add_alert(ts=datetime(2026, 11, 17, 10, 0))  # 2h before target
        target = datetime(2026, 11, 17, 12, 0)
        carry, counted = self.engine.compute_carryover(
            self.session, "T", "weapon", target, half_life_days=7.0)
        self.assertAlmostEqual(carry, expected_carry(0.7, 2 / 24, 7.0), places=6)
        self.assertEqual(len(counted), 1)
        self.assertEqual(counted[0]["severity"], "warning")
        self.assertAlmostEqual(counted[0]["age_hours"], 2.0, places=2)

    def test_weapon_half_life_longer_than_violence(self):
        # Same danger alert age for both types: weapon carryover decays slower.
        self.add_alert("Weapon", "danger", ts=datetime(2026, 11, 14, 12, 0))   # +3d old
        self.add_alert("Violence", "danger", ts=datetime(2026, 11, 14, 12, 0))
        target = datetime(2026, 11, 17, 12, 0)
        carry_w, _ = self.engine.compute_carryover(self.session, "T", "weapon", target)
        carry_v, _ = self.engine.compute_carryover(self.session, "T", "violence", target)
        self.assertAlmostEqual(carry_w, expected_carry(1.0, 3, 7.0), places=6)
        self.assertAlmostEqual(carry_v, expected_carry(1.0, 3, 3.0), places=6)
        self.assertGreater(carry_w, carry_v)

        # Elevation duration: days until carryover falls back to the no-alert
        # baseline component (0.5 on the flat prior) - weapon lasts longer than
        # violence, and face_match's effect is capped at exactly 24h.
        def elevated_days(half_life, weight=1.0):
            d = 0.0
            while expected_carry(weight, d, half_life) > 0.5:
                d += 0.05
            return d
        days_weapon = elevated_days(7.0)
        days_violence = elevated_days(3.0)
        days_face = 1.0  # 24h confirmed-match window, nowcast-only
        self.assertGreater(days_weapon, days_violence)
        self.assertGreater(days_violence, days_face)

    def test_future_date_carryover_uses_target_time(self):
        self.add_alert("Weapon", "danger", ts=datetime(2026, 11, 10, 12, 0))
        target = datetime(2026, 11, 14, 12, 0)  # 4 days later
        carry, _ = self.engine.compute_carryover(self.session, "T", "weapon", target)
        self.assertAlmostEqual(carry, expected_carry(1.0, 4, 7.0), places=6)
        # Full evaluation at the future target keeps weapon above the flat baseline
        zone = self.session.query(Zone).filter_by(id="T").one()
        res = self.engine.evaluate_zone(self.session, zone, target_time=target,
                                        weapon_model=FlatPriorModel("weapon"),
                                        violence_model=FlatPriorModel("violence"))
        self.assertAlmostEqual(res["carryover"]["weapon"]["carryover"],
                               round(expected_carry(1.0, 4, 7.0), 3), places=3)
        # carryover 0.49 < flat-prior temporal component 0.5 -> component stays at baseline
        self.assertEqual(res["components"]["weapon"]["level"], "Low")

    def test_face_match_nowcast_only_24h(self):
        self.add_alert("Face Match", "observe", ts=datetime(2026, 11, 17, 8, 0), human_confirmed=True)
        target = datetime(2026, 11, 17, 12, 0)
        zone = self.session.query(Zone).filter_by(id="T").one()
        res = self.engine.evaluate_zone(self.session, zone, target_time=target,
                                        weapon_model=FlatPriorModel("weapon"),
                                        violence_model=FlatPriorModel("violence"))
        face = next(s for s in res["signals"] if s["id"] == "face")
        self.assertEqual(face["level"], "Medium")
        self.assertEqual(face["confirmed_24h"], 1)
        # No carryover key on face signal: never a forecast percentage
        self.assertNotIn("carryover", face)
        self.assertNotIn("face", res["carryover"])
        # 25h later the effect is fully gone
        res2 = self.engine.evaluate_zone(self.session, zone, target_time=target + timedelta(hours=25),
                                         weapon_model=FlatPriorModel("weapon"),
                                         violence_model=FlatPriorModel("violence"))
        face2 = next(s for s in res2["signals"] if s["id"] == "face")
        self.assertEqual(face2["level"], "Low")

    def test_day_floor_gives_at_least_yellow(self):
        # Warning weapon alert earlier on the same IST day -> tier at least Yellow.
        self.add_alert("Weapon", "warning", ts=datetime(2026, 11, 17, 8, 0))
        target = datetime(2026, 11, 17, 12, 0)
        zone = self.session.query(Zone).filter_by(id="T").one()
        res = self.engine.evaluate_zone(self.session, zone, target_time=target,
                                        weapon_model=FlatPriorModel("weapon"),
                                        violence_model=FlatPriorModel("violence"))
        self.assertLess(res["threatScore"], 0.33)  # score alone would be Green
        self.assertIn(res["tier"], ("Yellow", "Red"))
        self.assertTrue(res["dayFloorActive"])

    def test_danger_override_still_gives_red(self):
        self.add_alert("Weapon", "danger", ts=datetime(2026, 11, 17, 11, 50), human_confirmed=True)
        target = datetime(2026, 11, 17, 12, 0)
        zone = self.session.query(Zone).filter_by(id="T").one()
        res = self.engine.evaluate_zone(self.session, zone, target_time=target,
                                        weapon_model=FlatPriorModel("weapon"),
                                        violence_model=FlatPriorModel("violence"))
        self.assertEqual(res["tier"], "Red")
        self.assertGreaterEqual(res["threatScore"], 0.66)

    def test_no_alerts_scores_unchanged(self):
        # With no alerts carryover must be exactly 0 and the score must equal the
        # pre-carryover formula: 0.6 * 0.5*(min(1,idxw/95w)+min(1,idxv/95v)) + 0.4*nowcast
        target = datetime(2026, 11, 17, 12, 0)
        zone = self.session.query(Zone).filter_by(id="T").one()
        res = self.engine.evaluate_zone(self.session, zone, target_time=target,
                                        weapon_model=FlatPriorModel("weapon"),
                                        violence_model=FlatPriorModel("violence"))
        self.assertEqual(res["carryover"]["weapon"]["carryover"], 0.0)
        self.assertEqual(res["carryover"]["violence"]["carryover"], 0.0)
        expected_forecast = 0.5 * min(1.0, 1.0 / 2.0) + 0.5 * min(1.0, 1.0 / 2.0)
        self.assertAlmostEqual(res["forecast"], expected_forecast, places=6)
        self.assertAlmostEqual(res["threatScore"], round(0.6 * expected_forecast, 2), places=2)
        self.assertEqual(res["tier"], "Green")
        self.assertFalse(res["dayFloorActive"])

    def test_ist_day_handling_midnight_edges(self):
        zone = self.session.query(Zone).filter_by(id="T").one()
        # Alert at 22:30 IST on Nov 17.
        self.add_alert("Weapon", "warning", ts=datetime(2026, 11, 17, 22, 30))
        # 23:30 same IST day: day floor active, carryover active.
        res_2330 = self.engine.evaluate_zone(self.session, zone, target_time=datetime(2026, 11, 17, 23, 30),
                                             weapon_model=FlatPriorModel("weapon"),
                                             violence_model=FlatPriorModel("violence"))
        self.assertTrue(res_2330["dayFloorActive"])
        self.assertGreater(res_2330["carryover"]["weapon"]["carryover"], 0.0)
        # 00:30 next IST day (Nov 18): floor must NOT apply to the new day,
        # but carryover still does (evidence spans midnight).
        res_0030 = self.engine.evaluate_zone(self.session, zone, target_time=datetime(2026, 11, 18, 0, 30),
                                             weapon_model=FlatPriorModel("weapon"),
                                             violence_model=FlatPriorModel("violence"))
        self.assertFalse(res_0030["dayFloorActive"])
        self.assertGreater(res_0030["carryover"]["weapon"]["carryover"], 0.0)

    def test_settings_backed_half_lives(self):
        eng = make_engine()
        # Simulate SystemSetting rows via get_settings path
        from app.db.models import SystemSetting
        self.session.add(SystemSetting(key="weapon_half_life_days", value="14"))
        self.session.add(SystemSetting(key="day_floor_enabled", value="false"))
        self.session.commit()
        eng.get_settings(self.session)
        self.assertEqual(eng.weapon_half_life_days, 14.0)
        self.assertFalse(eng.day_floor_enabled)
        self.session.query(SystemSetting).filter(
            SystemSetting.key.in_(["weapon_half_life_days", "day_floor_enabled"])).delete(synchronize_session=False)
        self.session.commit()


class CarryoverApiTests(unittest.TestCase):
    """API response shapes on the seeded app DB (Bandstand camera pattern)."""
    @classmethod
    def setUpClass(cls):
        # Keep the 60s prediction scheduler job from contending with test
        # transactions on the same SQLite file.
        cls._sched_patch = unittest.mock.patch.object(
            app_main.threat_engine, "execute_periodic_update", lambda db: None
        )
        cls._sched_patch.start()
        cls.client_context = TestClient(app)
        cls.client = cls.client_context.__enter__()
        db = SessionLocal()
        try:
            cls.zone = db.query(Zone).filter(Zone.zone_code == "MH-MUM-BANDSTAND-001").one()
        finally:
            db.close()

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)
        cls._sched_patch.stop()
        app_engine.dispose()
        if TEST_DB.exists():
            TEST_DB.unlink()

    def _clear_bandstand_alerts(self):
        db = SessionLocal()
        try:
            db.query(Alert).filter(Alert.zone_id == self.zone.id).delete()
            db.commit()
        finally:
            db.close()

    def _add_alert(self, alert_type, severity, age_hours, human_confirmed=False):
        db = SessionLocal()
        try:
            db.add(Alert(
                camera_id="CAM-BANDSTAND-TEST", zone_id=self.zone.id, type=alert_type,
                severity=severity, confidence=85.0, human_confirmed=human_confirmed,
                timestamp=datetime.utcnow() - timedelta(hours=age_hours),
            ))
            db.commit()
        finally:
            db.close()

    def test_forecast_and_detail_response_shapes(self):
        self._clear_bandstand_alerts()
        self._add_alert("Weapon", "danger", age_hours=2)
        db = SessionLocal()
        try:
            zone = db.query(Zone).filter(Zone.id == self.zone.id).one()
            zone.tier = "Green"
            db.commit()
        finally:
            db.close()

        from app.prediction.timeutil import now_ist
        now = now_ist()
        r_now = self.client.get(
            f"/predictions/zones/{self.zone.id}/forecast",
            params={"datetime": now.isoformat(), "window": 60},
        )
        self.assertEqual(r_now.status_code, 200)
        payload = r_now.json()
        for key in ("zoneId", "composite", "tier", "basis", "signals", "contributions",
                    "components", "carryover", "dayFloorActive", "note", "isFuture"):
            self.assertIn(key, payload)
        self.assertEqual(payload["basis"], "temporal_prior_plus_nowcast")
        self.assertIn("weapon", payload["carryover"])
        self.assertIn("violence", payload["carryover"])
        self.assertNotIn("face", payload["carryover"])
        self.assertGreater(payload["carryover"]["weapon"]["carryover"], 0.0)
        w_sig = next(s for s in payload["signals"] if s["id"] == "weapon")
        for key in ("carryover", "component", "idx95", "half_life_days", "carryover_alerts"):
            self.assertIn(key, w_sig)
        # Carryover explanation factor present
        self.assertTrue(any(f["feature"] == "carryover_weapon" for f in payload["contributions"]))

        # Future date: live nowcast excluded, note present, carryover still applied
        r_future = self.client.get(
            f"/predictions/zones/{self.zone.id}/forecast",
            params={"datetime": (now + timedelta(days=2)).isoformat(), "window": 60},
        )
        self.assertEqual(r_future.status_code, 200)
        fut = r_future.json()
        self.assertEqual(fut["basis"], "temporal_prior")
        self.assertEqual(fut["note"], "Live alerts are not included for future times.")
        self.assertTrue(fut["isFuture"])
        self.assertEqual(fut["nowcast"], 0.0)
        self.assertGreater(fut["carryover"]["weapon"]["carryover"], 0.0)
        self.assertEqual(fut["tier"], fut["tier"])  # tier consistent with its own composite
        tier_from_score = "Red" if fut["composite"] >= 0.66 else ("Yellow" if fut["composite"] >= 0.33 else "Green")
        self.assertEqual(fut["tier"], tier_from_score)

        # Detail endpoint carries per-type components + carryover
        r_detail = self.client.get(f"/predictions/zones/{self.zone.id}")
        self.assertEqual(r_detail.status_code, 200)
        detail = r_detail.json()
        self.assertIn("per_type_components", detail)
        self.assertIn("carryover", detail)
        self.assertIn("day_floor_active", detail)

        # Dashboard tier/score equal Explorer tier/score for the same moment
        r_zones = self.client.get("/predictions/zones")
        self.assertEqual(r_zones.status_code, 200)
        dash = next(z for z in r_zones.json() if z["id"] == self.zone.id)
        self.assertEqual(dash["tier"], payload["tier"])
        self.assertAlmostEqual(dash["score"], payload["composite"], places=2)

    def test_model_info_and_settings_shapes(self):
        r_info = self.client.get("/predictions/model/info")
        self.assertEqual(r_info.status_code, 200)
        info = r_info.json()
        self.assertIn("carryover_policy", info)
        self.assertIn("weapon", info["carryover_policy"]["half_life_days"])
        self.assertIn("CAM-BANDSTAND-TEST", info["disclosure"])
        self.assertIn("not statistically learned", info["disclosure"])

        r_settings = self.client.get("/settings")
        self.assertEqual(r_settings.status_code, 200)
        cfg = r_settings.json()
        for key in ("weapon_half_life_days", "violence_half_life_days",
                    "carryover_lookback_half_lives", "day_floor_enabled"):
            self.assertIn(key, cfg)
        self.assertEqual(cfg["weapon_half_life_days"], "7")
        self.assertEqual(cfg["violence_half_life_days"], "3")

        r_put = self.client.put("/settings", json={"weapon_half_life_days": "10"})
        self.assertEqual(r_put.status_code, 200)
        r_settings = self.client.get("/settings")
        self.assertEqual(r_settings.json()["weapon_half_life_days"], "10")
        self.client.put("/settings", json={"weapon_half_life_days": "7"})  # restore


if __name__ == "__main__":
    unittest.main()
