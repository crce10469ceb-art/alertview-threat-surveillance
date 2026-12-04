from typing import List, Optional, Any
from pydantic import BaseModel, Field

class ZoneSignal(BaseModel):
    id: Optional[str] = None
    label: str
    value: int
    lastWeek: Optional[int] = None

class ZoneContribution(BaseModel):
    label: str
    value: float
    tone: str

class ZoneAlertSummary(BaseModel):
    id: int
    time: str
    title: str
    camera: str
    severity: str

class ZoneItem(BaseModel):
    id: str
    name: str
    status: str       # 'normal', 'elevated', 'critical'
    tier: str         # 'Green', 'Yellow', 'Red'
    alerts: int
    updatedAt: str
    score: float
    zone_code: Optional[str] = None
    state_code: Optional[str] = "MH"
    city: Optional[str] = "Mumbai"
    police_zone: Optional[str] = "TO_VERIFY"
    division: Optional[str] = "TO_VERIFY"
    police_station: Optional[str] = "TO_VERIFY"
    locality: Optional[str] = None
    landmark: Optional[str] = None
    zone_type: Optional[str] = None
    display_name: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    active: Optional[bool] = True

class ZoneDetail(BaseModel):
    id: str
    name: str
    threatScore: float
    tier: str
    status: str
    modelVersion: str
    signals: List[ZoneSignal]
    scoreHistory: List[float]
    alerts: List[ZoneAlertSummary]
    contributions: List[ZoneContribution]
    zone_code: Optional[str] = None
    state_code: Optional[str] = "MH"
    city: Optional[str] = "Mumbai"
    police_zone: Optional[str] = "TO_VERIFY"
    division: Optional[str] = "TO_VERIFY"
    police_station: Optional[str] = "TO_VERIFY"
    locality: Optional[str] = None
    landmark: Optional[str] = None
    zone_type: Optional[str] = None
    display_name: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    active: Optional[bool] = True

class ZoneConfigCreate(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    base_risk: Optional[float] = 0.10

class ZonePredictionResponse(BaseModel):
    zoneId: str
    zoneName: str
    composite: float
    confidence: int
    horizonMinutes: int
    generatedAt: str
    signals: List[ZoneSignal]
    contributions: List[ZoneContribution]
    eventActive: bool
    eventTitle: Optional[str] = None
