from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import Zone, Alert, ZoneThreatHistory, Camera, AuditLog
from app.schemas.zones import ZoneItem, ZoneDetail, ZoneConfigCreate, ZonePredictionResponse
from app.threat_engine import threat_engine
from app.prediction.timeutil import now_ist, to_ist

router = APIRouter(prefix="/zones", tags=["Zones & Threat Explorer"])

@router.get("", response_model=List[ZoneItem])
def list_zones(db: Session = Depends(get_db)):
    """
    GET /zones
    Returns all surveillance zones with active tier, threat score, alert count, and last update time.
    Directly powers the Overview dashboard.
    """
    zones = db.query(Zone).all()
    results = []
    now = now_ist()
    two_hours_ago = (now - timedelta(hours=2)).replace(tzinfo=None)

    for z in zones:
        # Count pending/recent alerts
        alert_count = db.query(Alert).filter(
            Alert.zone_id == z.id,
            Alert.timestamp >= two_hours_ago
        ).count()

        status_code = threat_engine.get_status_code(z.tier)
        updated_str = z.updated_at.strftime("%H:%M:%S") if z.updated_at else now.strftime("%H:%M:%S")

        results.append(ZoneItem(
            id=z.id,
            name=z.name,
            status=status_code,
            tier=z.tier,
            alerts=alert_count,
            updatedAt=updated_str,
            score=round(z.score, 2),
            zone_code=z.zone_code,
            state_code=z.state_code,
            city=z.city,
            police_zone=z.police_zone,
            division=z.division,
            police_station=z.police_station,
            locality=z.locality,
            landmark=z.landmark,
            zone_type=z.zone_type,
            display_name=z.display_name or z.name,
            lat=z.lat,
            lon=z.lon,
            active=z.active,
        ))
    return results

@router.get("/config")
def get_zones_config(db: Session = Depends(get_db)):
    """GET /zones/config: Returns administrative zone configurations."""
    zones = db.query(Zone).all()
    return [{
        "id": z.id,
        "name": z.name,
        "description": z.description,
        "base_risk": z.base_risk,
        "tier": z.tier,
        "score": z.score,
        "camera_count": len(z.cameras),
    } for z in zones]

@router.post("/config")
def create_or_update_zone_config(config: ZoneConfigCreate, db: Session = Depends(get_db)):
    """POST /zones/config: Administrative endpoint to configure or create a surveillance zone."""
    zone = db.query(Zone).filter(Zone.id == config.id).first()
    if zone:
        zone.name = config.name
        if config.description is not None:
            zone.description = config.description
        if config.base_risk is not None:
            zone.base_risk = config.base_risk
        action = "UPDATE_ZONE"
    else:
        zone = Zone(
            id=config.id,
            name=config.name,
            description=config.description,
            base_risk=config.base_risk or 0.10,
            tier="Green",
            score=0.15
        )
        db.add(zone)
        action = "CREATE_ZONE"

    db.add(AuditLog(user="Admin", action=action, details={"zone_id": config.id, "name": config.name}))
    db.commit()
    db.refresh(zone)
    return {"status": "success", "zone_id": zone.id, "name": zone.name}

@router.get("/{id}", response_model=ZoneDetail)
def get_zone_detail(id: str, db: Session = Depends(get_db)):
    """
    GET /zones/{id}
    Returns detailed zone analytics: threat score, signals breakdown (Weapon, Violence, Face Match, Object),
    chronological score history, recent alerts, and risk factor contributions.
    """
    zone = db.query(Zone).filter((Zone.id == id) | (Zone.zone_code == id)).first()
    if not zone:
        raise HTTPException(status_code=404, detail=f"Zone '{id}' not found")

    metrics = threat_engine.compute_zone_threat(db, zone)

    # Pull score history from zone_threat_history
    history_records = db.query(ZoneThreatHistory).filter(
        ZoneThreatHistory.zone_id == zone.id
    ).order_by(ZoneThreatHistory.timestamp.desc()).limit(19).all()

    if history_records:
        history_scores = [round(h.score, 2) for h in reversed(history_records)]
    else:
        # No recorded history yet: return an empty series rather than fabricating points.
        history_scores = []

    # Recent alerts for this zone
    recent_alerts = db.query(Alert).filter(
        Alert.zone_id == zone.id
    ).order_by(Alert.timestamp.desc()).limit(6).all()

    alert_items = []
    for a in recent_alerts:
        alert_items.append({
            "id": a.id,
            "time": to_ist(a.timestamp).isoformat(),
            "title": a.rule_name or f"{a.type} signature detected",
            "camera": a.camera_id,
            "severity": a.severity.lower(),
        })

    return ZoneDetail(
        id=zone.id,
        name=zone.name,
        threatScore=metrics["threatScore"],
        tier=metrics["tier"],
        status=metrics["status"],
        modelVersion=metrics["modelVersion"],
        signals=metrics["signals"],
        scoreHistory=history_scores,
        alerts=alert_items,
        contributions=metrics["contributions"],
        zone_code=zone.zone_code,
        state_code=zone.state_code,
        city=zone.city,
        police_zone=zone.police_zone,
        division=zone.division,
        police_station=zone.police_station,
        locality=zone.locality,
        landmark=zone.landmark,
        zone_type=zone.zone_type,
        display_name=zone.display_name or zone.name,
        lat=zone.lat,
        lon=zone.lon,
        active=zone.active,
    )

@router.get("/{id}/predict", response_model=ZonePredictionResponse)
def predict_zone_threat(
    id: str,
    datetime_param: Optional[str] = Query(None, alias="datetime"),
    window_minutes: int = Query(60, alias="windowMinutes"),
    db: Session = Depends(get_db)
):
    """
    GET /zones/{id}/predict?datetime=
    Prediction Explorer endpoint. Computes prospective threat forecast
    for the selected zone at the specified prospective datetime.
    """
    zone = db.query(Zone).filter((Zone.id == id) | (Zone.zone_code == id)).first()
    if not zone:
        raise HTTPException(status_code=404, detail=f"Zone '{id}' not found")

    target_dt = None
    if datetime_param:
        try:
            target_dt = datetime.fromisoformat(datetime_param.replace("Z", "+00:00"))
        except Exception:
            try:
                target_dt = datetime.strptime(datetime_param, "%Y-%m-%d %H:%M:%S")
            except Exception:
                target_dt = now_ist()
    else:
        target_dt = now_ist() + timedelta(minutes=window_minutes)
    target_dt = to_ist(target_dt)

    metrics = threat_engine.compute_zone_threat(db, zone, target_time=target_dt)

    return ZonePredictionResponse(
        zoneId=zone.id,
        zoneName=zone.name,
        composite=metrics["threatScore"],
        confidence=int(min(98, max(75, 80 + int(metrics["threatScore"] * 18)))),
        horizonMinutes=window_minutes,
        generatedAt=now_ist().isoformat(),
        signals=metrics["signals"],
        contributions=metrics["contributions"],
        eventActive=metrics["eventActive"],
        eventTitle=metrics["eventTitle"],
    )
