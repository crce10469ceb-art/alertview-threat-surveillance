from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import Watchlist, AuditLog
from app.schemas.watchlist import WatchlistRecord, WatchlistCreate
from app.prediction.timeutil import now_ist

router = APIRouter(prefix="/watchlist", tags=["Biometric Watchlist Management"])

@router.get("", response_model=List[WatchlistRecord])
def list_watchlist(
    status: Optional[str] = None,
    query: Optional[str] = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    """
    GET /watchlist
    Returns watchlist subjects with biometric consent flags, enrollment dates, and match histories.
    Directly powers the Watchlist management screen.
    """
    db_query = db.query(Watchlist)

    if status:
        db_query = db_query.filter(Watchlist.status == status.lower())
    if query:
        pattern = f"%{query}%"
        db_query = db_query.filter(
            (Watchlist.name.ilike(pattern)) | (Watchlist.person_id.ilike(pattern))
        )

    records = db_query.order_by(Watchlist.id.desc()).offset(offset).limit(limit).all()

    return [
        WatchlistRecord(
            id=r.id,
            name=r.name,
            watchlistId=r.person_id,
            enrolledOn=r.enrolled_on,
            lastMatch=r.last_match,
            status=r.status,
            consent_flag=r.consent_flag,
            notes=r.notes,
        )
        for r in records
    ]

@router.post("", response_model=WatchlistRecord)
def add_to_watchlist(payload: WatchlistCreate, db: Session = Depends(get_db)):
    """
    POST /watchlist
    Enroll a new subject into the surveillance watchlist.
    """
    existing = db.query(Watchlist).filter(Watchlist.person_id == payload.person_id).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Subject with ID '{payload.person_id}' already exists")

    today_str = now_ist().strftime("%Y-%m-%d")
    record = Watchlist(
        person_id=payload.person_id,
        name=payload.name,
        consent_flag=payload.consent_flag,
        status=payload.status or "active",
        enrolled_on=today_str,
        last_match=None,
        notes=payload.notes,
    )
    db.add(record)
    db.add(AuditLog(
        user="Admin",
        action="ENROLL_WATCHLIST",
        details={"person_id": payload.person_id, "name": payload.name, "consent": payload.consent_flag}
    ))
    db.commit()
    db.refresh(record)

    return WatchlistRecord(
        id=record.id,
        name=record.name,
        watchlistId=record.person_id,
        enrolledOn=record.enrolled_on,
        lastMatch=record.last_match,
        status=record.status,
        consent_flag=record.consent_flag,
        notes=record.notes,
    )

@router.delete("/{id}")
def delete_watchlist_entry(id: int, db: Session = Depends(get_db)):
    """
    DELETE /watchlist/{id}
    Removes a subject from the active watchlist.
    """
    record = db.query(Watchlist).filter(Watchlist.id == id).first()
    if not record:
        raise HTTPException(status_code=404, detail=f"Watchlist subject #{id} not found")

    p_id = record.person_id
    p_name = record.name
    db.delete(record)
    db.add(AuditLog(user="Admin", action="DELETE_WATCHLIST", details={"person_id": p_id, "name": p_name}))
    db.commit()

    return {"status": "success", "message": f"Subject '{p_name}' ({p_id}) removed from watchlist"}
