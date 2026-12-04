from typing import Optional, Dict, Any
from pydantic import BaseModel, Field

class AlertItem(BaseModel):
    id: int
    timestamp: str
    zoneId: str
    zoneCode: Optional[str] = None
    camera: str
    type: str
    severity: str
    confidence: float
    status: str       # 'pending' or 'reviewed'
    reviewed: bool
    human_confirmed: bool
    snapshot_path: Optional[str] = None
    rule_name: Optional[str] = None
    reviewer_notes: Optional[str] = None
    raw_signals: Optional[Dict[str, Any]] = None
    source: Optional[str] = None

class AlertReviewRequest(BaseModel):
    confirmed: bool = Field(..., description="True if threat confirmed by reviewer, False if false alarm")
    notes: Optional[str] = Field(None, description="Reviewer feedback or observation details")
    confirm_as_suspect: Optional[bool] = Field(False, description="Explicit human gate to confirm face match as confirmed suspect")

class AlertReviewResponse(BaseModel):
    alert_id: int
    status: str
    reviewed: bool
    human_confirmed: bool
    severity: str
    broadcast_triggered: bool
    message: str
