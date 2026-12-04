"""
Regression tests for the Phase-2 audit fixes.

One test per fixed bug:
1. Hysteresis downgrade advances per 60 s cycle, not per read (GET).
2. SQLite uses WAL + busy_timeout (no 'database is locked' writes).
3. Explanation uses the real temporal index unless the model is a flat prior.
4. Review gate promotes a watchlist subject only on explicit confirm_as_suspect.
5. /zones counts alerts in a 2-hour IST window (not UTC).
6. /predictions/model/info reports mode from the loaded artifact.
7. requirements.txt declares mediapipe and joblib.
8. Camera-event timestamps without an offset are read as IST.
9. No datetime.utcnow() left in API routes, models or the orchestrator.
10. Composite level uses configured tier thresholds.
11. /all-clear writes an AuditLog entry.
12. NEW_ALERT WebSocket payload carries raw_signals.
"""
import asyncio
import os
import tempfile
import types
from datetime import datetime, timedelta
from pathlib import Path

# Keep standalone runs off the live database; the app engine is already bound when
# the rest of the suite imports first, and this only changes newly created engines.
os.environ.setdefault(
    "DATABASE_URL", f"sqlite:///{Path(tempfile.gettempdir(), 'audit_fixes_test.db').as_posix()}"
)

import pytest
from fastapi import BackgroundTasks
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Alert, AuditLog, Camera, CameraEvent, Watchlist, Zone
from app.db.session import Base, engine as app_engine
from app.prediction.explain import build_explanation, _is_flat_prior
from app.prediction.model import FlatPriorModel
from app.prediction.scoring import ThreatScoringEngine, scoring_engine
from app.prediction.service import prediction_service
from app.prediction.timeutil import now_ist
from app.schemas.alerts import AlertReviewRequest
from app.schemas.cameras import CameraEventCreate

BACKEND_DIR = Path(__file__).resolve().parent


def memory_session():
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng)()


def naive_now_minus(**kwargs):
    return (now_ist() - timedelta(**kwargs)).replace(tzinfo=None)


# 1. Hysteresis ---------------------------------------------------------------
def test_hysteresis_downgrade_requires_real_cycles():
    engine = ThreatScoringEngine()
    engine.red_threshold = 0.66
    engine.yellow_threshold = 0.33
    t0 = now_ist()

    # Red -> below margin: first read arms the counter but keeps Red.
    assert engine.apply_hysteresis("Z", "Red", "Green", 0.10, t0) == "Red"
    # Repeated reads within the same 60 s cycle must NOT advance the counter.
    for _ in range(5):
        assert engine.apply_hysteresis("Z", "Red", "Green", 0.10, t0) == "Red"
    # Next cycle confirms the downgrade.
    assert engine.apply_hysteresis("Z", "Red", "Green", 0.10, t0 + timedelta(seconds=61)) == "Green"


# 2. SQLite locking -----------------------------------------------------------
def test_sqlite_wal_and_busy_timeout():
    with app_engine.connect() as conn:
        journal_mode = conn.exec_driver_sql("PRAGMA journal_mode").scalar()
        busy_timeout = conn.exec_driver_sql("PRAGMA busy_timeout").scalar()
    assert str(journal_mode).lower() == "wal"
    assert int(busy_timeout) == 30000


# 3. Explanation --------------------------------------------------------------
def _evaluation(model_version, data_basis="chicago_temporal_non_geographic"):
    return {
        "nowcast": 0.0,
        "forecast": 0.5,
        "dataBasis": data_basis,
        "modelVersion": model_version,
        "countedAlerts": [],
        "hasConfirmedDangerOverride": False,
        "signals": [
            {"id": "weapon", "value": 60, "level": "High", "final_index": 4.47,
             "multiplier": 2.0, "idx95": 2.24, "component": 0.9, "carryover": 0.6},
            {"id": "violence", "value": 40, "level": "Medium", "final_index": 2.33,
             "multiplier": 1.0, "idx95": 2.0, "component": 0.6, "carryover": 0.5},
        ],
        "carryover": {},
    }


def test_explanation_uses_real_index_for_trained_model():
    result = _evaluation("v1.0-weapon-xgb|v1.0-violence-fallback")
    assert _is_flat_prior(result) is False
    expl = build_explanation(result, datetime(2026, 11, 18, 19, 0))
    assert "weapon index 4.5x" in expl["summary"]
    assert "no historical time pattern" not in expl["summary"]


def test_explanation_keeps_flat_text_for_flat_prior():
    result = _evaluation("v1.0-flat-prior|v1.0-flat-prior")
    assert _is_flat_prior(result) is True
    expl = build_explanation(result, datetime(2026, 11, 18, 19, 0))
    assert "no historical time pattern available yet" in expl["summary"]


# 4. Review gate --------------------------------------------------------------
def test_review_gate_requires_explicit_confirm_as_suspect():
    from app.routes.alerts import review_alert

    db = memory_session()
    db.add(Zone(id="Z", name="Zone Z", active=True))
    db.add(Watchlist(person_id="P0001", name="Subject", status="review", notes=""))
    db.add(Alert(id=1, camera_id="CAM-T", zone_id="Z", type="Face Match",
                 severity="caution", confidence=78.0,
                 raw_signals={"faces": [{"match_id": "P0001", "confidence": 0.78}]}))
    db.commit()

    asyncio.run(review_alert(
        1, AlertReviewRequest(confirmed=True, confirm_as_suspect=False), BackgroundTasks(), db))
    item = db.query(Watchlist).filter_by(person_id="P0001").one()
    assert item.status == "review", "confirming a Face Match alert must not promote the subject"

    asyncio.run(review_alert(
        1, AlertReviewRequest(confirmed=True, confirm_as_suspect=True), BackgroundTasks(), db))
    item = db.query(Watchlist).filter_by(person_id="P0001").one()
    assert item.status == "active"
    assert "Confirmed suspect" in item.notes


# 5. /zones IST window --------------------------------------------------------
def test_zones_alert_count_uses_ist_two_hour_window():
    from app.routes.zones import list_zones

    db = memory_session()
    db.add(Zone(id="Z", name="Zone Z", active=True, tier="Green", score=0.1))
    db.add(Alert(camera_id="CAM-T", zone_id="Z", type="Weapon", severity="caution",
                 confidence=70.0, timestamp=naive_now_minus(hours=3)))
    db.add(Alert(camera_id="CAM-T", zone_id="Z", type="Weapon", severity="caution",
                 confidence=70.0, timestamp=naive_now_minus(hours=1)))
    db.commit()

    zone_item = next(z for z in list_zones(db) if z.id == "Z")
    assert zone_item.alerts == 1, "a 3-hour-old alert must fall outside the 2-hour window"


# 6. model/info mode ----------------------------------------------------------
def test_model_info_mode_reflects_loaded_artifact():
    from app.routes.predictions import get_model_info

    db = memory_session()
    original_w, original_v = prediction_service.weapon_model, prediction_service.violence_model
    try:
        prediction_service.weapon_model = FlatPriorModel("weapon")
        prediction_service.violence_model = FlatPriorModel("violence")
        assert get_model_info(db)["mode"] == "baseline"

        prediction_service.weapon_model = types.SimpleNamespace(
            version="v1.0-weapon-xgb", data_basis="chicago_temporal_non_geographic",
            metrics={}, to_dict=lambda: {})
        prediction_service.violence_model = types.SimpleNamespace(
            version="v1.0-violence-fallback", data_basis="chicago_temporal_non_geographic",
            metrics={}, to_dict=lambda: {})
        assert get_model_info(db)["mode"] == "ml"
    finally:
        prediction_service.weapon_model = original_w
        prediction_service.violence_model = original_v


# 7. requirements -------------------------------------------------------------
def test_requirements_declares_detector_dependencies():
    text = (BACKEND_DIR / "requirements.txt").read_text(encoding="utf-8")
    assert "mediapipe" in text
    assert "joblib" in text


# 8. camera-event IST ---------------------------------------------------------
def test_camera_event_timestamp_without_offset_is_ist():
    from app.routes.stream import ingest_camera_event

    db = memory_session()
    db.add(Zone(id="Z", name="Zone Z", active=True))
    db.add(Camera(id="CAM-T", name="Test", zone_id="Z", is_active=True))
    db.commit()

    payload = CameraEventCreate(event_id="evt-1", camera_id="CAM-T",
                                timestamp="2026-11-18T10:00:00")
    asyncio.run(ingest_camera_event(payload, db))

    event = db.query(CameraEvent).filter_by(event_id="evt-1").one()
    assert event.event_timestamp == datetime(2026, 11, 18, 10, 0, 0)


# 9. No utcnow in routes/models/orchestrator ----------------------------------
def test_no_utcnow_in_api_surface():
    offenders = []
    paths = list((BACKEND_DIR / "app" / "routes").glob("*.py"))
    paths += [BACKEND_DIR / "app" / "db" / "models.py",
              BACKEND_DIR / "app" / "orchestrator.py",
              BACKEND_DIR / "app" / "telegram_bot.py"]
    for path in paths:
        text = path.read_text(encoding="utf-8")
        if "datetime.utcnow" in text or "datetime.now()" in text:
            offenders.append(path.name)
    assert not offenders, f"UTC timestamps still used in: {offenders}"


# 10. Composite level --------------------------------------------------------
def test_composite_level_uses_configured_thresholds():
    original_red, original_yellow = scoring_engine.red_threshold, scoring_engine.yellow_threshold
    try:
        scoring_engine.red_threshold = 0.90
        scoring_engine.yellow_threshold = 0.50
        assert prediction_service._composite_level(0.70) == "Medium"
        assert prediction_service._composite_level(0.95) == "High"
        assert prediction_service._composite_level(0.20) == "Low"
    finally:
        scoring_engine.red_threshold = original_red
        scoring_engine.yellow_threshold = original_yellow


# 11. All-clear audit --------------------------------------------------------
def test_all_clear_writes_audit_log():
    from app.routes.predictions import clear_zone_danger_override

    db = memory_session()
    db.add(Zone(id="Z", name="Zone Z", active=True, danger_override_active=True))
    db.commit()

    clear_zone_danger_override("Z", None, db)

    zone = db.query(Zone).filter_by(id="Z").one()
    assert zone.danger_override_active is False
    entry = db.query(AuditLog).filter_by(action="ZONE_ALL_CLEAR").first()
    assert entry is not None and entry.details["zone_id"] == "Z"


# 12. NEW_ALERT raw_signals --------------------------------------------------
def test_new_alert_broadcast_carries_raw_signals(monkeypatch):
    from app.routes import stream as stream_module

    captured = {}

    class StubManager:
        async def broadcast_json(self, payload):
            captured.update(payload)

    monkeypatch.setattr(stream_module, "ws_manager", StubManager())

    alert = Alert(id=7, camera_id="CAM-T", zone_id="Z", type="Weapon",
                  severity="danger", confidence=91.0,
                  raw_signals={"faces": [{"match_id": "P0001"}], "behavior": {"label": "fight"}})
    alert.timestamp = now_ist().replace(tzinfo=None)

    asyncio.run(stream_module._broadcast_alert(alert))

    assert captured["event"] == "NEW_ALERT"
    assert captured["data"]["raw_signals"]["faces"][0]["match_id"] == "P0001"
    assert captured["data"]["timestamp"].endswith("+05:30")
