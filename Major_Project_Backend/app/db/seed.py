import logging
import csv
import uuid
from pathlib import Path
from datetime import datetime, timedelta
from app.config import settings
from app.db.session import SessionLocal
from app.db.models import (
    Zone, Camera, Alert, Watchlist, ZoneThreatHistory, Event, Feedback, Broadcast, AuditLog, SystemSetting
)

logger = logging.getLogger("app.db.seed")
BANDSTAND_ZONE_CODE = "MH-MUM-BANDSTAND-001"
BANDSTAND_CAMERA_ID = "CAM-BANDSTAND-TEST"

def ensure_bandstand_configuration(db):
    """Create the independent Bandstand zone and its idempotent test-camera mapping."""
    zone = db.query(Zone).filter(Zone.zone_code == BANDSTAND_ZONE_CODE).first()
    if not zone:
        zone = Zone(
            id=f"Z-{uuid.uuid4().hex[:12].upper()}",
            zone_code=BANDSTAND_ZONE_CODE,
            name="Bandstand",
            display_name="Bandstand Promenade",
            description="Independent live camera test zone",
            state_code="MH",
            city="Mumbai",
            locality="Bandra West",
            landmark="Bandstand Promenade",
            zone_type="promenade_beach",
            police_zone="TO_VERIFY",
            division="TO_VERIFY",
            police_station="TO_VERIFY",
            active=True,
            tier="Green",
            score=0.15,
            base_risk=0.10,
        )
        db.add(zone)
        db.flush()

    camera = db.query(Camera).filter(Camera.id == BANDSTAND_CAMERA_ID).first()
    if not camera:
        db.add(Camera(
            id=BANDSTAND_CAMERA_ID,
            name="Bandstand Live Test Camera",
            zone_id=zone.id,
            rtsp_url=None,
            is_active=True,
        ))
    elif camera.zone_id != zone.id:
        camera.zone_id = zone.id
        camera.is_active = True
    for field, value in {
        "state_code": "MH",
        "city": "Mumbai",
        "zone_type": "promenade_beach",
        "police_zone": "TO_VERIFY",
        "division": "TO_VERIFY",
        "police_station": "TO_VERIFY",
        "locality": "Bandstand",
        "landmark": "Bandstand Promenade",
        "lat": 19.0522,
        "lon": 72.8194,
    }.items():
        if getattr(zone, field) is None:
            setattr(zone, field, value)
    zone.active = True

def reconcile_legacy_zone_mappings(db):
    """Move legacy A-I alert/camera references to seeded zone IDs."""
    legacy_zones = db.query(Zone).all()
    by_code = {z.zone_code: z for z in legacy_zones if z.zone_code}
    old_to_new = {}
    for zone in legacy_zones:
        if zone.id not in {"A", "B", "C", "D", "E", "F", "G", "H", "I"} or not zone.zone_code:
            continue
        canonical = db.query(Zone).filter(Zone.id == zone.zone_code).first()
        if not canonical:
            code = zone.zone_code
            zone.zone_code = None
            db.flush()
            canonical = Zone(
                id=code,
                zone_code=code,
                state_code=zone.state_code,
                city=zone.city,
                police_zone=zone.police_zone,
                division=zone.division,
                police_station=zone.police_station,
                locality=zone.locality,
                landmark=zone.landmark,
                zone_type=zone.zone_type,
                display_name=zone.display_name,
                lat=zone.lat,
                lon=zone.lon,
                active=True,
                name=zone.name,
                description=zone.description,
                tier=zone.tier,
                score=zone.score,
                base_risk=zone.base_risk,
            )
            db.add(canonical)
            db.flush()
            by_code[code] = canonical
        old_to_new[zone.id] = canonical.id

    for camera in db.query(Camera).all():
        if camera.zone_id in old_to_new:
            camera.zone_id = old_to_new[camera.zone_id]
    for alert in db.query(Alert).all():
        if alert.zone_id in old_to_new:
            alert.zone_id = old_to_new[alert.zone_id]
    for old_id in ("A", "B", "C", "D", "E", "F", "G", "H", "I"):
        old_zone = db.query(Zone).filter(Zone.id == old_id).first()
        if old_zone:
            old_zone.active = False

def seed_indian_zones(db):
    """Seed or update 10 demo Mumbai zones from data/zones_seed.csv."""
    seed_csv = settings.DATA_DIR / "zones_seed.csv"
    if not seed_csv.exists():
        logger.warning(f"zones_seed.csv not found at {seed_csv}")
        return

    with open(seed_csv, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            z_code = row["zone_code"]
            existing = db.query(Zone).filter((Zone.zone_code == z_code) | (Zone.id == z_code)).first()
            if not existing:
                new_zone = Zone(
                    id=z_code,
                    zone_code=z_code,
                    name=row["landmark"] or row["display_name"],
                    display_name=row["display_name"],
                    state_code=row.get("state_code", "MH"),
                    city=row.get("city", "Mumbai"),
                    police_zone=row.get("police_zone", "TO_VERIFY"),
                    division=row.get("division", "TO_VERIFY"),
                    police_station=row.get("police_station", "TO_VERIFY"),
                    locality=row.get("locality"),
                    landmark=row.get("landmark"),
                    zone_type=row.get("zone_type", "railway_station"),
                    lat=float(row["lat"]) if row.get("lat") else None,
                    lon=float(row["lon"]) if row.get("lon") else None,
                    active=str(row.get("active", "True")).lower() in ("true", "1", "yes"),
                    tier="Green",
                    score=0.20,
                    base_risk=0.15,
                )
                db.add(new_zone)
            else:
                existing.zone_code = z_code
                existing.state_code = row.get("state_code", "MH")
                existing.city = row.get("city", "Mumbai")
                existing.police_zone = row.get("police_zone", "TO_VERIFY")
                existing.division = row.get("division", "TO_VERIFY")
                existing.police_station = row.get("police_station", "TO_VERIFY")
                existing.locality = row.get("locality")
                existing.landmark = row.get("landmark")
                existing.zone_type = row.get("zone_type", "railway_station")
                existing.display_name = row["display_name"]
                if row.get("lat"):
                    existing.lat = float(row["lat"])
                if row.get("lon"):
                    existing.lon = float(row["lon"])
                existing.active = str(row.get("active", "True")).lower() in ("true", "1", "yes")

    # Ensure legacy demo zones have proper defaults
    legacy_map = {
        "A": ("MH-MUM-Z10-ANDHE-002", "Andheri West Metro Exit", "metro_station"),
        "B": ("MH-MUM-Z09-LINKR-003", "Linking Road North Concourse", "market"),
        "C": ("MH-MUM-Z05-KURLA-002", "Kurla Intercity Bus Terminal", "bus_terminal"),
        "D": ("MH-MUM-Z01-CSMT-002", "CSMT Rail Platform 01", "railway_station"),
        "E": ("MH-MUM-Z01-CHURC-003", "Churchgate East Gate", "railway_station"),
        "F": ("MH-MUM-Z01-CRAWF-004", "Crawford Market Retail Walk", "market"),
        "G": ("MH-MUM-Z09-BANDR-002", "Bandra Station Platform 02", "railway_station"),
        "H": ("MH-MUM-Z01-MARIN-005", "Marine Drive South Entrance", "promenade_beach"),
        "I": ("MH-MUM-Z04-DADAR-002", "Dadar Central Parking Deck", "railway_station"),
    }
    for lid, (code, disp, ztype) in legacy_map.items():
        lz = db.query(Zone).filter(Zone.id == lid).first()
        if lz:
            if not lz.zone_code:
                lz.zone_code = code
            lz.state_code = "MH"
            lz.city = "Mumbai"
            lz.police_zone = "TO_VERIFY"
            lz.division = "TO_VERIFY"
            lz.police_station = "TO_VERIFY"
            lz.zone_type = ztype
            if not lz.display_name:
                lz.display_name = f"{disp} — TO_VERIFY PS (Zone TO_VERIFY)"
            lz.active = True

    ensure_bandstand_configuration(db)
    reconcile_legacy_zone_mappings(db)
    db.commit()

def seed_database():
    db = SessionLocal()
    try:
        # Check if already seeded
        if db.query(Zone).first() is not None:
            seed_indian_zones(db)
            return

        logger.info("Seeding initial database records...")

        # 1. Zones
        initial_zones = [
            Zone(id="A", name="Metro Exit", description="Main subway exit turnstiles", tier="Green", score=0.22, base_risk=0.15),
            Zone(id="B", name="North Concourse", description="Upper floor food court and connector", tier="Yellow", score=0.52, base_risk=0.25),
            Zone(id="C", name="Bus Terminal", description="Intercity bus terminal and luggage intake", tier="Red", score=0.74, base_risk=0.35),
            Zone(id="D", name="Platform 01", description="High-speed rail outbound platform", tier="Green", score=0.18, base_risk=0.12),
            Zone(id="E", name="East Gate", description="Pedestrian vehicle transfer checkpoint", tier="Green", score=0.15, base_risk=0.10),
            Zone(id="F", name="Retail Walk", description="Shopping corridor and public benches", tier="Yellow", score=0.48, base_risk=0.20),
            Zone(id="G", name="Platform 02", description="Inbound regional rail platform", tier="Green", score=0.19, base_risk=0.12),
            Zone(id="H", name="South Entrance", description="Southern avenue revolving doors", tier="Green", score=0.21, base_risk=0.14),
            Zone(id="I", name="Parking Deck", description="Multi-level subterranean parking", tier="Green", score=0.14, base_risk=0.10),
        ]
        db.add_all(initial_zones)
        db.flush()

        # 2. Cameras
        initial_cameras = [
            Camera(id="CAM-A01", name="Metro Exit West", zone_id="A", rtsp_url="rtsp://10.0.1.101/live"),
            Camera(id="CAM-A02", name="Metro Exit Turnstile", zone_id="A", rtsp_url="rtsp://10.0.1.102/live"),
            Camera(id="CAM-B04", name="North Concourse Atrium", zone_id="B", rtsp_url="rtsp://10.0.1.104/live"),
            Camera(id="CAM-C03", name="Bus Terminal Platform East", zone_id="C", rtsp_url="rtsp://10.0.1.105/live"),
            Camera(id="CAM-C08", name="Bus Terminal Luggage Drop", zone_id="C", rtsp_url="rtsp://10.0.1.106/live"),
            Camera(id="CAM-C11", name="Bus Terminal Escalator", zone_id="C", rtsp_url="rtsp://10.0.1.107/live"),
            Camera(id="CAM-C12", name="Bus Terminal Main Entry 04", zone_id="C", rtsp_url="rtsp://10.0.1.108/live"),
            Camera(id="CAM-D01", name="Platform 01 Central", zone_id="D", rtsp_url="rtsp://10.0.1.109/live"),
            Camera(id="CAM-E01", name="East Gate Portal", zone_id="E", rtsp_url="rtsp://10.0.1.110/live"),
            Camera(id="CAM-F09", name="Retail Corridor South", zone_id="F", rtsp_url="rtsp://10.0.1.111/live"),
            Camera(id="CAM-G02", name="Platform 02 Trackside", zone_id="G", rtsp_url="rtsp://10.0.1.112/live"),
            Camera(id="CAM-H02", name="South Entrance Plaza", zone_id="H", rtsp_url="rtsp://10.0.1.113/live"),
            Camera(id="CAM-I01", name="Parking Level -1 Ramp", zone_id="I", rtsp_url="rtsp://10.0.1.114/live"),
        ]
        db.add_all(initial_cameras)
        db.flush()

        # 3. Watchlist
        initial_watchlist = [
            Watchlist(person_id="WL-8841", name="Maya Chen", consent_flag=True, status="active", enrolled_on="2026-05-12", last_match="2026-06-12", notes="Subject of interest - prior flagged concourse incident"),
            Watchlist(person_id="WL-7729", name="Daniel Okafor", consent_flag=True, status="active", enrolled_on="2026-04-28", last_match=None, notes="Flagged luggage clearance"),
            Watchlist(person_id="WL-7194", name="Elena Vasquez", consent_flag=True, status="review", enrolled_on="2026-03-09", last_match="2026-06-14", notes="Pending biometric consent review"),
            Watchlist(person_id="WL-6932", name="Thomas Reed", consent_flag=True, status="active", enrolled_on="2026-02-17", last_match=None, notes="VIP escort notice"),
            Watchlist(person_id="WL-6108", name="Sofia Marin", consent_flag=True, status="inactive", enrolled_on="2026-01-30", last_match="2026-06-16", notes="Case concluded"),
            Watchlist(person_id="WL-5821", name="Marcus Bell", consent_flag=True, status="active", enrolled_on="2025-12-14", last_match=None, notes="High-risk watchlist"),
            # Seed identities from project's own dataset
            Watchlist(person_id="P0003", name="Swapnil", consent_flag=True, status="active", enrolled_on="2026-06-01", last_match="2026-06-18", notes="Primary security test profile (flagged)"),
            Watchlist(person_id="P0001", name="Aditi", consent_flag=True, status="active", enrolled_on="2026-06-01", last_match=None, notes="Authorized operator test profile"),
            Watchlist(person_id="P0002", name="Kirti", consent_flag=True, status="active", enrolled_on="2026-06-01", last_match=None, notes="Authorized staff test profile"),
        ]
        db.add_all(initial_watchlist)
        db.flush()

        # 4. Alerts
        now = datetime.utcnow()
        initial_alerts = [
            Alert(
                timestamp=now - timedelta(seconds=24),
                camera_id="CAM-C12",
                zone_id="C",
                type="Face Match",
                severity="danger",
                confidence=91.0,
                snapshot_path="/snapshots/alert_1.jpg",
                reviewed=False,
                human_confirmed=False,
                rule_name="WD+ABD+FI(suspect)+IPETO",
                raw_signals={"face_id": "WL-8841", "similarity": 0.91, "ipeto": True}
            ),
            Alert(
                timestamp=now - timedelta(minutes=2, seconds=44),
                camera_id="CAM-C08",
                zone_id="C",
                type="Weapon",
                severity="danger",
                confidence=78.0,
                snapshot_path="/snapshots/alert_2.jpg",
                reviewed=False,
                human_confirmed=False,
                rule_name="WD+ABD+!FD",
                raw_signals={"weapon": "pistol", "confidence": 0.78}
            ),
            Alert(
                timestamp=now - timedelta(minutes=4, seconds=9),
                camera_id="CAM-B04",
                zone_id="B",
                type="Violence",
                severity="warning",
                confidence=67.0,
                snapshot_path="/snapshots/alert_3.jpg",
                reviewed=False,
                human_confirmed=False,
                rule_name="ABD+FD+!WD(high_context)",
                raw_signals={"behavior": "Violence", "confidence": 0.67}
            ),
            Alert(
                timestamp=now - timedelta(minutes=7, seconds=33),
                camera_id="CAM-C03",
                zone_id="C",
                type="Object",
                severity="caution",
                confidence=54.0,
                snapshot_path="/snapshots/alert_4.jpg",
                reviewed=True,
                human_confirmed=False,
                rule_name="WD+!FD+!ABD(IPETO)",
                raw_signals={"object": "unattended bag", "duration_sec": 340}
            ),
            Alert(
                timestamp=now - timedelta(minutes=9, seconds=48),
                camera_id="CAM-F09",
                zone_id="F",
                type="Loitering",
                severity="warning",
                confidence=62.0,
                snapshot_path="/snapshots/alert_5.jpg",
                reviewed=False,
                human_confirmed=False,
                rule_name="ABD+FD+!WD",
                raw_signals={"duration_sec": 510}
            ),
            Alert(
                timestamp=now - timedelta(minutes=12, seconds=53),
                camera_id="CAM-A02",
                zone_id="A",
                type="Face Match",
                severity="observe",
                confidence=38.0,
                snapshot_path="/snapshots/alert_6.jpg",
                reviewed=True,
                human_confirmed=False,
                rule_name="FD+!WD",
                raw_signals={"face_id": "P0001", "similarity": 0.38}
            ),
            Alert(
                timestamp=now - timedelta(minutes=15, seconds=9),
                camera_id="CAM-C11",
                zone_id="C",
                type="Violence",
                severity="caution",
                confidence=48.0,
                snapshot_path="/snapshots/alert_7.jpg",
                reviewed=True,
                human_confirmed=False,
                rule_name="ABD+FD+!WD(low_context)",
                raw_signals={"behavior": "Violence", "confidence": 0.48}
            ),
            Alert(
                timestamp=now - timedelta(minutes=22, seconds=35),
                camera_id="CAM-H02",
                zone_id="H",
                type="Object",
                severity="observe",
                confidence=31.0,
                snapshot_path="/snapshots/alert_8.jpg",
                reviewed=True,
                human_confirmed=False,
                rule_name="WD+!FD+!ABD(!IPETO)",
                raw_signals={"object": "box", "confidence": 0.31}
            ),
        ]
        db.add_all(initial_alerts)
        db.flush()

        # 5. Zone Threat History for Zone C and others
        history_points = [0.19, 0.16, 0.26, 0.23, 0.31, 0.28, 0.41, 0.36, 0.58, 0.48, 0.62, 0.55, 0.69, 0.66, 0.81, 0.72, 0.88, 0.80, 0.74]
        for idx, score in enumerate(history_points):
            tier = "Red" if score >= 0.66 else ("Yellow" if score >= 0.33 else "Green")
            db.add(ZoneThreatHistory(
                zone_id="C",
                timestamp=now - timedelta(minutes=(len(history_points) - idx) * 3),
                score=score,
                tier=tier,
                signals={"weapon": round(score * 78, 1), "violence": round(score * 56, 1), "face": round(score * 91, 1)}
            ))

        for z_id, base in [("A", 0.22), ("B", 0.52), ("F", 0.48)]:
            for i in range(10):
                s = max(0.08, min(0.95, base + ((i * 7) % 5) / 100.0 - 0.05))
                t = "Red" if s >= 0.66 else ("Yellow" if s >= 0.33 else "Green")
                db.add(ZoneThreatHistory(
                    zone_id=z_id,
                    timestamp=now - timedelta(minutes=(10 - i) * 5),
                    score=round(s, 2),
                    tier=t,
                    signals={"weapon": round(s * 50, 1), "violence": round(s * 40, 1)}
                ))

        # 6. Events (Operations Calendar)
        db.add_all([
            Event(
                zone_id="C",
                title="Public Transit Schedule Shift",
                start=now - timedelta(hours=2),
                end=now + timedelta(hours=4),
                source="Transit Authority Operations",
                factor=0.30
            ),
            Event(
                zone_id="B",
                title="Retail Concourse Maintenance",
                start=now + timedelta(hours=1),
                end=now + timedelta(hours=5),
                source="Facility Mgmt",
                factor=0.30
            )
        ])

        # 7. Feedback Awaiting Review
        db.add_all([
            Feedback(prediction_id="P-001", zone_id="C", incident_type="Weapon / violence", probability=78.0, window_start="14:00", window_end="15:00", confirmed_bool=None),
            Feedback(prediction_id="P-002", zone_id="B", incident_type="Crowd anomaly", probability=56.0, window_start="13:00", window_end="14:00", confirmed_bool=True),
            Feedback(prediction_id="P-003", zone_id="F", incident_type="Abandoned object", probability=48.0, window_start="12:00", window_end="13:00", confirmed_bool=False),
            Feedback(prediction_id="P-004", zone_id="A", incident_type="Face match", probability=28.0, window_start="11:00", window_end="12:00", confirmed_bool=None),
            Feedback(prediction_id="P-005", zone_id="H", incident_type="Violence", probability=74.0, window_start="10:00", window_end="11:00", confirmed_bool=True),
        ])

        # 8. System Settings
        default_settings = [
            ("weapon_threshold", "0.80"),
            ("behavior_threshold", "0.80"),
            ("face_match_threshold", "0.80"),
            ("red_tier_threshold", "0.66"),
            ("yellow_tier_threshold", "0.33"),
            ("event_overlap_factor", "0.30"),
            ("model_version", "V4.8"),
            ("threat_engine_interval_sec", "60"),
        ]
        for k, v in default_settings:
            db.add(SystemSetting(key=k, value=v))

        # 9. Initial Audit Log
        db.add(AuditLog(
            user="System Initializer",
            action="SYSTEM_BOOTSTRAP",
            timestamp=now,
            details={"message": "Surveillance backend initial schema and baseline state provisioned."}
        ))

        ensure_bandstand_configuration(db)
        db.commit()
        logger.info("Database seeding completed successfully.")
    except Exception as e:
        db.rollback()
        logger.error(f"Error during database seed: {e}")
    finally:
        db.close()
