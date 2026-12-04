from datetime import datetime
from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import SystemSetting, AuditLog
from app.config import settings
from app.prediction.timeutil import now_ist

router = APIRouter(prefix="/settings", tags=["System Settings & Thresholds"])

@router.get("")
def get_settings(db: Session = Depends(get_db)):
    """
    GET /settings
    Returns current active detection thresholds, fusion formula weights, and operational parameters.
    """
    db_settings = db.query(SystemSetting).all()
    config_dict = {s.key: s.value for s in db_settings}

    # Ensure defaults are populated if any missing
    defaults = {
        "weapon_threshold": str(settings.WEAPON_CONFIDENCE_THRESHOLD),
        "behavior_threshold": str(settings.BEHAVIOR_CONFIDENCE_THRESHOLD),
        "face_match_threshold": str(settings.FACE_MATCH_THRESHOLD),
        "alert_confidence_threshold": str(settings.ALERT_CONFIDENCE_THRESHOLD),
        "red_tier_threshold": str(settings.RED_TIER_THRESHOLD),
        "yellow_tier_threshold": str(settings.YELLOW_TIER_THRESHOLD),
        "event_overlap_factor": str(settings.EVENT_OVERLAP_FACTOR),
        "threat_engine_interval_sec": str(settings.THREAT_ENGINE_INTERVAL_SECONDS),
        "motion_gate_min_area": str(settings.MOTION_GATE_MIN_AREA),
        "weapon_medium_threshold": "1.15",
        "weapon_high_threshold": "1.50",
        "violence_medium_threshold": "1.15",
        "violence_high_threshold": "1.50",
        "weapon_half_life_days": "7",
        "violence_half_life_days": "3",
        "carryover_lookback_half_lives": "3",
        "day_floor_enabled": "true",
        "model_version": "V4.8",
    }
    for k, v in defaults.items():
        if k not in config_dict:
            config_dict[k] = v

    # Runtime environment values are authoritative for model thresholds.
    config_dict.update({
        "weapon_threshold": str(settings.WEAPON_CONFIDENCE_THRESHOLD),
        "behavior_threshold": str(settings.BEHAVIOR_CONFIDENCE_THRESHOLD),
        "face_match_threshold": str(settings.FACE_MATCH_THRESHOLD),
        "alert_confidence_threshold": str(settings.ALERT_CONFIDENCE_THRESHOLD),
    })

    return config_dict

@router.put("")
def update_settings(payload: Dict[str, Any] = Body(...), db: Session = Depends(get_db)):
    """
    PUT /settings
    Updates system threshold configurations, alert weights, or operational switches.
    """
    updated_keys = []
    now = now_ist()

    for key, value in payload.items():
        val_str = str(value)
        record = db.query(SystemSetting).filter(SystemSetting.key == key).first()
        if record:
            record.value = val_str
            record.updated_at = now
        else:
            db.add(SystemSetting(key=key, value=val_str, updated_at=now))
        updated_keys.append(key)

    db.add(AuditLog(
        user="Admin",
        action="UPDATE_SETTINGS",
        details={"keys_updated": updated_keys, "payload": payload}
    ))
    db.commit()

    return {"status": "success", "updated": updated_keys, "settings": payload}
