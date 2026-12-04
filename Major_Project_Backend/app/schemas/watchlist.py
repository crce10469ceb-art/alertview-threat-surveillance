from typing import Optional
from pydantic import BaseModel, Field

class WatchlistRecord(BaseModel):
    id: int
    name: str
    watchlistId: str
    enrolledOn: Optional[str] = None
    lastMatch: Optional[str] = None
    status: str       # 'active', 'review', 'inactive'
    consent_flag: bool
    notes: Optional[str] = None

class WatchlistCreate(BaseModel):
    person_id: str = Field(..., description="Unique person identifier, e.g. WL-9001 or P0004")
    name: str = Field(..., description="Full Name")
    consent_flag: bool = Field(True, description="Biometric consent status")
    status: Optional[str] = Field("active", description="'active', 'review', or 'inactive'")
    notes: Optional[str] = None
