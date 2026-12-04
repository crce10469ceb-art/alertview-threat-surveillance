import logging
from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger("app.routes.alerts")

from app.db.session import get_db
from app.db.models import Alert, AuditLog, Watchlist, Zone
from app.schemas.alerts import AlertItem, AlertReviewRequest, AlertReviewResponse
from app.telegram_bot import telegram_broadcaster
from app.utils.notifier import ws_manager
from app.config import settings
from app.utils.time import now_ist_naive
from app.prediction.timeutil import now_ist, to_ist

router = APIRouter(prefix="/alerts", tags=["Alerts & Human Review Gate"])

# Feed-level gate: an incident is listed only when at least one modality
# (weapon, face, behaviour) reached this confidence. Alerts are still stored
# in full; this only hides low-confidence rows from the live feed.
CATEGORY_CONFIDENCE_FLOOR = 0.70

_CATEGORY_CONFIDENCE_FILTER = text(
    """
    (
        COALESCE((SELECT MAX(json_extract(j.value, '$.confidence'))
                  FROM json_each(alerts.raw_signals, '$.weapons') AS j), 0) > :floor
        OR COALESCE((SELECT MAX(json_extract(j.value, '$.confidence'))
                     FROM json_each(alerts.raw_signals, '$.faces') AS j), 0) > :floor
        OR COALESCE(json_extract(alerts.raw_signals, '$.behavior.confidence'), 0) > :floor
    )
    """
)

@router.get("", response_model=List[AlertItem])
def list_alerts(
    zone_id: Optional[str] = Query(None, alias="zoneId"),
    severity: Optional[str] = None,
    status: Optional[str] = None,  # 'pending', 'reviewed'
    camera: Optional[str] = None,
    min_category_confidence: float = Query(
        CATEGORY_CONFIDENCE_FLOOR,
        ge=0.0,
        le=1.0,
        alias="minCategoryConfidence",
        description="Only list alerts where weapon, face or behaviour confidence exceeds this value.",
    ),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    """
    GET /alerts
    Filterable live alert feed matching the LiveAlerts screen.
    Supports filtering by zone, severity tier, review status, and camera ID.
    """
    query = db.query(Alert)

    if zone_id:
        query = query.filter(Alert.zone_id == zone_id)
    if severity:
        query = query.filter(Alert.severity == severity.lower())
    if camera:
        query = query.filter(Alert.camera_id == camera)
    if status:
        if status.lower() == "pending":
            query = query.filter(
                Alert.reviewed == False,
                Alert.confidence >= settings.ALERT_CONFIDENCE_THRESHOLD,
            )
        elif status.lower() == "reviewed":
            query = query.filter(Alert.reviewed == True)

    if min_category_confidence > 0:
        query = query.filter(
            _CATEGORY_CONFIDENCE_FILTER.bindparams(floor=min_category_confidence)
        )

    alerts = query.order_by(Alert.timestamp.desc()).offset(offset).limit(limit).all()

    return [
        AlertItem(
            id=a.id,
            timestamp=to_ist(a.timestamp).isoformat() if a.timestamp else "",
            zoneId=a.zone_id,
            zoneCode=a.zone.zone_code if a.zone else a.zone_id,
            camera=a.camera_id,
            type=a.type,
            severity=a.severity.lower(),
            confidence=round(a.confidence, 1),
            status="reviewed" if a.reviewed else "pending",
            reviewed=a.reviewed,
            human_confirmed=a.human_confirmed,
            snapshot_path=a.snapshot_path,
            rule_name=a.rule_name,
            reviewer_notes=a.reviewer_notes,
            raw_signals=a.raw_signals,
            source=(a.raw_signals or {}).get("source", "camera"),
        )
        for a in alerts
    ]

@router.get("/active-danger-count")
def active_danger_count(db: Session = Depends(get_db)):
    """Return one canonical count for recently human-confirmed danger alerts."""
    cutoff = now_ist() - timedelta(minutes=30)
    count = db.query(Alert).filter(
        Alert.severity == "danger",
        Alert.human_confirmed == True,
        Alert.timestamp >= cutoff.replace(tzinfo=None),
        Alert.timestamp <= now_ist().replace(tzinfo=None),
    ).count()
    return {"count": count, "windowMinutes": 30, "generatedAt": now_ist().isoformat()}

@router.get("/review-case/{case_id}")
def get_review_case(case_id: str, db: Session = Depends(get_db)):
    """
    GET /alerts/review-case/{case_id}
    Retrieves detailed case package for the Review screen (e.g. 'FM-2049' or alert ID).
    """
    alert = None
    if case_id.isdigit():
        alert = db.query(Alert).filter(Alert.id == int(case_id)).first()
    else:
        # Search by raw signal or first pending high severity alert
        alert = db.query(Alert).filter(Alert.severity.in_(["danger", "warning"])).order_by(Alert.timestamp.desc()).first()

    if not alert:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found")

    zone_name = alert.zone.name if alert.zone else f"Zone {alert.zone_id}"
    signals_desc = "Elevated crowd density, prior alert" if alert.severity == "danger" else "Standard surveillance signature"
    behavior = (alert.raw_signals or {}).get("behavior") or {}
    behavior_label = behavior.get("label")
    behavior_confidence = behavior.get("confidence")
    if behavior_label:
        behavior_value = behavior_label
        if behavior_confidence is not None:
            behavior_value = f"{behavior_label} ({float(behavior_confidence) * 100:.1f}%)"
    else:
        behavior_value = "Not detected"

    # Label test-camera data explicitly instead of presenting it as live.
    raw_source = (alert.raw_signals or {}).get("source")
    if alert.camera_id == "CAM-BANDSTAND-TEST":
        data_source = "Test camera"
    elif raw_source == "camera_event":
        data_source = "Camera event"
    elif raw_source == "orchestrator":
        data_source = "Live camera"
    else:
        data_source = (raw_source or "live camera").replace("_", " ").capitalize()

    watchlist_match_id = None
    face_signals = (alert.raw_signals or {}).get("faces") or []
    if face_signals and isinstance(face_signals[0], dict):
        watchlist_match_id = face_signals[0].get("match_id")

    alert_type = alert.type or "Threat"
    weapons = (alert.raw_signals or {}).get("weapons") or []
    weapon_value = None
    if weapons and isinstance(weapons[0], dict):
        first_weapon = weapons[0]
        weapon_name = first_weapon.get("class") or "weapon"
        weapon_confidence = first_weapon.get("confidence")
        weapon_value = (
            f"{weapon_name} ({float(weapon_confidence) * 100:.1f}%)"
            if weapon_confidence is not None
            else weapon_name
        )
    if weapon_value is None:
        weapon_value = "Not detected"

    if "Face" in alert_type:
        confidence_label = "Face match confidence"
        subject_label = "Matched ID"
        subject_value = watchlist_match_id or "Unmatched"
    elif "Weapon" in alert_type and "Violence" in alert_type:
        confidence_label = "Detection confidence"
        subject_label = "Detected weapon"
        subject_value = weapon_value
    elif "Weapon" in alert_type:
        confidence_label = "Weapon confidence"
        subject_label = "Detected weapon"
        subject_value = weapon_value
    elif "Violence" in alert_type:
        confidence_label = "Violence confidence"
        subject_label = "Behaviour"
        subject_value = behavior_value
    else:
        confidence_label = "Alert confidence"
        subject_label = "Signal"
        subject_value = alert_type

    details = [
        {"label": "Timestamp", "value": to_ist(alert.timestamp).isoformat(), "mono": True},
        {"label": "Camera", "value": alert.camera_id, "mono": True},
        {"label": "Zone", "value": f"Zone {alert.zone_id} — {zone_name}"},
    ]
    if "Weapon" in alert_type:
        details.append({"label": "Weapon model", "value": weapon_value})
    if "Violence" in alert_type or "Face" in alert_type:
        details.append({"label": "Violence model", "value": behavior_value})
    if not ("Weapon" in alert_type or "Violence" in alert_type or "Face" in alert_type):
        details.append({"label": "Concurrent signals", "value": signals_desc})
    details.append({"label": "Data source", "value": data_source})

    return {
        "id": case_id,
        "alertType": alert_type,
        "priority": "high" if alert.severity == "danger" else "medium",
        "receivedSecondsAgo": max(0, int((now_ist().replace(tzinfo=None) - alert.timestamp).total_seconds())),
        "matchScore": int(alert.confidence),
        "confidenceLabel": confidence_label,
        "subjectLabel": subject_label,
        "subjectValue": subject_value,
        "zoneId": alert.zone_id,
        "zoneName": zone_name,
        "camera": f"{alert.camera_id} / Entry 04",
        "timestamp": to_ist(alert.timestamp).isoformat(),
        "signals": signals_desc,
        "liveCapture": {"tag": f"{alert.camera_id} · live", "caption": "Live capture", "src": alert.snapshot_path},
        "watchlistMatch": {
            "tag": watchlist_match_id or "Unmatched",
            "caption": "Watchlist Match" if watchlist_match_id else "No watchlist match",
            "src": None,
        },
        "details": details,
    }

@router.post("/{id}/review", response_model=AlertReviewResponse)
async def review_alert(
    id: int,
    payload: AlertReviewRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    POST /alerts/{id}/review
    Human-in-the-loop review gate.
    - Confirms or rejects an automated alert.
    - Human Confirmation Gate: Sets FI='suspect' only if explicit human confirmation is provided.
    - Broadcast Trigger: On confirmed Danger alert, automatically posts urgent dispatch to Telegram.
    """
    alert = db.query(Alert).filter(Alert.id == id).first()
    if not alert:
        raise HTTPException(status_code=404, detail=f"Alert #{id} not found")

    alert.reviewed = True
    alert.human_confirmed = payload.confirmed
    alert.reviewer_notes = payload.notes

    if alert.severity.lower() == "danger" and payload.confirmed:
        zone = db.query(Zone).filter(Zone.id == alert.zone_id).first()
        if zone:
            zone.danger_override_active = True
            zone.danger_override_started_at = now_ist_naive()

    # Human Gate: ONLY an explicit reviewer confirmation marks the person as a suspect.
    # A confirmed Face Match alert alone must not promote anyone.
    if payload.confirm_as_suspect:
        face_signals = (alert.raw_signals or {}).get("faces") or []
        match_id = None
        if face_signals and isinstance(face_signals[0], dict):
            match_id = face_signals[0].get("match_id")
        if not match_id:
            # Legacy alerts stored a flat "face_id" key.
            match_id = (alert.raw_signals or {}).get("face_id")
        if match_id:
            wl_item = db.query(Watchlist).filter(Watchlist.person_id == match_id).first()
            if wl_item:
                wl_item.notes = f"Confirmed suspect by reviewer on {now_ist_naive().strftime('%Y-%m-%d %H:%M:%S')}"
                wl_item.status = "active"

    # Log audit entry
    db.add(AuditLog(
        user="Operator",
        action="REVIEW_ALERT",
        details={
            "alert_id": alert.id,
            "confirmed": payload.confirmed,
            "severity": alert.severity,
            "notes": payload.notes
        }
    ))
    db.commit()
    db.refresh(alert)

    broadcast_triggered = False

    # BROADCAST TRIGGER: On confirmed Danger alert, auto-post to Telegram!
    if alert.severity.lower() == "danger" and payload.confirmed:
        logger.info(f"Confirmed Danger alert #{alert.id}! Triggering automatic emergency broadcast to Telegram...")
        # Execute telegram dispatch
        await telegram_broadcaster.broadcast_danger_alert(alert, db, notes=payload.notes)
        broadcast_triggered = True

    # Broadcast review status update to connected WebSocket clients
    await ws_manager.broadcast_json({
        "event": "ALERT_REVIEWED",
        "data": {
            "alertId": alert.id,
            "zoneId": alert.zone_id,
            "camera": alert.camera_id,
            "confirmed": alert.human_confirmed,
            "status": "reviewed",
            "broadcastTriggered": broadcast_triggered,
        }
    })

    return AlertReviewResponse(
        alert_id=alert.id,
        status="reviewed",
        reviewed=True,
        human_confirmed=alert.human_confirmed,
        severity=alert.severity,
        broadcast_triggered=broadcast_triggered,
        message="Review recorded successfully." + (" Telegram emergency broadcast triggered." if broadcast_triggered else "")
    )
