"""
Scoring Engine for Stage-2 Zone Threat Prediction.
Implements:
- Nowcast: 1 - exp(-sum(w_s * exp(-dt/tau))) over alerts in last 30m (tau=15m)
- Live adaptation: m = (live_alerts_30d + 5) / (expected_30d + 5) clamped to [0.5, 2.0], active if >= 10 alerts
- Carryover (per type, weapon & violence): evidence from live alerts decays over days.
    carryover_t(T) = 1 - exp( - SUM( severity_weight * 0.5 ** ((T - alert_ts) / half_life_t) ) )
    computed over the last (carryover_lookback_half_lives * half_life_t) days at the TARGET time T,
    so future-date forecasts apply carryover with the alert age AT THE TARGET TIME.
- Forecast per type: component_t = max( min(1, final_idx_t / idx95_t), carryover_t )
- Forecast: 0.5 * component_weapon + 0.5 * component_violence
- Threat score: 0.6 * forecast + 0.4 * nowcast
- Tier: Red >= 0.66, Yellow >= 0.33, else Green
- Day floor (default ON, configurable): any weapon/violence alert of severity Warning or higher
  on the target IST day keeps the tier at least Yellow until the end of that IST day.
- Human-confirmed Danger alert override: minimum Red for 30m (existing behaviour kept)
- Hysteresis: upgrade immediate, downgrade after 2 consecutive cycles below (threshold - 0.05)
- Face match: confirmed human matches in last 24h: 0=Low, 1=Medium, 2+=High (pure nowcast;
  no forecast percentage, no multi-day carryover -> shortest effect, 24h)
- Event: dashboard note only, never down-weights weapon/violence

Carryover half-lives are CONFIGURED POLICY for preparedness (weapon 7d > violence 3d, giving the
required persistence ordering Weapon > Violence > Face), not statistically learned from data.
"""

import math
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import or_, func

from app.config import settings
from app.db.models import Alert, Zone, SystemSetting, Event, HistoricalIncident
from app.prediction.model import BaseThreatModel, load_model_artifact
from app.prediction.timeutil import now_ist, to_ist

IST = ZoneInfo("Asia/Kolkata")
logger = logging.getLogger("app.prediction.scoring")

CARRYOVER_TYPES = ("weapon", "violence")


class ThreatScoringEngine:
    def __init__(self):
        # Default settings; can be overridden from SystemSetting table
        self.tau_minutes = 15.0
        self.nowcast_window_minutes = 30.0
        self.red_threshold = settings.RED_TIER_THRESHOLD  # 0.66
        self.yellow_threshold = settings.YELLOW_TIER_THRESHOLD  # 0.33
        self.hysteresis_margin = 0.05
        self.type_thresholds = {
            "weapon": {"medium": 1.15, "high": 1.50},
            "violence": {"medium": 1.15, "high": 1.50},
        }
        self.severity_weights = {
            "danger": 1.0,
            "warning": 0.7,
            "caution": 0.4,
            "observe": 0.15,
        }
        # Carryover policy defaults (configurable via SystemSetting / PUT /settings).
        # Policy, not learned: weapon evidence persists longer than violence.
        self.weapon_half_life_days = 7.0
        self.violence_half_life_days = 3.0
        self.carryover_lookback_half_lives = 3.0
        self.day_floor_enabled = True
        # Hysteresis tracking: zone_id -> consecutive cycles below threshold
        self._downgrade_cycles: Dict[str, Dict[str, int]] = {}
        # A "cycle" is the scheduler interval (60 s). Reads (GET) must not advance the
        # downgrade counter, so each zone/key remembers when it last advanced.
        self.hysteresis_cycle_seconds = 60.0
        self._downgrade_last_advance: Dict[str, Dict[str, datetime]] = {}

    def half_life_days_for(self, incident_type: str) -> float:
        return self.weapon_half_life_days if incident_type == "weapon" else self.violence_half_life_days

    def get_settings(self, db: Session) -> None:
        """Refresh configurable thresholds from SystemSetting table if available."""
        try:
            settings_rows = db.query(SystemSetting).all()
            for row in settings_rows:
                k, v = row.key, row.value
                if k == "red_tier_threshold":
                    self.red_threshold = float(v)
                elif k == "yellow_tier_threshold":
                    self.yellow_threshold = float(v)
                elif k == "weapon_threshold":
                    pass
                elif k in {"weapon_medium_threshold", "weapon_high_threshold", "violence_medium_threshold", "violence_high_threshold"}:
                    incident_type, level = k.rsplit("_", 1)
                    self.type_thresholds[incident_type][level] = float(v)
                elif k == "weapon_half_life_days":
                    self.weapon_half_life_days = max(0.0, float(v))
                elif k == "violence_half_life_days":
                    self.violence_half_life_days = max(0.0, float(v))
                elif k == "carryover_lookback_half_lives":
                    self.carryover_lookback_half_lives = max(1.0, float(v))
                elif k == "day_floor_enabled":
                    self.day_floor_enabled = str(v).strip().lower() in ("1", "true", "yes", "on")
        except Exception:
            logger.exception("Could not refresh prediction settings")

    def level_for_type(self, index_val: float, incident_type: str, data_basis: str) -> str:
        if data_basis == "pilot_no_signal":
            return "Low"
        thresholds = self.type_thresholds[incident_type]
        if index_val >= thresholds["high"]:
            return "High"
        if index_val >= thresholds["medium"]:
            return "Medium"
        return "Low"

    def compute_nowcast(self, alerts_last_30m: List[Alert], ref_time: datetime) -> Tuple[float, List[Dict[str, Any]], bool]:
        """
        nowcast = 1 - exp(-sum(severity_weight * exp(-dt / tau)))
        Returns (nowcast_score, counted_alerts_with_ages, has_confirmed_danger_override)
        """
        impact_sum = 0.0
        counted_alerts = []
        has_confirmed_danger = False

        for a in alerts_last_30m:
            # Timestamp normalization
            a_ts = a.timestamp
            if a_ts.tzinfo is None:
                # Interpret naive as UTC or local, compute dt in seconds
                dt_sec = max(0.0, (ref_time.replace(tzinfo=None) - a_ts).total_seconds())
            else:
                dt_sec = max(0.0, (ref_time - a_ts).total_seconds())

            age_min = dt_sec / 60.0
            if age_min > self.nowcast_window_minutes:
                continue

            sev = (a.severity or "observe").lower()
            w_s = self.severity_weights.get(sev, 0.15)
            decay = math.exp(-age_min / self.tau_minutes)
            term = w_s * decay
            impact_sum += term

            counted_alerts.append({
                "id": a.id,
                "type": a.type,
                "severity": sev,
                "confidence": a.confidence,
                "age_minutes": round(age_min, 1),
                "decayed_weight": round(term, 3),
                "human_confirmed": bool(a.human_confirmed),
            })

            # Check human-confirmed Danger alert in last 30 min
            if sev == "danger" and a.human_confirmed:
                has_confirmed_danger = True

        nowcast = 1.0 - math.exp(-impact_sum)
        return float(min(1.0, max(0.0, nowcast))), counted_alerts, has_confirmed_danger

    def compute_live_adaptation_multiplier(
        self,
        db: Session,
        zone_id: str,
        incident_type: str,
        ref_time: datetime,
        expected_30d: Optional[float] = None,
    ) -> float:
        """
        m = (live_alerts_30d + 5) / (expected_30d + 5), clipped to [0.5, 2.0];
        m = 1.0 until zone has 10+ live alerts.
        """
        since_30d = ref_time - timedelta(days=30)
        naive_since = since_30d.replace(tzinfo=None)

        type_match = "weapon" if incident_type == "weapon" else "violence"

        # The activation threshold is based on qualifying alerts for this type.
        qualifying_live_alerts_30d = db.query(Alert).filter(
            Alert.zone_id == zone_id,
            Alert.timestamp >= naive_since,
            Alert.timestamp <= ref_time.replace(tzinfo=None),
            Alert.type.ilike(f"%{type_match}%"),
        ).count()

        if qualifying_live_alerts_30d < 10:
            return 1.0

        if expected_30d is None:
            expected_30d = db.query(HistoricalIncident).filter(
                HistoricalIncident.zone_id == zone_id,
                HistoricalIncident.type == incident_type,
                HistoricalIncident.ts >= naive_since,
                HistoricalIncident.ts <= ref_time.replace(tzinfo=None),
            ).count()

        raw_m = (qualifying_live_alerts_30d + 5.0) / (float(expected_30d) + 5.0)
        return float(max(0.5, min(2.0, raw_m)))

    def compute_face_match_level(self, db: Session, zone_id: str, ref_time: datetime) -> Tuple[str, int]:
        """
        Face_match is NOT ML-predicted.
        Level determined from live confirmed human matches in the last 24 hours:
        0 Low, 1 Medium, 2+ High. Pure nowcast only.
        """
        since_24h = ref_time - timedelta(hours=24)
        naive_since = since_24h.replace(tzinfo=None)

        confirmed_matches = db.query(Alert).filter(
            Alert.zone_id == zone_id,
            Alert.timestamp >= naive_since,
            Alert.type.ilike("%face%"),
            Alert.human_confirmed == True
        ).count()

        if confirmed_matches >= 2:
            level = "High"
        elif confirmed_matches == 1:
            level = "Medium"
        else:
            level = "Low"

        return level, confirmed_matches

    def compute_carryover(
        self,
        db: Session,
        zone_id: str,
        incident_type: str,
        target_time: datetime,
        half_life_days: Optional[float] = None,
        lookback_half_lives: Optional[float] = None,
    ) -> Tuple[float, List[Dict[str, Any]]]:
        """
        Multi-day evidence carryover for one incident type at the TARGET time T:

            carryover_t(T) = 1 - exp( - SUM( severity_weight * 0.5 ** ((T - alert_ts) / half_life_t) ) )

        over all live alerts of this zone and type in the last
        (lookback_half_lives * half_life_t) days, evaluated with the alert age
        measured AT THE TARGET TIME (so a future forecast decays consistently).

        Returns (carryover_value, counted_alerts) where counted_alerts carries the
        alert id, type, severity, IST timestamp, and age for explainability.
        """
        if half_life_days is None:
            half_life_days = self.half_life_days_for(incident_type)
        if lookback_half_lives is None:
            lookback_half_lives = self.carryover_lookback_half_lives

        if half_life_days <= 0:
            return 0.0, []

        target_naive = target_time.replace(tzinfo=None)
        since = target_naive - timedelta(days=lookback_half_lives * half_life_days)
        type_match = "weapon" if incident_type == "weapon" else "violence"

        alerts = db.query(Alert).filter(
            Alert.zone_id == zone_id,
            Alert.timestamp >= since,
            Alert.timestamp <= target_naive,
            Alert.type.ilike(f"%{type_match}%"),
        ).all()

        evidence_sum = 0.0
        counted_alerts: List[Dict[str, Any]] = []
        for a in alerts:
            a_ts = a.timestamp
            if a_ts.tzinfo is None:
                age_sec = max(0.0, (target_naive - a_ts).total_seconds())
            else:
                age_sec = max(0.0, (to_ist(target_time) - to_ist(a_ts)).total_seconds())
            age_days = age_sec / 86400.0
            sev = (a.severity or "observe").lower()
            w_s = self.severity_weights.get(sev, 0.15)
            term = w_s * (0.5 ** (age_days / half_life_days))
            evidence_sum += term
            counted_alerts.append({
                "id": a.id,
                "type": a.type,
                "severity": sev,
                "age_days": round(age_days, 3),
                "age_hours": round(age_sec / 3600.0, 2),
                "ist_time": to_ist(a_ts).strftime("%Y-%m-%d %H:%M IST"),
                "weighted_term": round(term, 4),
                "human_confirmed": bool(a.human_confirmed),
                "camera_id": a.camera_id,
            })

        carryover = 1.0 - math.exp(-evidence_sum)
        return float(min(1.0, max(0.0, carryover))), counted_alerts

    def component_level(self, component: float, incident_type: str, data_basis: str, idx95: float, carryover_dominant: bool) -> str:
        """
        Per-type High/Medium/Low derived from component_t, mapped consistently to the
        existing absolute index thresholds (High >= 1.5, Medium >= 1.15 on the index scale).

        Mapping: component_t lives on the normalized scale component = index / idx95, so the
        index thresholds map to component thresholds 1.15 / idx95 and 1.5 / idx95; equivalently
        the effective index = component_t * idx95_t is compared against 1.15 / 1.5. When the
        carryover dominates the component (carryover_dominant=True) the level reflects carried
        evidence even if the temporal prior alone would be below Medium.
        """
        effective_index = component * max(0.5, idx95)
        if carryover_dominant or data_basis != "pilot_no_signal":
            thresholds = self.type_thresholds[incident_type]
            if effective_index >= thresholds["high"]:
                return "High"
            if effective_index >= thresholds["medium"]:
                return "Medium"
            return "Low"
        return "Low"

    def check_day_floor(self, db: Session, zone_id: str, target_time: datetime) -> Tuple[bool, int]:
        """
        Day floor (default ON): if the zone has any weapon/violence alert of severity
        Warning or higher earlier on the target IST day, the tier is at least Yellow
        until the end of that IST day. Returns (floor_active, matching_alert_count).
        """
        if not self.day_floor_enabled:
            return False, 0

        target_ist = to_ist(target_time)
        day_start = target_ist.replace(hour=0, minute=0, second=0, microsecond=0)
        day_start_naive = day_start.replace(tzinfo=None)
        target_naive = target_ist.replace(tzinfo=None)

        count = db.query(Alert).filter(
            Alert.zone_id == zone_id,
            Alert.timestamp >= day_start_naive,
            Alert.timestamp <= target_naive,
            func.lower(Alert.severity).in_(["warning", "danger"]),
            or_(Alert.type.ilike("%weapon%"), Alert.type.ilike("%violence%")),
        ).count()
        return count > 0, count

    def _reset_downgrade(self, zone_id: str) -> None:
        self._downgrade_cycles[zone_id] = {}
        self._downgrade_last_advance[zone_id] = {}

    def _advance_downgrade(self, zone_id: str, key: str, ref_time: datetime) -> int:
        """
        Increment a downgrade counter at most once per scheduler cycle (60 s).
        Repeated GETs inside the same cycle return the current count unchanged.
        """
        counts = self._downgrade_cycles.setdefault(zone_id, {})
        last_advance = self._downgrade_last_advance.setdefault(zone_id, {})
        previous = last_advance.get(key)
        if previous is not None:
            elapsed = (ref_time - previous).total_seconds()
            if 0 <= elapsed < self.hysteresis_cycle_seconds:
                return counts.get(key, 0)
        counts[key] = counts.get(key, 0) + 1
        last_advance[key] = ref_time
        return counts[key]

    def apply_hysteresis(
        self,
        zone_id: str,
        current_tier: str,
        candidate_tier: str,
        raw_score: float,
        ref_time: Optional[datetime] = None,
    ) -> str:
        """
        Hysteresis:
        - Upgrades immediate (Green -> Yellow, Yellow -> Red).
        - Downgrade only after 2 consecutive cycles below (threshold - 0.05).
          A cycle is the 60 s scheduler interval: read-only GETs cannot advance it.
        """
        ref_time = to_ist(ref_time or now_ist())
        tier_ranks = {"Green": 1, "Yellow": 2, "Red": 3}
        current_rank = tier_ranks.get(current_tier, 1)
        candidate_rank = tier_ranks.get(candidate_tier, 1)

        if candidate_rank > current_rank:
            # Immediate upgrade
            self._reset_downgrade(zone_id)
            return candidate_tier

        if candidate_rank == current_rank:
            # Reset counters
            self._reset_downgrade(zone_id)
            return current_tier

        # Downgrade requested: check margin
        zone_counts = self._downgrade_cycles.setdefault(zone_id, {})

        if current_tier == "Red":
            threshold_target = self.red_threshold - self.hysteresis_margin
            if raw_score < threshold_target:
                count = self._advance_downgrade(zone_id, "Red_to_lower", ref_time)
                if count >= 2:
                    # Downgrade confirmed
                    zone_counts["Red_to_lower"] = 0
                    self._downgrade_last_advance.setdefault(zone_id, {}).pop("Red_to_lower", None)
                    # Check if also below Yellow threshold
                    if raw_score < (self.yellow_threshold - self.hysteresis_margin):
                        return "Green"
                    return "Yellow"
                return "Red"
            else:
                # Above margin, reset counter
                zone_counts["Red_to_lower"] = 0
                self._downgrade_last_advance.setdefault(zone_id, {}).pop("Red_to_lower", None)
                return "Red"

        elif current_tier == "Yellow":
            threshold_target = self.yellow_threshold - self.hysteresis_margin
            if raw_score < threshold_target:
                count = self._advance_downgrade(zone_id, "Yellow_to_Green", ref_time)
                if count >= 2:
                    zone_counts["Yellow_to_Green"] = 0
                    self._downgrade_last_advance.setdefault(zone_id, {}).pop("Yellow_to_Green", None)
                    return "Green"
                return "Yellow"
            else:
                zone_counts["Yellow_to_Green"] = 0
                self._downgrade_last_advance.setdefault(zone_id, {}).pop("Yellow_to_Green", None)
                return "Yellow"

        return candidate_tier

    def evaluate_zone(
        self,
        db: Session,
        zone: Zone,
        target_time: Optional[datetime] = None,
        weapon_model: Optional[BaseThreatModel] = None,
        violence_model: Optional[BaseThreatModel] = None,
    ) -> Dict[str, Any]:
        """
        Evaluates full threat metrics for a zone at target_time.
        Combines NOWCAST and FORECAST with live adaptation and confirmed danger override.
        """
        self.get_settings(db)
        calc_dt = to_ist(target_time or now_ist())

        # 1. Models
        w_model = weapon_model or load_model_artifact("weapon")
        v_model = violence_model or load_model_artifact("violence")

        # Temporal features
        hour = calc_dt.hour
        dow = calc_dt.weekday()
        month = calc_dt.month

        # ML Forecast Base Indices
        idx_w = w_model.predict_index(hour, dow, month)
        idx_v = v_model.predict_index(hour, dow, month)

        # Live Adaptation Multiplier
        m_w = self.compute_live_adaptation_multiplier(db, zone.id, "weapon", calc_dt)
        m_v = self.compute_live_adaptation_multiplier(db, zone.id, "violence", calc_dt)

        final_idx_w = idx_w * m_w
        final_idx_v = idx_v * m_v

        # Forecast formula with per-type carryover:
        #   component_t = max( min(1, final_idx_t / idx95_t), carryover_t )
        #   forecast    = 0.5 * component_weapon + 0.5 * component_violence
        idx95_w = max(0.5, getattr(w_model, "idx95", 2.0))
        idx95_v = max(0.5, getattr(v_model, "idx95", 2.0))

        carry_w, carry_alerts_w = self.compute_carryover(db, zone.id, "weapon", calc_dt, self.weapon_half_life_days, self.carryover_lookback_half_lives)
        carry_v, carry_alerts_v = self.compute_carryover(db, zone.id, "violence", calc_dt, self.violence_half_life_days, self.carryover_lookback_half_lives)

        comp_w_raw = min(1.0, final_idx_w / idx95_w)
        comp_v_raw = min(1.0, final_idx_v / idx95_v)
        comp_w = max(comp_w_raw, carry_w)
        comp_v = max(comp_v_raw, carry_v)

        forecast = 0.5 * comp_w + 0.5 * comp_v
        forecast = float(max(0.0, min(1.0, forecast)))

        # Levels per type reflect component_t (carryover-aware)
        level_w = self.component_level(comp_w, "weapon", getattr(w_model, "data_basis", ""), idx95_w, carry_w > comp_w_raw)
        level_v = self.component_level(comp_v, "violence", getattr(v_model, "data_basis", ""), idx95_v, carry_v > comp_v_raw)

        # 2. Nowcast from alerts in last 30 minutes
        cutoff_30m = (calc_dt - timedelta(minutes=self.nowcast_window_minutes)).replace(tzinfo=None)
        recent_alerts = db.query(Alert).filter(
            Alert.zone_id == zone.id,
            Alert.timestamp >= cutoff_30m,
            Alert.timestamp <= calc_dt.replace(tzinfo=None)
        ).all()

        nowcast, counted_alerts, has_confirmed_danger = self.compute_nowcast(recent_alerts, calc_dt)

        # 2b. Day floor check: any Warning+ weapon/violence alert earlier on this IST day
        day_floor_active, day_floor_alert_count = self.check_day_floor(db, zone.id, calc_dt)

        # 3. Composite Threat Score: 0.6 * forecast + 0.4 * nowcast
        raw_threat_score = 0.6 * forecast + 0.4 * nowcast

        # 4. Tier: human-confirmed Danger override (weapon Danger -> Red, existing behaviour),
        #    then Red/Yellow/Green thresholds, then day floor (>= Yellow until end of IST day).
        danger_override_active = bool(getattr(zone, "danger_override_active", False))
        if has_confirmed_danger or danger_override_active:
            candidate_tier = "Red"
            threat_score = max(self.red_threshold, raw_threat_score)
        else:
            if raw_threat_score >= self.red_threshold:
                candidate_tier = "Red"
            elif raw_threat_score >= self.yellow_threshold:
                candidate_tier = "Yellow"
            else:
                candidate_tier = "Green"
            if day_floor_active and candidate_tier == "Green":
                candidate_tier = "Yellow"
            threat_score = raw_threat_score

        # 5. Hysteresis on tier
        current_tier = zone.tier or "Green"
        effective_tier = self.apply_hysteresis(zone.id, current_tier, candidate_tier, threat_score, calc_dt)

        # 6. Face match level (nowcast only, 0 Low, 1 Medium, 2+ High)
        level_face, confirmed_faces_count = self.compute_face_match_level(db, zone.id, calc_dt)

        # 7. Scheduled Event context (Note only, NEVER downweights threat)
        naive_calc = calc_dt.replace(tzinfo=None)
        event = db.query(Event).filter(
            Event.zone_id == zone.id,
            Event.start <= naive_calc,
            Event.end >= naive_calc
        ).first()
        event_active = event is not None
        event_title = event.title if event else None

        # Format signal percentages for UI compatibility
        def to_pct(norm_val: float) -> int:
            return int(round(max(5.0, min(99.0, norm_val * 100.0))))

        weapon_pct = to_pct(comp_w)
        violence_pct = to_pct(comp_v)
        face_pct = 85 if level_face == "High" else (55 if level_face == "Medium" else 20)

        signals_breakdown = [
            {"id": "weapon", "label": "Weapon", "value": weapon_pct, "level": level_w, "final_index": round(final_idx_w, 2), "multiplier": round(m_w, 2),
             "idx95": round(idx95_w, 2), "component": round(comp_w, 3), "carryover": round(carry_w, 3),
             "carryover_alerts_count": len(carry_alerts_w), "carryover_alerts": carry_alerts_w,
             "half_life_days": self.weapon_half_life_days},
            {"id": "violence", "label": "Violence", "value": violence_pct, "level": level_v, "final_index": round(final_idx_v, 2), "multiplier": round(m_v, 2),
             "idx95": round(idx95_v, 2), "component": round(comp_v, 3), "carryover": round(carry_v, 3),
             "carryover_alerts_count": len(carry_alerts_v), "carryover_alerts": carry_alerts_v,
             "half_life_days": self.violence_half_life_days},
            {"id": "face", "label": "Face match", "value": face_pct, "level": level_face, "confirmed_24h": confirmed_faces_count},
        ]

        # Status code mapping
        status_map = {"Red": "critical", "Yellow": "elevated", "Green": "normal"}
        status_code = status_map.get(effective_tier, "normal")

        carryover_summary = {
            "weapon": {
                "carryover": round(carry_w, 3),
                "half_life_days": self.weapon_half_life_days,
                "component": round(comp_w, 3),
                "level": level_w,
                "alerts_counted": carry_alerts_w,
            },
            "violence": {
                "carryover": round(carry_v, 3),
                "half_life_days": self.violence_half_life_days,
                "component": round(comp_v, 3),
                "level": level_v,
                "alerts_counted": carry_alerts_v,
            },
        }

        return {
            "zoneId": zone.id,
            "zoneCode": zone.zone_code or zone.id,
            "zoneName": zone.name,
            "displayName": zone.display_name or zone.name,
            "threatScore": round(threat_score, 2),
            "tier": effective_tier,
            "status": status_code,
            "nowcast": round(nowcast, 3),
            "forecast": round(forecast, 3),
            "components": {
                "weapon": {"component": round(comp_w, 3), "temporal": round(comp_w_raw, 3), "carryover": round(carry_w, 3),
                           "final_index": round(final_idx_w, 2), "idx95": round(idx95_w, 2), "multiplier": round(m_w, 2),
                           "level": level_w, "half_life_days": self.weapon_half_life_days},
                "violence": {"component": round(comp_v, 3), "temporal": round(comp_v_raw, 3), "carryover": round(carry_v, 3),
                             "final_index": round(final_idx_v, 2), "idx95": round(idx95_v, 2), "multiplier": round(m_v, 2),
                             "level": level_v, "half_life_days": self.violence_half_life_days},
            },
            "carryover": carryover_summary,
            "dayFloorActive": day_floor_active,
            "dayFloorAlertCount": day_floor_alert_count,
            "hasConfirmedDangerOverride": has_confirmed_danger or danger_override_active,
            "dataBasis": getattr(w_model, "data_basis", "chicago_temporal_non_geographic"),
            "modelVersion": f"{getattr(w_model, 'version', 'v1.0')}|{getattr(v_model, 'version', 'v1.0')}",
            "signals": signals_breakdown,
            "countedAlerts": counted_alerts,
            "eventActive": event_active,
            "eventTitle": event_title,
            "calculatedAt": calc_dt.isoformat(),
        }

scoring_engine = ThreatScoringEngine()
