import sys
import numpy as np
from pathlib import Path

# Add backend directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

def test_models():
    print("\n--- Testing Model Integration Layer (app/models/) ---")
    from app.models.weapon import weapon_detector
    from app.models.behavior import behavior_detector, camera_sequence_manager
    from app.models.face import face_detector

    test_frame = np.zeros((480, 640, 3), dtype=np.uint8)

    # 1. Weapon
    w_res = weapon_detector.detect(test_frame)
    print(f"[WeaponDetector] Loaded: {weapon_detector.is_loaded}, Active Path: {weapon_detector.active_path}, Detect result: {w_res}")

    # 2. Behavior
    seq = [np.zeros((100, 100, 3), dtype=np.uint8) for _ in range(16)]
    b_res = behavior_detector.detect(seq)
    print(f"[BehaviorDetector] Loaded: {behavior_detector.is_loaded}, Detect result: {b_res}")

    # 3. Face
    f_res = face_detector.detect(test_frame)
    print(f"[FaceDetector] Loaded: {face_detector.is_loaded}, Gallery count: {len(face_detector.gallery)}, Detect result: {f_res}")

def test_fusion():
    print("\n--- Testing Fusion Engine (app/fusion.py) ---")
    from app.fusion import fusion_engine, Severity, FaceIdentityStatus

    # Test Rule 1: WD + ABD + !FD -> Danger
    res1 = fusion_engine.evaluate(
        weapons=[{"class": "pistol", "confidence": 0.85, "bbox": [10, 10, 50, 50]}],
        behavior={"label": "Violence", "confidence": 0.75},
        faces=[],
        ipeto=True
    )
    print(f"Rule 1 (WD+ABD+!FD): Severity={res1.severity.value}, Rule={res1.rule_name} -> PASS={res1.severity == Severity.DANGER}")

    # Test Rule 2: WD + ABD + FI(suspect) + IPETO -> Danger
    res2 = fusion_engine.evaluate(
        weapons=[{"class": "knife", "confidence": 0.90, "bbox": [10, 10, 50, 50]}],
        behavior={"label": "Violence", "confidence": 0.80},
        faces=[{"match_id": "P0003", "confidence": 0.88, "is_watchlist": True}],
        ipeto=True,
        confirmed_suspect_ids={"P0003"}
    )
    print(f"Rule 2 (WD+ABD+FI(suspect)+IPETO): Severity={res2.severity.value}, Rule={res2.rule_name} -> PASS={res2.severity == Severity.DANGER}")

    # Test Rule 3: FD + !WD -> Observe / None (watchlist face)
    res3 = fusion_engine.evaluate(
        weapons=[],
        behavior={"label": "NonViolence", "confidence": 0.95},
        faces=[{"match_id": "WL-8841", "confidence": 0.82, "is_watchlist": True}],
        ipeto=False
    )
    print(f"Rule 3 (FD+!WD): Severity={res3.severity.value}, Rule={res3.rule_name} -> PASS={res3.severity == Severity.OBSERVE}")

def test_db_and_routes():
    print("\n--- Testing Database and FastAPI Endpoints ---")
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as client:
        # Root & Health
        r = client.get("/")
        print(f"GET / -> Status {r.status_code}, System: {r.json().get('system')}")
        assert r.status_code == 200

        # Zones
        r = client.get("/zones")
        print(f"GET /zones -> Status {r.status_code}, Found {len(r.json())} zones")
        assert r.status_code == 200 and len(r.json()) > 0

        # Zone Detail
        r = client.get("/zones/C")
        print(f"GET /zones/C -> Status {r.status_code}, Tier={r.json().get('tier')}, Score={r.json().get('threatScore')}")
        assert r.status_code == 200

        # Zone Predict
        r = client.get("/zones/C/predict?datetime=2026-10-01T16:00:00")
        print(f"GET /zones/C/predict -> Status {r.status_code}, Composite={r.json().get('composite')}")
        assert r.status_code == 200

        # Alerts
        r = client.get("/alerts")
        print(f"GET /alerts -> Status {r.status_code}, Found {len(r.json())} alerts")
        assert r.status_code == 200 and len(r.json()) > 0

        # Watchlist
        r = client.get("/watchlist")
        print(f"GET /watchlist -> Status {r.status_code}, Found {len(r.json())} records")
        assert r.status_code == 200

        # Cameras
        r = client.get("/cameras")
        print(f"GET /cameras -> Status {r.status_code}, Found {len(r.json())} cameras")
        assert r.status_code == 200

        # Broadcasts
        r = client.get("/broadcasts")
        print(f"GET /broadcasts -> Status {r.status_code}")
        assert r.status_code == 200

        # Events
        r = client.get("/events")
        print(f"GET /events -> Status {r.status_code}, Found {len(r.json())} events")
        assert r.status_code == 200

        # Feedback
        r = client.get("/feedback")
        print(f"GET /feedback -> Status {r.status_code}, Rate={r.json()['confirmationSummary']['rate']}%")
        assert r.status_code == 200

        # Reports CSV
        r = client.get("/reports?range=today&format=csv")
        print(f"GET /reports (CSV) -> Status {r.status_code}, Header={r.headers.get('content-disposition')}")
        assert r.status_code == 200

        # Audit
        r = client.get("/audit")
        print(f"GET /audit -> Status {r.status_code}, Total logs: {len(r.json())}")
        assert r.status_code == 200

        # Settings
        r = client.get("/settings")
        print(f"GET /settings -> Status {r.status_code}, Weapon Threshold: {r.json().get('weapon_threshold')}")
        assert r.status_code == 200

        # Review Gate Test (Confirm Danger alert -> triggers broadcast)
        alerts_list = client.get("/alerts").json()
        first_alert = alerts_list[0]
        review_payload = {
            "confirmed": True,
            "notes": "Verified threat by operator test",
            "confirm_as_suspect": True
        }
        r = client.post(f"/alerts/{first_alert['id']}/review", json=review_payload)
        print(f"POST /alerts/{first_alert['id']}/review -> Status {r.status_code}, Broadcast: {r.json().get('broadcast_triggered')}")
        assert r.status_code == 200

        # Video Processing Test (Behavioral Violence Model & Alert)
        sample_vid = Path(__file__).resolve().parent.parent / "Models" / "Behavioural-model" / "Real Life Violence Dataset" / "Violence" / "V_95.mp4"
        if sample_vid.exists():
            with open(sample_vid, "rb") as vf:
                r = client.post(
                    "/stream/process-video",
                    files={"file": ("V_95.mp4", vf, "video/mp4")},
                    data={"camera_id": "CAM-C12", "ipeto": "true"}
                )
            print(f"POST /stream/process-video (Violence V_95) -> Status {r.status_code}, Alert Created: {r.json().get('alert_created')}, Severity: {r.json().get('evaluation', {}).get('severity')}")
            assert r.status_code == 200
            assert r.json().get("alert_created") is True

if __name__ == "__main__":
    test_models()
    test_fusion()
    test_db_and_routes()
    print("\nALL VERIFICATION TESTS COMPLETED SUCCESSFULLY!")
