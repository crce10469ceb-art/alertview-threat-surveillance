from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import AuditLog

router = APIRouter(prefix="/audit", tags=["Security & Compliance Audit Trail"])

@router.get("")
def get_audit_trail(
    user: Optional[str] = None,
    action: Optional[str] = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    """
    GET /audit
    Read-only compliance audit trail. Records all administrative actions,
    threat tier adjustments, human review decisions, and system alerts.
    """
    query = db.query(AuditLog)
    if user:
        query = query.filter(AuditLog.user.ilike(f"%{user}%"))
    if action:
        query = query.filter(AuditLog.action == action.upper())

    logs = query.order_by(AuditLog.timestamp.desc()).offset(offset).limit(limit).all()

    return [
        {
            "id": log.id,
            "user": log.user,
            "action": log.action,
            "timestamp": log.timestamp.strftime("%Y-%m-%d %H:%M:%S") if log.timestamp else "",
            "details": log.details,
        }
        for log in logs
    ]
