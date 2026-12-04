import io
import os
import cv2
import base64
import logging
from datetime import datetime
from typing import Optional
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import Camera, Zone, Alert, CameraEvent, Watchlist, AuditLog
from app.schemas.cameras import CameraEventCreate
from app.config import settings
from app.motion_gate import motion_gate
from pathlib import Path
from app.models.weapon import weapon_detector
from app.models.face import face_detector
from app.models.behavior import camera_sequence_manager, behavior_detector
from app.fusion import fusion_engine, Severity, FaceIdentityStatus
from app.utils.notifier import ws_manager
from app.prediction.service import prediction_service
from app.prediction.timeutil import now_ist, to_ist

logger = logging.getLogger("app.routes.stream")
router = APIRouter(prefix="/stream", tags=["Live Frame Processing Pipeline"])

def _primary_threat_type(eval_result):
    if eval_result.wd and eval_result.abd:
        return "Weapon & Violence"
    if eval_result.wd:
        return "Weapon"
    if eval_result.abd:
        return "Violence"
    if eval_result.fd:
        return "Face Match"
    return "Threat"

async def _broadcast_alert(alert: Alert):
    await ws_manager.broadcast_json({
        "event": "NEW_ALERT",
        "data": {
            "id": alert.id,
            "timestamp": to_ist(alert.timestamp).isoformat(),
            "zoneId": alert.zone_id,
            "camera": alert.camera_id,
            "type": alert.type,
            "severity": alert.severity,
            "confidence": alert.confidence,
            "status": "pending",
            "source": (alert.raw_signals or {}).get("source", "camera"),
            "rule_name": alert.rule_name,
            "snapshot_path": alert.snapshot_path,
            "raw_signals": alert.raw_signals,
        }
    })

async def _broadcast_prediction(payload):
    await ws_manager.broadcast_json({
        "event": "PREDICTION_UPDATED",
        "data": payload,
        **payload,
    })

async def _broadcast_face_detections(faces, camera_id, zone_id):
    if not faces:
        return
    await ws_manager.broadcast_json({
        "event": "FACE_DETECTED",
        "data": {
            "camera": camera_id,
            "zoneId": zone_id,
            "matches": [
                {
                    "match_id": face.get("match_id"),
                    "name": face.get("name"),
                    "confidence": face.get("confidence"),
                    "is_watchlist": bool(face.get("is_watchlist")),
                    "confirmed": False,
                }
                for face in faces
            ],
        },
    })

@router.post("/camera-event")
async def ingest_camera_event(payload: CameraEventCreate, db: Session = Depends(get_db)):
    """Ingest a validated detector event and update only its registered zone."""
    camera = db.query(Camera).filter(Camera.id == payload.camera_id).first()
    if not camera:
        raise HTTPException(status_code=400, detail=f"Camera '{payload.camera_id}' is not registered")
    if not camera.is_active:
        raise HTTPException(status_code=409, detail=f"Camera '{payload.camera_id}' is inactive")

    zone = db.query(Zone).filter(Zone.id == camera.zone_id).first()
    if not zone or not zone.active:
        raise HTTPException(status_code=400, detail="Camera mapping resolves to a missing or inactive zone")

    duplicate = db.query(CameraEvent).filter(CameraEvent.event_id == payload.event_id).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="Camera event has already been processed")

    event_timestamp = None
    if payload.timestamp:
        try:
            # Timestamps without an offset are Asia/Kolkata wall-clock (IST), not UTC.
            event_timestamp = to_ist(
                datetime.fromisoformat(payload.timestamp.replace("Z", "+00:00"))
            ).replace(tzinfo=None)
        except ValueError:
            raise HTTPException(status_code=422, detail="timestamp must be ISO-8601")

    signals = {
        "weapons": payload.weapons,
        "behavior": payload.behavior,
        "faces": payload.faces,
        "ipeto": payload.ipeto,
        "source": "camera_event",
        "event_id": payload.event_id,
    }
    camera_event = CameraEvent(
        event_id=payload.event_id,
        camera_id=camera.id,
        zone_id=zone.id,
        event_timestamp=event_timestamp,
        signals=signals,
        processed=False,
    )
    db.add(camera_event)
    db.flush()

    confirmed_suspects = {
        w.person_id for w in db.query(Watchlist).filter(
            Watchlist.status == "active",
            Watchlist.notes.ilike("%confirmed suspect%"),
        ).all()
    }
    eval_result = fusion_engine.evaluate(
        weapons=payload.weapons,
        behavior=payload.behavior,
        faces=payload.faces,
        ipeto=payload.ipeto,
        confirmed_suspect_ids=confirmed_suspects,
    )
    await _broadcast_face_detections(payload.faces, camera.id, zone.id)

    created_alert = None
    prediction_payload = None
    if eval_result.severity != Severity.NONE and eval_result.confidence >= settings.ALERT_CONFIDENCE_THRESHOLD:
        alert = Alert(
            camera_id=camera.id,
            zone_id=zone.id,
            type=_primary_threat_type(eval_result),
            severity=eval_result.severity.value,
            confidence=eval_result.confidence,
            reviewed=False,
            human_confirmed=False,
            rule_name=eval_result.rule_name,
            raw_signals={**eval_result.raw_signals, "source": "camera_event", "event_id": payload.event_id},
        )
        db.add(alert)
        db.flush()
        _, prediction_payload = prediction_service.persist_zone_prediction(db, zone)
        created_alert = alert

    camera_event.processed = True
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Camera event transaction failed for event %s", payload.event_id)
        raise HTTPException(status_code=500, detail="Camera event could not be persisted") from exc

    broadcast_failed = False
    if created_alert:
        try:
            await _broadcast_alert(created_alert)
            await ws_manager.broadcast_json({
                **prediction_payload,
                "event": "BANDSTAND_PREDICTION_UPDATED",
                "data": prediction_payload,
            })
        except Exception:
            broadcast_failed = True
            logger.exception("Camera event %s persisted but live broadcast failed", payload.event_id)

    return {
        "status": "processed",
        "event_id": payload.event_id,
        "camera_id": camera.id,
        "zone_id": zone.id,
        "evaluation": eval_result.model_dump(),
        "alert_id": created_alert.id if created_alert else None,
        "prediction_updated": prediction_payload is not None,
        "broadcast_failed": broadcast_failed,
    }

@router.post("/process-frame")
async def process_live_frame(
    camera_id: str = Form(...),
    ipeto: bool = Form(True),
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """
    POST /stream/process-frame
    Real-time video frame ingestion pipeline:
    1. Motion-gate (OpenCV MOG2) - skips static frames to preserve compute
    2. Model inference layer: WeaponDetector + FaceDetector (per-frame), BehaviorDetector (rolling 16-frame buffer)
    3. Fusion Engine evaluation: computes WD, ABD, FD, FI, IPETO -> severity via rule table
    4. Auto-generates alert in DB and pushes real-time WebSocket event if threat detected.
    """
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=400, detail=f"Camera '{camera_id}' not found in registry")
    if not camera.is_active:
        raise HTTPException(status_code=409, detail=f"Camera '{camera_id}' is inactive")

    # Read image buffer
    contents = await file.read()
    nparr = np.frombuffer(contents, np.uint8)
    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    if frame is None:
        raise HTTPException(status_code=400, detail="Could not decode image from uploaded file")

    # 1. Motion Gating via OpenCV MOG2
    has_motion, motion_score, _ = motion_gate.check_motion(frame, camera_id=camera_id)
    if not has_motion:
        # A stationary subject can still be a valid face-recognition input.
        faces = face_detector.detect(frame)
        await _broadcast_face_detections(faces, camera.id, camera.zone_id)
        return {
            "camera_id": camera_id,
            "motion_detected": False,
            "motion_score": motion_score,
            "skipped_inference": True,
            "face_detections": faces,
            "message": "Static scene: neural inference bypassed by MOG2 motion gate",
        }

    # 2. Run Per-Frame Detectors (Weapon + Face)
    weapons = weapon_detector.detect(frame)
    faces = face_detector.detect(frame)

    # 3. Rolling Sequence Behavior Detection
    behavior_res = camera_sequence_manager.push_frame(camera_id, frame)

    # 4. Pull Confirmed Suspect IDs from Watchlist (Human-in-the-loop gate)
    confirmed_suspects = set(
        w.person_id for w in db.query(Watchlist).filter(
            Watchlist.status == "active",
            Watchlist.notes.ilike("%confirmed suspect%")
        ).all()
    )

    # 5. Multi-Modal Fusion Evaluation
    eval_result = fusion_engine.evaluate(
        weapons=weapons,
        behavior=behavior_res,
        faces=faces,
        ipeto=ipeto,
        confirmed_suspect_ids=confirmed_suspects
    )
    await _broadcast_face_detections(faces, camera.id, camera.zone_id)

    created_alert = None
    if eval_result.severity != Severity.NONE and eval_result.confidence >= settings.ALERT_CONFIDENCE_THRESHOLD:
        # Save snapshot
        snapshot_filename = f"alert_{camera_id}_{now_ist().strftime('%Y%m%d_%H%M%S_%f')}.jpg"
        snapshot_rel_path = f"/snapshots/{snapshot_filename}"
        snapshot_abs_path = settings.SNAPSHOTS_DIR / snapshot_filename
        try:
            cv2.imwrite(str(snapshot_abs_path), frame)
        except Exception as e:
            logger.warning(f"Could not save snapshot file: {e}")
            snapshot_rel_path = None

        primary_type = _primary_threat_type(eval_result)

        alert = Alert(
            camera_id=camera.id,
            zone_id=camera.zone_id,
            type=primary_type,
            severity=eval_result.severity.value,
            confidence=eval_result.confidence,
            snapshot_path=snapshot_rel_path,
            reviewed=False,
            human_confirmed=False,
            rule_name=eval_result.rule_name,
            raw_signals={**eval_result.raw_signals, "source": "camera_frame"},
        )
        db.add(alert)
        db.flush()
        _, prediction_payload = prediction_service.persist_zone_prediction(db, camera.zone)
        db.commit()
        db.refresh(alert)
        created_alert = alert

        # Broadcast live alert to connected WebSocket clients
        await _broadcast_alert(alert)
        await _broadcast_prediction(prediction_payload)

    return {
        "camera_id": camera_id,
        "motion_detected": True,
        "motion_score": motion_score,
        "skipped_inference": False,
        "evaluation": eval_result.dict(),
        "alert_created": created_alert is not None,
        "alert_id": created_alert.id if created_alert else None,
    }


@router.post("/simulate-alert")
async def simulate_threat_alert(
    zone_id: str = Form("C"),
    camera_id: str = Form("CAM-BANDSTAND-TEST"),
    threat_type: str = Form("Weapon"),
    severity: str = Form("danger"),
    confidence: float = Form(88.5),
    rule_name: str = Form("WD+ABD+FI(suspect)+IPETO"),
    db: Session = Depends(get_db)
):
    """
    POST /stream/simulate-alert
    Helper endpoint to trigger a simulated threat event into the surveillance pipeline.
    Verifies WebSocket alert propagation and the human-in-the-loop review interface.
    """
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera or not camera.is_active:
        raise HTTPException(status_code=400, detail=f"Camera '{camera_id}' is not registered and active")
    zone = db.query(Zone).filter(Zone.id == camera.zone_id, Zone.active == True).first()
    if not zone:
        raise HTTPException(status_code=400, detail=f"Camera '{camera_id}' has no active zone mapping")
    if confidence < settings.ALERT_CONFIDENCE_THRESHOLD:
        raise HTTPException(
            status_code=422,
            detail=f"Alert confidence must be at least {settings.ALERT_CONFIDENCE_THRESHOLD:.0f}%"
        )

    alert = Alert(
        camera_id=camera_id,
        zone_id=zone.id,
        type=threat_type,
        severity=severity.lower(),
        confidence=confidence,
        snapshot_path="/snapshots/simulated_alert.jpg",
        reviewed=False,
        human_confirmed=False,
        rule_name=rule_name,
        raw_signals={"simulated": True, "source": "Manual Trigger"}
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)

    # Push to live WebSocket
    await ws_manager.broadcast_json({
        "event": "NEW_ALERT",
        "data": {
            "id": alert.id,
            "timestamp": to_ist(alert.timestamp).isoformat(),
            "zoneId": alert.zone_id,
            "camera": alert.camera_id,
            "type": alert.type,
            "severity": alert.severity,
            "confidence": alert.confidence,
            "status": "pending",
            "rule_name": alert.rule_name,
            "raw_signals": alert.raw_signals,
        }
    })

    return {
        "status": "simulated",
        "alert_id": alert.id,
        "zone_id": zone.id,
        "severity": severity,
        "message": f"Simulated {severity.upper()} alert #{alert.id} injected into live pipeline."
    }


@router.post("/process-video")
async def process_video_file(
    camera_id: str = Form("CAM-BANDSTAND-TEST"),
    zone_id: Optional[str] = Form(None),
    ipeto: bool = Form(True),
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """
    POST /stream/process-video
    Upload and analyze a video file (.mp4, .avi, .mov) through the surveillance pipeline:
    1. Runs behavioral violence model across evenly-spaced frames using PoseLandmarker + LSTM
    2. Runs weapon and face detectors across video keyframes
    3. Multi-modal fusion evaluation
    4. Automatically generates and stores Alert in DB if threat detected
    5. Broadcasts NEW_ALERT over WebSocket /ws/live in real-time to update frontend logs
    """
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=400, detail=f"Camera '{camera_id}' not found in registry")
    if not camera.is_active:
        raise HTTPException(status_code=409, detail=f"Camera '{camera_id}' is inactive")
    effective_zone = camera.zone_id

    # Save uploaded video to temp file
    suffix = Path(file.filename or "temp.mp4").suffix or ".mp4"
    temp_dir = settings.DATA_DIR / "temp_uploads"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_video_path = temp_dir / f"upload_{now_ist().strftime('%Y%m%d_%H%M%S_%f')}{suffix}"

    try:
        contents = await file.read()
        with open(temp_video_path, "wb") as f:
            f.write(contents)

        # 1. Behavioral Violence Detection on Video
        behavior_res = behavior_detector.detect_video(str(temp_video_path), num_samples=16)

        # 2. Sample frames for Weapon and Face detection
        cap = cv2.VideoCapture(str(temp_video_path))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) if cap.isOpened() else 0
        all_weapons = []
        all_faces = []
        best_frame = None

        if cap.isOpened() and total_frames > 0:
            sample_step = max(1, total_frames // 16)
            for f_idx in range(0, total_frames, sample_step):
                cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
                ret, frame = cap.read()
                if not ret or frame is None:
                    continue
                if best_frame is None:
                    best_frame = frame.copy()

                w_dets = weapon_detector.detect(frame)
                if w_dets:
                    all_weapons.extend(w_dets)
                    best_frame = frame.copy()

                f_dets = face_detector.detect(frame)
                if f_dets:
                    all_faces.extend(f_dets)
                    if not w_dets:
                        best_frame = frame.copy()
            cap.release()

        # Top detections
        weapons = sorted(all_weapons, key=lambda x: x.get("confidence", 0.0), reverse=True)[:3] if all_weapons else []
        faces = sorted(all_faces, key=lambda x: x.get("confidence", 0.0), reverse=True)[:3] if all_faces else []

        # 3. Pull confirmed suspects
        confirmed_suspects = set(
            w.person_id for w in db.query(Watchlist).filter(
                Watchlist.status == "active",
                Watchlist.notes.ilike("%confirmed suspect%")
            ).all()
        )

        # 4. Multi-modal Fusion Evaluation
        eval_result = fusion_engine.evaluate(
            weapons=weapons,
            behavior=behavior_res,
            faces=faces,
            ipeto=ipeto,
            confirmed_suspect_ids=confirmed_suspects
        )

        created_alert = None
        # Create alert if threat / anomaly detected
        if eval_result.severity != Severity.NONE and eval_result.confidence >= settings.ALERT_CONFIDENCE_THRESHOLD:
            # Save keyframe snapshot
            snapshot_filename = f"alert_video_{camera_id}_{now_ist().strftime('%Y%m%d_%H%M%S_%f')}.jpg"
            snapshot_rel_path = f"/snapshots/{snapshot_filename}"
            snapshot_abs_path = settings.SNAPSHOTS_DIR / snapshot_filename
            if best_frame is not None:
                cv2.imwrite(str(snapshot_abs_path), best_frame)
            else:
                snapshot_rel_path = None

            primary_type = _primary_threat_type(eval_result)

            alert = Alert(
                camera_id=camera_id,
                zone_id=effective_zone,
                type=primary_type,
                severity=eval_result.severity.value,
                confidence=eval_result.confidence,
                snapshot_path=snapshot_rel_path,
                reviewed=False,
                human_confirmed=False,
                rule_name=eval_result.rule_name,
                raw_signals={
                    **eval_result.raw_signals,
                    "source_file": file.filename,
                    "total_frames": total_frames,
                },
            )
            db.add(alert)
            db.commit()
            db.refresh(alert)
            created_alert = alert

            # Broadcast live alert to connected WebSocket clients
            await ws_manager.broadcast_json({
                "event": "NEW_ALERT",
                "data": {
                    "id": alert.id,
                    "timestamp": to_ist(alert.timestamp).isoformat(),
                    "zoneId": alert.zone_id,
                    "camera": alert.camera_id,
                    "type": alert.type,
                    "severity": alert.severity,
                    "confidence": alert.confidence,
                    "status": "pending",
                    "rule_name": alert.rule_name,
                    "snapshot_path": alert.snapshot_path,
                    "raw_signals": alert.raw_signals,
                }
            })

        return {
            "status": "success",
            "video_filename": file.filename,
            "total_frames": total_frames,
            "alert_created": created_alert is not None,
            "alert_id": created_alert.id if created_alert else None,
            "evaluation": eval_result.dict(),
            "behavior_result": behavior_res,
            "weapons_detected": len(weapons),
            "faces_detected": len(faces),
        }

    finally:
        try:
            if temp_video_path.exists():
                temp_video_path.unlink()
        except Exception:
            pass
