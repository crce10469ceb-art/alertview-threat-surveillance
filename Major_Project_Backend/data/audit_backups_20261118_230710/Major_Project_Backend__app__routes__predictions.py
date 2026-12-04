"""
Predictions and Threat Forecasting REST Routes.
Full implementation of Stage-2 Prediction Engine API contracts.
"""

from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.utils.time import now_ist_naive
from app.db.session import get_db
from app.db.models import Zone, Alert, PredictionRecord, ZoneThreatHistory, Feedback, ModelRegistry, AuditLog
from app.prediction.service import prediction_service
from app.prediction.model import FlatPriorModel
from app.prediction.scoring import scoring_engine
from app.prediction.explain import build_explanation
from app.prediction.retrain import run_retraining_job
from app.prediction.timeutil import now_ist as current_ist, to_ist
router = APIRouter(prefix="/predictions", tags=["Predictions Engine"])

def require_retraining_admin(x_admin_token: Optional[str] = Header(None)) -> None:
    expected_token = settings.RETRAIN_ADMIN_TOKEN
    if not expected_token:
        raise HTTPException(status_code=503, detail="Retraining administration is not configured")
    if x_admin_token != expected_token:
        raise HTTPException(status_code=403, detail="Administrator token required")

# Schema definitions
class FeedbackRequest(BaseModel):
    confirmed: bool
    comment: Optional[str] = None
    actual_severity: Optional[str] = "warning"

class ZonePredictionItem(BaseModel):
    id: str
    zone_code: Optional[str]
    name: str
    display_name: str
    tier: str
    score: float
    status: str
    likelihoods: Dict[str, Any]
    signals: List[Dict[str, Any]]
    updated_at: str


def _ensure_prediction(db: Session, zone: Zone, target: datetime, window: int = 60) -> None:
    target = to_ist(target)
    if not prediction_service.prediction_covers(db, zone.id, target, target + timedelta(minutes=window)):
        prediction_service.predict_for(db, zone.id, target, window)
        db.commit()

@router.get("/zones", response_model=List[ZonePredictionItem])
def get_predictions_zones(db: Session = Depends(get_db)):
    """
    GET /predictions/zones
    Returns all surveillance zones with active tier, threat score, likelihoods, and display metadata.
    """
    zones = db.query(Zone).filter(Zone.active == True).all()
    now_ist = current_ist()
    results = []

    for z in zones:
        _ensure_prediction(db, z, now_ist)
        res = scoring_engine.evaluate_zone(
            db=db,
            zone=z,
            target_time=now_ist,
            weapon_model=prediction_service.weapon_model,
            violence_model=prediction_service.violence_model,
        )
        sig_map = {s["id"]: s["value"] for s in res["signals"]}

        results.append(ZonePredictionItem(
            id=z.id,
            zone_code=z.zone_code or z.id,
            name=z.name,
            display_name=z.display_name or z.name,
            tier=res["tier"],
            score=res["threatScore"],
            status=res["status"],
            likelihoods=sig_map,
            signals=res["signals"],
            updated_at=now_ist.strftime("%H:%M:%S"),
        ))

    return results

@router.get("/zones/{zone_id}")
def get_zone_prediction_detail(zone_id: str, db: Session = Depends(get_db)):
    """
    GET /predictions/zones/{zone_id}
    Returns components (nowcast, forecast), likelihood table, explanation factors, event notes, and last-24h trend.
    """
    zone = db.query(Zone).filter((Zone.id == zone_id) | (Zone.zone_code == zone_id)).first()
    if not zone:
        raise HTTPException(status_code=404, detail=f"Zone '{zone_id}' not found")

    now_ist = current_ist()
    _ensure_prediction(db, zone, now_ist)
    res = scoring_engine.evaluate_zone(
        db=db,
        zone=zone,
        target_time=now_ist,
        weapon_model=prediction_service.weapon_model,
        violence_model=prediction_service.violence_model,
    )
    expl = build_explanation(res, now_ist)

    # 24h trend from zone_threat_history
    since_24h = (now_ist - timedelta(hours=24)).replace(tzinfo=None)
    history_records = db.query(ZoneThreatHistory).filter(
        ZoneThreatHistory.zone_id == zone.id,
        ZoneThreatHistory.timestamp >= since_24h
    ).order_by(ZoneThreatHistory.timestamp.asc()).all()

    trend = [
        {"timestamp": h.timestamp.strftime("%H:%M"), "score": round(h.score, 2), "tier": h.tier}
        for h in history_records
    ]

    return {
        "zone_id": zone.id,
        "zone_code": zone.zone_code or zone.id,
        "name": zone.name,
        "display_name": zone.display_name or zone.name,
        "threat_score": res["threatScore"],
        "tier": res["tier"],
        "status": res["status"],
        "components": {
            "nowcast": res["nowcast"],
            "forecast": res["forecast"],
            "nowcast_weight": 0.40,
            "forecast_weight": 0.60,
        },
        "per_type_components": res["components"],
        "carryover": res["carryover"],
        "day_floor_active": res["dayFloorActive"],
        "likelihoods": res["signals"],
        "explanation": {
            "summary": expl["summary"],
            "factors": expl["factors"],
            "alerts_counted": expl["alertsCounted"],
        },
        "event_note": expl["eventNote"],
        "trend_24h": trend,
        "model_version": res["modelVersion"],
        "data_basis": res["dataBasis"],
        "generated_at": now_ist.isoformat(),
    }

@router.get("/zones/{zone_id}/forecast")
def get_zone_forecast(
    zone_id: str,
    datetime_param: Optional[str] = Query(None, alias="datetime"),
    window_minutes: int = Query(60, alias="window"),
    db: Session = Depends(get_db)
):
    """
    GET /predictions/zones/{zone_id}/forecast?datetime=&window=60
    Prediction Explorer endpoint. Works for any datetime:
    - Uses temporal prior (ML/statistical index)
    - If target datetime is within 3 hours of now, combines live nowcast; else basis is purely temporal prior.
    Returns payload matching frontend shape contracts.
    """
    zone = db.query(Zone).filter((Zone.id == zone_id) | (Zone.zone_code == zone_id)).first()
    if not zone:
        raise HTTPException(status_code=404, detail=f"Zone '{zone_id}' not found")

    now_ist = current_ist()

    target_dt = now_ist
    if datetime_param:
        try:
            target_dt = datetime.fromisoformat(datetime_param.replace("Z", "+00:00"))
            if target_dt.tzinfo is None:
                target_dt = to_ist(target_dt)
            else:
                target_dt = to_ist(target_dt)
        except Exception:
            try:
                target_dt = to_ist(datetime.strptime(datetime_param, "%Y-%m-%d %H:%M:%S"))
            except Exception:
                target_dt = now_ist + timedelta(minutes=window_minutes)
    else:
        target_dt = now_ist + timedelta(minutes=window_minutes)

    target_dt = to_ist(target_dt)
    _ensure_prediction(db, zone, target_dt, window_minutes)

    # Check if target_dt is within 3 hours
    diff_sec = abs((target_dt - now_ist).total_seconds())
    within_3h = diff_sec <= 3 * 3600

    res = scoring_engine.evaluate_zone(
        db=db,
        zone=zone,
        target_time=target_dt,
        weapon_model=prediction_service.weapon_model,
        violence_model=prediction_service.violence_model,
    )

    if not within_3h:
        # Future / far-off times: purely temporal prior + multi-day carryover
        # (carryover already evaluated with alert age AT THE TARGET TIME).
        # Live nowcast is suppressed and the tier is recomputed from the
        # forecast-only score so Explorer tier matches its own composite.
        res["nowcast"] = 0.0
        forecast_only = float(res["forecast"])
        res["threatScore"] = round(forecast_only, 2)
        if res["hasConfirmedDangerOverride"]:
            res["tier"] = "Red"
        elif forecast_only >= scoring_engine.red_threshold:
            res["tier"] = "Red"
        elif forecast_only >= scoring_engine.yellow_threshold:
            res["tier"] = "Yellow"
        else:
            res["tier"] = "Green"
        res["status"] = {"Red": "critical", "Yellow": "elevated", "Green": "normal"}[res["tier"]]
        res["dayFloorActive"] = False

    expl = build_explanation(res, target_dt)

    is_future = target_dt > now_ist

    # Format return shape to match frontend Prediction screen
    return {
        "zoneId": zone.id,
        "zoneCode": zone.zone_code or zone.id,
        "zoneName": zone.name,
        "displayName": zone.display_name or zone.name,
        "composite": res["threatScore"],
        "tier": res["tier"],
        "horizonMinutes": window_minutes,
        "generatedAt": now_ist.isoformat(),
        "targetDatetime": target_dt.isoformat(),
        "basis": "temporal_prior_plus_nowcast" if within_3h else "temporal_prior",
        "note": None if within_3h else "Live alerts are not included for future times." if is_future else "Live nowcast is not included for times outside the 3-hour live window.",
        "isFuture": is_future,
        "nowcast": res["nowcast"],
        "forecast": res["forecast"],
        "components": res["components"],
        "carryover": res["carryover"],
        "dayFloorActive": res["dayFloorActive"],
        "signals": res["signals"],
        "contributions": expl["factors"],
        "eventActive": res["eventActive"],
        "eventTitle": res["eventTitle"],
        "explanationSummary": expl["summary"],
    }

@router.get("/zones/{zone_id}/history")
def get_zone_prediction_history(
    zone_id: str,
    hours: int = Query(24, alias="hours"),
    db: Session = Depends(get_db)
):
    """
    GET /predictions/zones/{zone_id}/history?hours=24
    Returns hourly predictions vs actual alerts over the past N hours.
    """
    zone = db.query(Zone).filter((Zone.id == zone_id) | (Zone.zone_code == zone_id)).first()
    if not zone:
        raise HTTPException(status_code=404, detail=f"Zone '{zone_id}' not found")

    now = current_ist()
    since = now - timedelta(hours=hours)

    # Pull prediction records
    preds = db.query(PredictionRecord).filter(
        PredictionRecord.zone_id == zone.id,
        PredictionRecord.created_at >= since,
        PredictionRecord.created_at < now
    ).order_by(PredictionRecord.created_at.asc()).all()

    # Pull actual alerts
    actual_alerts = db.query(Alert).filter(
        Alert.zone_id == zone.id,
        Alert.timestamp >= since,
        Alert.timestamp < now
    ).order_by(Alert.timestamp.asc()).all()

    # Bucket by hour
    hourly_data = []
    for h_idx in range(hours):
        h_start = since + timedelta(hours=h_idx)
        h_end = h_start + timedelta(hours=1)

        h_preds = [p for p in preds if h_start <= p.created_at < h_end]
        h_alerts = [a for a in actual_alerts if h_start <= to_ist(a.timestamp) < h_end]

        mean_pred = round(float(sum(p.probability for p in h_preds) / len(h_preds)), 2) if h_preds else None

        hourly_data.append({
            "hour_slot": h_start.strftime("%Y-%m-%d %H:00"),
            "predicted_score": mean_pred,
            "actual_alerts_count": len(h_alerts),
            "max_alert_severity": max([a.severity for a in h_alerts], default="none"),
        })

    return {
        "zone_id": zone.id,
        "hours": hours,
        "history": hourly_data,
        "total_actual_alerts": len(actual_alerts),
    }

@router.post("/{prediction_id}/feedback")
def submit_prediction_feedback(
    prediction_id: str,
    feedback: FeedbackRequest,
    db: Session = Depends(get_db)
):
    """
    POST /predictions/{id}/feedback
    Operator feedback on prediction accuracy: {confirmed: bool, comment: str, actual_severity: str}.
    """
    if not prediction_id.isdigit():
        raise HTTPException(status_code=422, detail="prediction_id must be an integer string")

    pred = db.query(PredictionRecord).filter(PredictionRecord.id == int(prediction_id)).first()
    if not pred:
        raise HTTPException(status_code=404, detail=f"Prediction record '{prediction_id}' not found")

    zone_id = pred.zone_id

    fb_record = Feedback(
        prediction_id=f"P-{prediction_id}",
        zone_id=zone_id,
        incident_type="Forecast Threat",
        probability=pred.probability,
        confirmed_bool=feedback.confirmed,
        reviewer_notes=f"Severity: {feedback.actual_severity}. Comment: {feedback.comment or ''}",
        timestamp=now_ist_naive(),
    )
    db.add(fb_record)
    db.commit()

    return {
        "status": "success",
        "message": "Operator feedback logged successfully",
        "feedback_id": fb_record.id,
        "prediction_id": prediction_id,
        "confirmed": feedback.confirmed,
    }

@router.post("/retrain")
def trigger_retraining(
    background_tasks: BackgroundTasks,
    _: None = Depends(require_retraining_admin),
):
    """
    POST /predictions/retrain
    Triggers asynchronous champion/challenger retraining job.
    """
    background_tasks.add_task(run_retraining_job)
    return {
        "status": "retraining_scheduled",
        "message": "Async champion/challenger retraining triggered.",
        "scheduled_at": current_ist().isoformat(),
    }

@router.post("/zones/{zone_id}/all-clear")
def clear_zone_danger_override(
    zone_id: str,
    _: None = Depends(require_retraining_admin),
    db: Session = Depends(get_db),
):
    zone = db.query(Zone).filter((Zone.id == zone_id) | (Zone.zone_code == zone_id)).first()
    if not zone:
        raise HTTPException(status_code=404, detail=f"Zone '{zone_id}' not found")
    zone.danger_override_active = False
    zone.danger_override_started_at = None
    db.add(AuditLog(
        user="Admin",
        action="ZONE_ALL_CLEAR",
        details={"zone_id": zone.id, "zone_code": zone.zone_code or zone.id},
    ))
    db.commit()
    return {"status": "cleared", "zone_id": zone.id}

@router.get("/model/info")
def get_model_info(db: Session = Depends(get_db)):
    """
    GET /predictions/model/info
    Returns version, trained date, data_basis (chicago_temporal_non_geographic | mixed | official_live),
    sample size, metrics vs baseline, active features, live alert count, and last retrained.
    """
    w_model = prediction_service.weapon_model
    v_model = prediction_service.violence_model

    # Count live alerts in DB
    total_live_alerts = db.query(Alert).count()

    # Query latest champion in model registry
    latest_champion = db.query(ModelRegistry).filter(
        ModelRegistry.status == "champion"
    ).order_by(ModelRegistry.created_at.desc()).first()

    data_basis = latest_champion.data_basis if latest_champion else (
        getattr(w_model, "data_basis", "chicago_temporal_non_geographic")
    )
    last_retrained = latest_champion.created_at.isoformat() if latest_champion else None

    # Determine mode from the artifact actually loaded, not from the data-basis label
    mode = "baseline" if (
        isinstance(w_model, FlatPriorModel) and isinstance(v_model, FlatPriorModel)
    ) else "ml"

    return {
        "mode": mode,
        "version": f"{getattr(w_model, 'version', 'v1.0')}|{getattr(v_model, 'version', 'v1.0')}",
        "data_basis": data_basis,
        "trained_date": last_retrained,
        "last_retrained": last_retrained,
        "live_alert_count": total_live_alerts,
        "sample_size": 40160 + total_live_alerts,
        "active_features": ["hour", "day_of_week", "month"],
        "metrics_vs_baseline": {
            "weapon": getattr(w_model, "metrics", {}),
            "violence": getattr(v_model, "metrics", {}),
        },
        "models": {
            "weapon": getattr(w_model, "to_dict", lambda: {})(),
            "violence": getattr(v_model, "to_dict", lambda: {})(),
        },
        "carryover_policy": {
            "description": (
                "Per-type evidence carryover over multi-day half-lives. These half-lives are "
                "configured policy for preparedness (weapon > violence persistence ordering), "
                "NOT statistically learned from data."
            ),
            "half_life_days": {
                "weapon": scoring_engine.weapon_half_life_days,
                "violence": scoring_engine.violence_half_life_days,
            },
            "lookback_half_lives": scoring_engine.carryover_lookback_half_lives,
            "day_floor_enabled": scoring_engine.day_floor_enabled,
            "face_match": "nowcast-only, 24h window, no forecast percentage, no carryover",
        },
        "disclosure": (
            "Models use Chicago incident history for temporal patterns only; "
            "Chicago location fields are excluded and outputs are not geographically "
            "specific to Mumbai zones. Retraining with official Mumbai incidents "
            "and CCTV-confirmed records is required for geographically specific deployment. "
            "Carryover half-lives (weapon 7 days, violence 3 days) are configured policy "
            "for preparedness, not statistically learned. Alerts from camera "
            "CAM-BANDSTAND-TEST (Bandstand Promenade) are test data and are treated as such "
            "wherever zone evidence is described. Zone/time features only: no person-level, "
            "identity or demographic features are used by the prediction engine."
        ),
        "test_data_note": "Alerts from CAM-BANDSTAND-TEST are test data.",
        "privacy_note": "Zone/time features only; no person-level, identity or demographic features.",
    }
