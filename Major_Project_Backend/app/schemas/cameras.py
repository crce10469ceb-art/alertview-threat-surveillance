from typing import Optional
from pydantic import BaseModel, Field
from typing import Any, Dict, List

# Cameras
class CameraItem(BaseModel):
    id: str
    name: str
    zone_id: str
    rtsp_url: Optional[str] = None
    is_active: bool
    created_at: str

class CameraCreate(BaseModel):
    id: str = Field(..., description="Unique camera ID, e.g. CAM-C15")
    name: str = Field(..., description="Descriptive camera location name")
    zone_id: str = Field(..., description="Associated zone ID (A, B, C, etc.)")
    rtsp_url: Optional[str] = None

class CameraEventCreate(BaseModel):
    event_id: str = Field(..., min_length=1, max_length=100)
    camera_id: str = Field(..., min_length=1, max_length=50)
    weapons: List[Dict[str, Any]] = Field(default_factory=list)
    behavior: Optional[Dict[str, Any]] = None
    faces: List[Dict[str, Any]] = Field(default_factory=list)
    ipeto: bool = True
    timestamp: Optional[str] = None

# Broadcasts
class BroadcastItem(BaseModel):
    id: int
    alert_id: Optional[int]
    channel: str
    message: str
    sent_at: str
    status: str

class BroadcastManualRequest(BaseModel):
    message: str = Field(..., description="Broadcast message text to dispatch")
    channel: Optional[str] = Field("telegram", description="'telegram', 'sms', or 'radio'")

# Events
class EventItem(BaseModel):
    id: int
    zone_id: str
    title: str
    start: str
    end: str
    source: str
    factor: float

class EventCreate(BaseModel):
    zone_id: str
    title: str
    start: str        # ISO format string or YYYY-MM-DD HH:MM:SS
    end: str
    source: Optional[str] = "Operations Calendar"
    factor: Optional[float] = 0.30

# Feedback
class FeedbackItem(BaseModel):
    id: str
    zoneId: str
    incident: str
    probability: float
    windowStart: Optional[str] = None
    windowEnd: Optional[str] = None
    confirmed_bool: Optional[bool] = None

class FeedbackReviewRequest(BaseModel):
    confirmed_bool: bool = Field(..., description="True if incident verified, False if false prediction")
    reviewer_notes: Optional[str] = None

# Settings
class SystemSettingsUpdate(BaseModel):
    settings: dict
