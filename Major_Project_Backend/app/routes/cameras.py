from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import Camera, Zone, AuditLog
from app.schemas.cameras import CameraItem, CameraCreate
from app.prediction.timeutil import now_ist

router = APIRouter(prefix="/cameras", tags=["Camera Feeds & Sensors"])

@router.get("", response_model=List[CameraItem])
def list_cameras(
    zone_id: Optional[str] = Query(None, alias="zoneId"),
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """
    GET /cameras
    Lists configured camera sensor endpoints, active RTSP links, and zone associations.
    """
    query = db.query(Camera)
    if zone_id:
        query = query.filter(Camera.zone_id == zone_id)
    if is_active is not None:
        query = query.filter(Camera.is_active == is_active)

    cameras = query.all()
    return [
        CameraItem(
            id=c.id,
            name=c.name,
            zone_id=c.zone_id,
            rtsp_url=c.rtsp_url,
            is_active=c.is_active,
            created_at=c.created_at.strftime("%Y-%m-%d %H:%M:%S") if c.created_at else "",
        )
        for c in cameras
    ]

@router.post("", response_model=CameraItem)
def create_camera(payload: CameraCreate, db: Session = Depends(get_db)):
    """
    POST /cameras
    Register a new surveillance camera stream.
    """
    # Check zone exists
    zone = db.query(Zone).filter(Zone.id == payload.zone_id).first()
    if not zone:
        raise HTTPException(status_code=400, detail=f"Zone '{payload.zone_id}' does not exist")

    existing = db.query(Camera).filter(Camera.id == payload.id).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Camera with ID '{payload.id}' already exists")

    camera = Camera(
        id=payload.id,
        name=payload.name,
        zone_id=payload.zone_id,
        rtsp_url=payload.rtsp_url,
        is_active=True,
        created_at=now_ist().replace(tzinfo=None),
    )
    db.add(camera)
    db.add(AuditLog(user="Admin", action="REGISTER_CAMERA", details={"camera_id": payload.id, "zone_id": payload.zone_id}))
    db.commit()
    db.refresh(camera)

    return CameraItem(
        id=camera.id,
        name=camera.name,
        zone_id=camera.zone_id,
        rtsp_url=camera.rtsp_url,
        is_active=camera.is_active,
        created_at=camera.created_at.strftime("%Y-%m-%d %H:%M:%S"),
    )

@router.patch("/{camera_id}/active", response_model=CameraItem)
def set_camera_active(camera_id: str, is_active: bool = Query(...), db: Session = Depends(get_db)):
    """Stop or restart a registered camera without changing its zone mapping."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found")
    camera.is_active = is_active
    db.add(AuditLog(
        user="Operator",
        action="SET_CAMERA_ACTIVE",
        details={"camera_id": camera.id, "is_active": is_active, "zone_id": camera.zone_id},
    ))
    db.commit()
    db.refresh(camera)
    return CameraItem(
        id=camera.id,
        name=camera.name,
        zone_id=camera.zone_id,
        rtsp_url=camera.rtsp_url,
        is_active=camera.is_active,
        created_at=camera.created_at.strftime("%Y-%m-%d %H:%M:%S") if camera.created_at else "",
    )
