from datetime import timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Alert, Camera, Zone
from app.db.session import Base
from app.prediction.scoring import ThreatScoringEngine
from app.prediction.timeutil import IST, now_ist, to_ist


def make_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_alert_timestamp_serialization_is_ist_aware():
    value = to_ist(now_ist().replace(tzinfo=None)).isoformat()
    assert value.endswith("+05:30")


def test_camera_mapping_has_no_orphans():
    db = make_session()
    db.add(Zone(id="MH-MUM-Z01-MARIN-004", zone_code="MH-MUM-Z01-MARIN-004", name="Marine", active=True))
    db.add(Camera(id="CAM-BANDSTAND-TEST", name="Test", zone_id="MH-MUM-Z01-MARIN-004"))
    db.commit()
    assert all(camera.zone is not None and camera.zone.active for camera in db.query(Camera).all())
    db.close()


def test_nowcast_counts_ten_minute_alert_and_ignores_forty_minute_alert():
    db = make_session()
    engine = ThreatScoringEngine()
    reference = now_ist()
    recent = Alert(id=1, camera_id="CAM-1", zone_id="ZONE", type="Violence", severity="warning",
                   confidence=88, timestamp=(reference - timedelta(minutes=10)).replace(tzinfo=None))
    old = Alert(id=2, camera_id="CAM-1", zone_id="ZONE", type="Violence", severity="warning",
                confidence=88, timestamp=(reference - timedelta(minutes=40)).replace(tzinfo=None))
    db.add_all([recent, old])
    db.commit()
    score, counted, _ = engine.compute_nowcast([recent, old], reference)
    assert score > 0
    assert [item["id"] for item in counted] == [1]
    db.close()
