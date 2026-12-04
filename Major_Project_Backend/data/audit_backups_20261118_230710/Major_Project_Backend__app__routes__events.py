from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import Event, Zone, AuditLog
from app.schemas.cameras import EventItem, EventCreate
from app.prediction.timeutil import now_ist

router = APIRouter(prefix="/events", tags=["Scheduled Operational Events"])

@router.get("", response_model=List[EventItem])
def list_events(
    zone_id: Optional[str] = Query(None, alias="zoneId"),
    active_only: bool = False,
    db: Session = Depends(get_db)
):
    """
    GET /events
    Returns scheduled operational events. Active events down-weight zone threat calculations
    (0.3 multiplier) to prevent false alerts during planned crowd movements or maintenance.
    """
    query = db.query(Event)
    if zone_id:
        query = query.filter(Event.zone_id == zone_id)

    if active_only:
        now = now_ist().replace(tzinfo=None)
        query = query.filter(Event.start <= now, Event.end >= now)

    events = query.order_by(Event.start.asc()).all()
    return [
        EventItem(
            id=e.id,
            zone_id=e.zone_id,
            title=e.title,
            start=e.start.strftime("%Y-%m-%d %H:%M:%S"),
            end=e.end.strftime("%Y-%m-%d %H:%M:%S"),
            source=e.source,
            factor=e.factor,
        )
        for e in events
    ]

@router.post("", response_model=EventItem)
def create_event(payload: EventCreate, db: Session = Depends(get_db)):
    """
    POST /events
    Create a new operational event with time boundaries and threat dampening multiplier.
    """
    zone = db.query(Zone).filter(Zone.id == payload.zone_id).first()
    if not zone:
        raise HTTPException(status_code=400, detail=f"Zone '{payload.zone_id}' not found")

    try:
        start_dt = datetime.fromisoformat(payload.start.replace("Z", "+00:00"))
    except Exception:
        start_dt = datetime.strptime(payload.start, "%Y-%m-%d %H:%M:%S")

    try:
        end_dt = datetime.fromisoformat(payload.end.replace("Z", "+00:00"))
    except Exception:
        end_dt = datetime.strptime(payload.end, "%Y-%m-%d %H:%M:%S")

    if end_dt <= start_dt:
        raise HTTPException(status_code=400, detail="Event end time must be after start time")

    event = Event(
        zone_id=payload.zone_id,
        title=payload.title,
        start=start_dt,
        end=end_dt,
        source=payload.source or "Operations Calendar",
        factor=payload.factor if payload.factor is not None else 0.30,
    )
    db.add(event)
    db.add(AuditLog(
        user="Operator",
        action="CREATE_EVENT",
        details={"zone_id": payload.zone_id, "title": payload.title, "factor": event.factor}
    ))
    db.commit()
    db.refresh(event)

    return EventItem(
        id=event.id,
        zone_id=event.zone_id,
        title=event.title,
        start=event.start.strftime("%Y-%m-%d %H:%M:%S"),
        end=event.end.strftime("%Y-%m-%d %H:%M:%S"),
        source=event.source,
        factor=event.factor,
    )
