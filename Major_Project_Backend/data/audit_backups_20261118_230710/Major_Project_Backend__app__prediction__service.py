"""
Runtime Prediction Service and Scheduler.
Runs every 60 seconds across all active surveillance zones:
- Evaluates nowcast and forecast models
- Writes to predictions table and zone_threat_history
- Broadcasts tier updates over WebSocket on change, and full snapshot every 5 min
- Loads model artifacts once at startup with cold-start fallback
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, text

from app.config import settings
from app.db.models import Zone, PredictionRecord, ZoneThreatHistory
from app.prediction.model import BaseThreatModel, load_model_artifact, FlatPriorModel
from app.prediction.scoring import scoring_engine
from app.prediction.explain import build_explanation
from app.utils.notifier import ws_manager
from app.prediction.timeutil import now_ist, to_ist

logger = logging.getLogger("app.prediction.service")
class PredictionService:
    def __init__(self):
        self.weapon_model: Optional[BaseThreatModel] = None
        self.violence_model: Optional[BaseThreatModel] = None
        self.cycle_count: int = 0
        self.last_run_ist: Optional[datetime] = None

    def initialize_models(self) -> None:
        """Load models once at startup with cold-start safety."""
        try:
            self.weapon_model = load_model_artifact("weapon")
            logger.info(f"Loaded weapon prediction model: {self.weapon_model.version} (basis: {self.weapon_model.data_basis})")
        except Exception as e:
            logger.warning(f"Cold-start: fallback to flat prior for weapon: {e}")
            self.weapon_model = FlatPriorModel(incident_type="weapon", version="cold-start-fallback", data_basis="chicago_temporal_non_geographic")

        try:
            self.violence_model = load_model_artifact("violence")
            logger.info(f"Loaded violence prediction model: {self.violence_model.version} (basis: {self.violence_model.data_basis})")
        except Exception as e:
            logger.warning(f"Cold-start: fallback to flat prior for violence: {e}")
            self.violence_model = FlatPriorModel(incident_type="violence", version="cold-start-fallback", data_basis="chicago_temporal_non_geographic")

    def run_cycle(self, db: Session) -> Dict[str, Any]:
        """
        Executes one evaluation cycle across all active zones.
        Writes predictions & history; emits WebSocket events on tier changes;
        pushes full snapshot every 5 minutes (every 5 cycles).
        """
        if self.weapon_model is None or self.violence_model is None:
            self.initialize_models()

        # Acquire the SQLite write lock up front. Under WAL, a transaction that reads
        # first and writes later can fail with 'database is locked' when another
        # connection commits in between; BEGIN IMMEDIATE avoids that upgrade entirely.
        if db.bind is not None and db.bind.dialect.name == "sqlite":
            try:
                db.rollback()
                db.execute(text("BEGIN IMMEDIATE"))
            except Exception:
                logger.debug("Could not start an immediate transaction", exc_info=True)

        now = now_ist()
        self.cycle_count += 1
        self.last_run_ist = now

        # Query all active zones
        active_zones = db.query(Zone).filter(Zone.active == True).all()
        tier_changes = []
        all_zone_updates = []

        target_start = now
        target_end = now + timedelta(minutes=60)

        for zone in active_zones:
            old_tier = zone.tier or "Green"
            try:
                with db.begin_nested():
                    res, zone_update_payload = self.persist_zone_prediction(
                        db=db,
                        zone=zone,
                        target_time=now,
                        target_start=target_start,
                        target_end=target_end,
                    )
                all_zone_updates.append(zone_update_payload)
            except Exception:
                logger.exception("Prediction cycle failed for zone %s", zone.id)
                continue

            # Check if tier changed
            if old_tier != res["tier"]:
                tier_changes.append({
                    "zone_id": zone.id,
                    "zone_name": zone.name,
                    "old_tier": old_tier,
                    "new_tier": res["tier"],
                    "score": res["threatScore"],
                    "payload": zone_update_payload,
                })

        db.commit()

        # WebSocket Broadcasting
        # 1. On tier change: push zone_update
        for chg in tier_changes:
            logger.info(f"Zone {chg['zone_id']} tier shifted: {chg['old_tier']} -> {chg['new_tier']} (score={chg['score']})")
            # Push new schema event
            ws_manager.broadcast_sync(chg["payload"])
            # Also push backward-compatible event for existing frontend screens
            ws_manager.broadcast_sync({
                "event": "ZONE_TIER_CHANGED",
                "data": {
                    "zoneId": chg["zone_id"],
                    "zoneName": chg["zone_name"],
                    "oldTier": chg["old_tier"],
                    "newTier": chg["new_tier"],
                    "status": chg["payload"]["status"],
                    "score": chg["score"],
                    "timestamp": chg["payload"]["updated_at"],
                }
            })

        # 2. Full snapshot every 5 minutes (every 5 cycles)
        if self.cycle_count % 5 == 0:
            logger.info("Broadcasting 5-minute full threat snapshot over WebSocket...")
            ws_manager.broadcast_sync({
                "type": "threat_snapshot",
                "cycle": self.cycle_count,
                "zones": all_zone_updates,
                "timestamp": now.strftime("%H:%M:%S"),
            })

        return {
            "cycle": self.cycle_count,
            "processed_zones": len(active_zones),
            "tier_changes_count": len(tier_changes),
            "timestamp": now.isoformat(),
        }

    def persist_zone_prediction(
        self,
        db: Session,
        zone: Zone,
        target_time: Optional[datetime] = None,
        target_start: Optional[datetime] = None,
        target_end: Optional[datetime] = None,
    ):
        """Evaluate and persist one zone without changing the scheduler's scope."""
        if self.weapon_model is None or self.violence_model is None:
            self.initialize_models()

        now_value = to_ist(target_time or now_ist())
        target_start = to_ist(target_start or now_value)
        target_end = to_ist(target_end or (now_value + timedelta(minutes=60)))

        res = scoring_engine.evaluate_zone(
            db=db,
            zone=zone,
            target_time=now_value,
            weapon_model=self.weapon_model,
            violence_model=self.violence_model,
        )
        expl = build_explanation(res, now_value)
        zone.score = res["threatScore"]
        zone.tier = res["tier"]
        zone.updated_at = now_value.replace(tzinfo=None)
        explanation = {
            "summary": expl["summary"],
            "factors": expl["factors"],
            "eventNote": expl["eventNote"],
            "signals": res["signals"],
        }
        signal_map = {signal["id"]: signal for signal in res["signals"]}
        for incident_type in ("weapon", "violence"):
            signal = signal_map[incident_type]
            db.add(PredictionRecord(
                zone_id=zone.id,
                created_at=now_value,
                target_start=target_start,
                target_end=target_end,
                type=incident_type,
                probability=signal["value"] / 100.0,
                level=signal["level"],
                model_version=res["modelVersion"],
                explanation_json={**explanation, "incident_type": incident_type},
                is_forecast=True,
            ))
        db.add(PredictionRecord(
            zone_id=zone.id,
            created_at=now_value,
            target_start=target_start,
            target_end=target_end,
            type="composite",
            probability=res["threatScore"],
            level=self._composite_level(res["threatScore"]),
            model_version=res["modelVersion"],
            explanation_json=explanation,
            is_forecast=True,
        ))
        db.add(ZoneThreatHistory(
            zone_id=zone.id,
            timestamp=now_value,
            score=res["threatScore"],
            tier=res["tier"],
            signals={s["id"]: s["value"] for s in res["signals"]},
        ))

        return res, {
            "type": "zone_update",
            "zone_id": zone.id,
            "zone_code": zone.zone_code or zone.id,
            "tier": res["tier"],
            "score": res["threatScore"],
            "likelihoods": {s["id"]: s["value"] for s in res["signals"]},
            "status": res["status"],
            "updated_at": now_value.strftime("%H:%M:%S"),
        }

    def _composite_level(self, score: float) -> str:
        """Map composite score to a level using the configured tier thresholds."""
        if score >= scoring_engine.red_threshold:
            return "High"
        if score >= scoring_engine.yellow_threshold:
            return "Medium"
        return "Low"

    def prediction_covers(self, db: Session, zone_id: str, start: datetime, end: datetime) -> bool:
        cutoff = now_ist() - timedelta(seconds=3 * settings.THREAT_ENGINE_INTERVAL_SECONDS)
        return db.query(PredictionRecord).filter(
            PredictionRecord.zone_id == zone_id,
            PredictionRecord.type == "composite",
            PredictionRecord.is_forecast == True,
            PredictionRecord.created_at >= cutoff,
            PredictionRecord.target_start < end,
            PredictionRecord.target_end > start,
        ).first() is not None

    def predict_for(self, db: Session, zone_id: str, target_time: datetime, window: int = 60):
        zone = db.query(Zone).filter(Zone.id == zone_id).first()
        if not zone:
            raise ValueError(f"Zone '{zone_id}' not found")
        target = to_ist(target_time)
        return self.persist_zone_prediction(
            db,
            zone,
            target_time=target,
            target_start=target,
            target_end=target + timedelta(minutes=window),
        )

prediction_service = PredictionService()
