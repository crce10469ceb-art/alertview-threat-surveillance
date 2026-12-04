from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import Broadcast, AuditLog
from app.schemas.cameras import BroadcastItem, BroadcastManualRequest
from app.telegram_bot import telegram_broadcaster
from app.prediction.timeutil import now_ist

router = APIRouter(prefix="/broadcasts", tags=["Emergency Broadcasts"])

@router.get("", response_model=List[BroadcastItem])
def list_broadcasts(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    """
    GET /broadcasts
    Historical log of all automated and operator emergency dispatches (Telegram, SMS, Radio).
    """
    broadcasts = db.query(Broadcast).order_by(Broadcast.sent_at.desc()).offset(offset).limit(limit).all()
    return [
        BroadcastItem(
            id=b.id,
            alert_id=b.alert_id,
            channel=b.channel,
            message=b.message,
            sent_at=b.sent_at.strftime("%Y-%m-%d %H:%M:%S") if b.sent_at else "",
            status=b.status,
        )
        for b in broadcasts
    ]

@router.post("/manual", response_model=BroadcastItem)
async def dispatch_manual_broadcast(payload: BroadcastManualRequest, db: Session = Depends(get_db)):
    """
    POST /broadcasts/manual
    Operator-initiated emergency notification broadcast.
    Transmits alert text immediately across specified channel (e.g. Telegram) and logs audit trail.
    """
    record = await telegram_broadcaster.broadcast_manual_message(
        message=payload.message,
        db=db,
        channel=payload.channel or "telegram"
    )

    db.add(AuditLog(
        user="Operator",
        action="MANUAL_BROADCAST",
        details={"channel": payload.channel, "length": len(payload.message)}
    ))
    db.commit()

    return BroadcastItem(
        id=record.id,
        alert_id=record.alert_id,
        channel=record.channel,
        message=record.message,
        sent_at=record.sent_at.strftime("%Y-%m-%d %H:%M:%S") if record.sent_at else now_ist().strftime("%Y-%m-%d %H:%M:%S"),
        status=record.status,
    )
