"""
Thin entry point wrapping Stage-2 Zone Threat Prediction Engine.
Preserves backward compatibility for existing imports and tests.
"""

import logging
from datetime import datetime
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from app.db.models import Zone
from app.prediction.scoring import scoring_engine
from app.prediction.service import prediction_service
from app.prediction.explain import build_explanation
from app.prediction.timeutil import now_ist

logger = logging.getLogger("app.threat_engine")

class ZoneThreatEngine:
    """
    Thin proxy delegating all threat scoring, nowcast/forecast calculations,
    and periodic updates to app.prediction package.
    """

    def __init__(self):
        self.red_threshold = scoring_engine.red_threshold
        self.yellow_threshold = scoring_engine.yellow_threshold

    def get_tier(self, score: float) -> str:
        if score >= self.red_threshold:
            return "Red"
        elif score >= self.yellow_threshold:
            return "Yellow"
        return "Green"

    def get_status_code(self, tier: str) -> str:
        mapping = {"Red": "critical", "Yellow": "elevated", "Green": "normal"}
        return mapping.get(tier, "normal")

    def compute_zone_threat(
        self,
        db: Session,
        zone: Zone,
        target_time: Optional[datetime] = None,
        lookback_hours: int = 4
    ) -> Dict[str, Any]:
        """
        Calculates threat metrics for a single zone delegating to Stage-2 engine.
        Returns dictionary matching frontend contract.
        """
        res = scoring_engine.evaluate_zone(
            db=db,
            zone=zone,
            target_time=target_time,
            weapon_model=prediction_service.weapon_model,
            violence_model=prediction_service.violence_model,
        )

        calc_dt = target_time or now_ist()
        expl = build_explanation(res, calc_dt)

        # Merge contributions for frontend compatibility
        res["contributions"] = expl["factors"]
        res["eventMultiplier"] = 1.0  # event context is dashboard note only
        return res

    def execute_periodic_update(self, db: Session):
        """Delegates periodic 60s pass to prediction_service."""
        return prediction_service.run_cycle(db)

threat_engine = ZoneThreatEngine()
