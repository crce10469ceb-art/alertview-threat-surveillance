from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey, JSON, Index
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.utils.time import now_ist_naive
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


class ISTDateTime(TypeDecorator):
    """Store local IST wall-clock values in SQLite and restore them as IST-aware."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=IST)
        else:
            value = value.astimezone(IST)
        return value.replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=IST) if value is not None and value.tzinfo is None else value

class Camera(Base):
    __tablename__ = "cameras"

    id = Column(String(50), primary_key=True, index=True)  # e.g., 'CAM-C12'
    name = Column(String(100), nullable=False)
    zone_id = Column(String(50), ForeignKey("zones.id"), nullable=False, index=True)
    rtsp_url = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=now_ist_naive)

    zone = relationship("Zone", back_populates="cameras")
    alerts = relationship("Alert", back_populates="camera")
    camera_events = relationship("CameraEvent", back_populates="camera")


class Zone(Base):
    __tablename__ = "zones"

    id = Column(String(50), primary_key=True, index=True)  # e.g., 'A', 'B', 'C' or zone_code
    zone_code = Column(String(50), unique=True, index=True, nullable=True) # e.g. 'MH-MUM-Z04-DADAR-001'
    state_code = Column(String(10), default="MH", nullable=False)
    city = Column(String(50), default="Mumbai", nullable=False)
    police_zone = Column(String(50), default="TO_VERIFY", nullable=False)
    division = Column(String(50), default="TO_VERIFY", nullable=False)
    police_station = Column(String(100), default="TO_VERIFY", nullable=False)
    locality = Column(String(100), nullable=True)
    landmark = Column(String(150), nullable=True)
    zone_type = Column(String(50), default="railway_station", nullable=False) # functional only
    display_name = Column(String(255), nullable=True)
    lat = Column(Float, nullable=True)
    lon = Column(Float, nullable=True)
    active = Column(Boolean, default=True, nullable=False)

    name = Column(String(100), nullable=False)
    description = Column(String(255), nullable=True)
    tier = Column(String(20), default="Green")             # 'Green', 'Yellow', 'Red' (or 'normal', 'elevated', 'critical')
    score = Column(Float, default=0.15)                    # Composite threat score 0.0 - 1.0
    base_risk = Column(Float, default=0.10)
    danger_override_active = Column(Boolean, default=False, nullable=False)
    danger_override_started_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=now_ist_naive)
    updated_at = Column(DateTime, default=now_ist_naive, onupdate=now_ist_naive)

    cameras = relationship("Camera", back_populates="zone")
    alerts = relationship("Alert", back_populates="zone")
    threat_history = relationship("ZoneThreatHistory", back_populates="zone")
    events = relationship("Event", back_populates="zone")
    predictions = relationship("PredictionRecord", back_populates="zone")
    historical_incidents = relationship("HistoricalIncident", back_populates="zone")


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    timestamp = Column(DateTime, default=now_ist_naive, index=True)
    camera_id = Column(String(50), ForeignKey("cameras.id"), nullable=False, index=True)
    zone_id = Column(String(20), ForeignKey("zones.id"), nullable=False, index=True)
    type = Column(String(50), nullable=False)              # 'Weapon', 'Violence', 'Face Match', 'Object', etc.
    severity = Column(String(20), nullable=False, index=True) # 'danger', 'warning', 'caution', 'observe'
    confidence = Column(Float, nullable=False)             # 0 - 100 percentage
    snapshot_path = Column(String(255), nullable=True)
    reviewed = Column(Boolean, default=False, index=True)
    human_confirmed = Column(Boolean, default=False)       # Human-in-loop gate: confirmed suspect/threat
    reviewer_notes = Column(Text, nullable=True)
    rule_name = Column(String(100), nullable=True)
    raw_signals = Column(JSON, nullable=True)

    camera = relationship("Camera", back_populates="alerts")
    zone = relationship("Zone", back_populates="alerts")
    broadcasts = relationship("Broadcast", back_populates="alert")


class CameraEvent(Base):
    __tablename__ = "camera_events"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    event_id = Column(String(100), unique=True, nullable=False, index=True)
    camera_id = Column(String(50), ForeignKey("cameras.id"), nullable=False, index=True)
    zone_id = Column(String(50), ForeignKey("zones.id"), nullable=False, index=True)
    received_at = Column(DateTime, default=now_ist_naive, nullable=False, index=True)
    event_timestamp = Column(DateTime, nullable=True, index=True)
    signals = Column(JSON, nullable=False)
    processed = Column(Boolean, default=False, nullable=False)

    camera = relationship("Camera", back_populates="camera_events")
    zone = relationship("Zone")


class Watchlist(Base):
    __tablename__ = "watchlist"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    person_id = Column(String(50), unique=True, index=True, nullable=False) # e.g. 'WL-8841' or 'P0003'
    name = Column(String(100), nullable=False)
    embedding_ref = Column(String(255), nullable=True)      # Path or key in gallery
    consent_flag = Column(Boolean, default=True)           # Consent status
    status = Column(String(20), default="active")          # 'active', 'review', 'inactive'
    enrolled_on = Column(String(50), nullable=True)
    last_match = Column(String(50), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=now_ist_naive)


class ZoneThreatHistory(Base):
    __tablename__ = "zone_threat_history"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    zone_id = Column(String(20), ForeignKey("zones.id"), nullable=False, index=True)
    timestamp = Column(ISTDateTime, default=now_ist_naive, index=True)
    score = Column(Float, nullable=False)                  # 0.0 - 1.0
    tier = Column(String(20), nullable=False)              # 'Red', 'Yellow', 'Green'
    signals = Column(JSON, nullable=True)                  # Breakdown of per-incident likelihoods

    zone = relationship("Zone", back_populates="threat_history")


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    zone_id = Column(String(20), ForeignKey("zones.id"), nullable=False, index=True)
    title = Column(String(150), nullable=False)
    start = Column(DateTime, nullable=False, index=True)
    end = Column(DateTime, nullable=False, index=True)
    source = Column(String(100), default="Operations Calendar")
    factor = Column(Float, default=0.30)                   # 0.3 down-weighting multiplier when event is active

    zone = relationship("Zone", back_populates="events")


class Feedback(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    prediction_id = Column(String(50), index=True, nullable=False) # e.g. 'P-001'
    zone_id = Column(String(20), ForeignKey("zones.id"), nullable=False)
    incident_type = Column(String(50), nullable=True)
    probability = Column(Float, nullable=True)
    window_start = Column(String(20), nullable=True)
    window_end = Column(String(20), nullable=True)
    confirmed_bool = Column(Boolean, nullable=True)        # True = Confirmed incident occurred, False = False alarm
    reviewer_notes = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=now_ist_naive)


class Broadcast(Base):
    __tablename__ = "broadcasts"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    alert_id = Column(Integer, ForeignKey("alerts.id"), nullable=True, index=True)
    channel = Column(String(50), default="telegram")       # 'telegram', 'sms', 'radio'
    message = Column(Text, nullable=False)
    sent_at = Column(DateTime, default=now_ist_naive)
    status = Column(String(20), default="sent")            # 'sent', 'failed', 'simulated'
    response_meta = Column(JSON, nullable=True)

    alert = relationship("Alert", back_populates="broadcasts")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    user = Column(String(100), default="Security Operator")
    action = Column(String(100), nullable=False)
    timestamp = Column(DateTime, default=now_ist_naive, index=True)
    details = Column(JSON, nullable=True)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key = Column(String(100), primary_key=True, index=True)
    value = Column(String(255), nullable=False)
    updated_at = Column(DateTime, default=now_ist_naive, onupdate=now_ist_naive)


class HistoricalIncident(Base):
    __tablename__ = "historical_incidents"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    zone_id = Column(String(50), ForeignKey("zones.id"), nullable=True, index=True)
    ts = Column(DateTime, nullable=False, index=True)  # Asia/Kolkata aware or UTC
    type = Column(String(50), nullable=False, index=True)  # 'weapon', 'violence'
    severity = Column(String(20), nullable=False)  # 'danger', 'warning', 'caution', 'observe'
    source = Column(String(50), nullable=False, default="official_import")  # 'synthetic'|'imported'|'live'|'official_import'

    zone = relationship("Zone", back_populates="historical_incidents")

    __table_args__ = (
        Index("idx_hist_incidents_zone_ts", "zone_id", "ts"),
    )


class PredictionRecord(Base):
    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    zone_id = Column(String(50), ForeignKey("zones.id"), nullable=False, index=True)
    created_at = Column(ISTDateTime, default=now_ist_naive, nullable=False, index=True)
    target_start = Column(ISTDateTime, nullable=False)
    target_end = Column(ISTDateTime, nullable=False)
    type = Column(String(50), nullable=False)  # 'weapon', 'violence', 'face_match', 'composite'
    probability = Column(Float, nullable=False)
    level = Column(String(20), nullable=False)  # 'Low', 'Medium', 'High'
    model_version = Column(String(50), nullable=False)
    explanation_json = Column(JSON, nullable=True)
    is_forecast = Column(Boolean, default=True, nullable=False)

    zone = relationship("Zone", back_populates="predictions")

    __table_args__ = (
        Index("idx_predictions_zone_created", "zone_id", "created_at"),
    )


class ModelRegistry(Base):
    __tablename__ = "model_registry"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    model_name = Column(String(100), nullable=False)
    version = Column(String(50), nullable=False)
    incident_type = Column(String(50), nullable=False)
    metrics_json = Column(JSON, nullable=True)
    status = Column(String(20), default="champion", nullable=False)  # 'champion', 'challenger', 'retired'
    data_basis = Column(String(50), default="chicago_temporal_non_geographic", nullable=False)
    created_at = Column(DateTime, default=now_ist_naive, nullable=False)
