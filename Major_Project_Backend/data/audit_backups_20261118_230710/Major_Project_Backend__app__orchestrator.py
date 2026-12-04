import os
import cv2
import asyncio
import logging
from datetime import datetime
from typing import Optional

from app.config import settings
from app.db.session import SessionLocal
from app.db.models import Camera, Alert, Watchlist
from app.motion_gate import motion_gate
from app.models.weapon import weapon_detector
from app.models.face import face_detector
from app.models.behavior import camera_sequence_manager
from app.fusion import fusion_engine, Severity
from app.utils.notifier import ws_manager
from app.prediction.service import prediction_service
from app.prediction.timeutil import now_ist, to_ist

logger = logging.getLogger("app.orchestrator")

class CameraOrchestrator:
    """
    Live Camera Orchestration Worker.
    Continuously loops over camera video feed (OpenCV cv2.VideoCapture):
    1. Applies OpenCV MOG2 Motion Gate (skips static frames)
    2. Runs Weapon, Face, and Behavior model wrappers on active frames
    3. Evaluates signals through Multi-Modal Fusion Engine
    4. Writes detected threat alerts to database
    5. Broadcasts real-time alerts over /ws/live WebSocket stream
    """

    def __init__(self, camera_id: Optional[str] = None, source_override: Optional[str] = None):
        self.camera_id = camera_id or settings.BANDSTAND_CAMERA_ID
        raw_source = source_override or os.getenv("CAMERA_SOURCE", "none")
        self.camera_source = int(raw_source) if str(raw_source).isdigit() else raw_source
        self.running = False
        self.cap = None

    async def start_loop(self):
        """Main orchestrator background loop started on FastAPI startup."""
        self.running = True
        logger.info(f"Starting Live Camera Orchestrator for camera '{self.camera_id}' (Source: {self.camera_source})...")

        # Attempt to open video capture
        if str(self.camera_source).lower() in ("none", "disabled", "off", "false", ""):
            self.cap = None
        else:
            try:
                capture_backend = cv2.CAP_DSHOW if os.name == "nt" and isinstance(self.camera_source, int) else cv2.CAP_ANY
                self.cap = cv2.VideoCapture(self.camera_source, capture_backend)
            except Exception as e:
                logger.warning(f"Could not initialize VideoCapture on source '{self.camera_source}': {e}")
                self.cap = None

        if self.cap is None or not self.cap.isOpened():
            logger.warning(
                f"[ORCHESTRATOR NOTICE] Camera source '{self.camera_source}' could not be opened. "
                f"Orchestrator standby mode active (REST stream endpoint /stream/process-frame remains ready)."
            )

        while self.running:
            try:
                if self.cap and self.cap.isOpened():
                    ret, frame = self.cap.read()
                    if not ret or frame is None:
                        # Re-seek if video file or pause briefly
                        if isinstance(self.camera_source, str) and os.path.exists(self.camera_source):
                            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        await asyncio.sleep(0.1)
                        continue

                    # Process frame
                    await self._process_single_frame(frame)
                else:
                    # Camera device unavailable, sleep to avoid spinning CPU
                    await asyncio.sleep(2.0)

            except asyncio.CancelledError:
                logger.info("Camera orchestrator task cancelled.")
                break
            except Exception as e:
                logger.error(f"Error in orchestrator loop pass: {e}")
                await asyncio.sleep(1.0)

        self.cleanup()

    async def _process_single_frame(self, frame):
        """Processes one video frame through the full pipeline."""
        # 1. Motion Gating via OpenCV MOG2
        has_motion, _, _ = motion_gate.check_motion(frame, camera_id=self.camera_id)
        if not has_motion:
            db = SessionLocal()
            try:
                camera = db.query(Camera).filter(Camera.id == self.camera_id).first()
                if camera and camera.is_active:
                    faces = face_detector.detect(frame)
                    await self.broadcast_face_detections(faces, camera.zone_id)
            finally:
                db.close()
            await asyncio.sleep(0.02)
            return

        # 2. Model Wrappers
        weapons = weapon_detector.detect(frame)
        faces = face_detector.detect(frame)
        behavior_res = camera_sequence_manager.push_frame(self.camera_id, frame)

        # 3. DB Session to check confirmed suspects & save alert
        db = SessionLocal()
        try:
            camera = db.query(Camera).filter(Camera.id == self.camera_id).first()
            if not camera or not camera.is_active:
                logger.warning("Camera '%s' is missing or inactive; skipping ingestion.", self.camera_id)
                return
            confirmed_suspects = set(
                w.person_id for w in db.query(Watchlist).filter(
                    Watchlist.status == "active",
                    Watchlist.notes.ilike("%confirmed suspect%")
                ).all()
            )

            # 4. Multi-Modal Fusion Engine Evaluation
            eval_result = fusion_engine.evaluate(
                weapons=weapons,
                behavior=behavior_res,
                faces=faces,
                ipeto=True,
                confirmed_suspect_ids=confirmed_suspects
            )
            await self.broadcast_face_detections(faces, camera.zone_id)

            # 5. Handle Alert Generation & Real-Time Broadcast
            if eval_result.severity != Severity.NONE and eval_result.confidence >= settings.ALERT_CONFIDENCE_THRESHOLD:
                snapshot_filename = f"alert_{self.camera_id}_{now_ist().strftime('%Y%m%d_%H%M%S_%f')}.jpg"
                snapshot_rel_path = f"/snapshots/{snapshot_filename}"
                snapshot_abs_path = settings.SNAPSHOTS_DIR / snapshot_filename
                try:
                    cv2.imwrite(str(snapshot_abs_path), frame)
                except Exception as e:
                    logger.warning(f"Could not save snapshot file: {e}")
                    snapshot_rel_path = None

                primary_type = "Threat"
                if eval_result.wd and eval_result.abd:
                    primary_type = "Weapon & Violence"
                elif eval_result.wd:
                    primary_type = "Weapon"
                elif eval_result.abd:
                    primary_type = "Violence"
                elif eval_result.fd:
                    primary_type = "Face Match"

                alert = Alert(
                    camera_id=self.camera_id,
                    zone_id=camera.zone_id,
                    type=primary_type,
                    severity=eval_result.severity.value,
                    confidence=eval_result.confidence,
                    snapshot_path=snapshot_rel_path,
                    reviewed=False,
                    human_confirmed=False,
                    rule_name=eval_result.rule_name,
                    raw_signals={**eval_result.raw_signals, "source": "camera_orchestrator"},
                )
                db.add(alert)
                db.flush()
                _, prediction_payload = prediction_service.persist_zone_prediction(db, camera.zone)
                db.commit()
                db.refresh(alert)

                logger.info(f"[ORCHESTRATOR ALERT] Generated {alert.severity.upper()} alert #{alert.id} ({alert.rule_name})")

                # Push over /ws/live WebSocket
                await self.broadcast_alert(alert)
                await ws_manager.broadcast_json({
                    "event": "PREDICTION_UPDATED",
                    "data": prediction_payload,
                    **prediction_payload,
                })

        finally:
            db.close()

        # Yield control briefly
        await asyncio.sleep(0.01)

    async def broadcast_alert(self, alert: Alert):
        """Pushes new alert payload to all connected /ws/live clients."""
        payload = {
            "event": "NEW_ALERT",
            "data": {
                "id": alert.id,
                "timestamp": to_ist(alert.timestamp).isoformat() if alert.timestamp else now_ist().isoformat(),
                "zoneId": alert.zone_id,
                "camera": alert.camera_id,
                "type": alert.type,
                "severity": alert.severity,
                "confidence": alert.confidence,
                "status": "pending",
                "rule_name": alert.rule_name,
                "snapshot_path": alert.snapshot_path,
                "raw_signals": alert.raw_signals or {},
            }
        }
        await ws_manager.broadcast_json(payload)

    async def broadcast_face_detections(self, faces, zone_id):
        if not faces:
            return
        await ws_manager.broadcast_json({
            "event": "FACE_DETECTED",
            "data": {
                "camera": self.camera_id,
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

    def stop(self):
        self.running = False

    def cleanup(self):
        if self.cap and self.cap.isOpened():
            self.cap.release()
            logger.info("Camera orchestrator capture released.")


camera_orchestrator = CameraOrchestrator()
