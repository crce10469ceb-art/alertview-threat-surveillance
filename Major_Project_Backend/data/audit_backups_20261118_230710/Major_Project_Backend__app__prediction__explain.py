"""
Explainability Module for Zone Threat Prediction Engine.
Extracts top factors from temporal features, live alert multiplier, nowcast alerts,
and generates structured factor JSON and operator text.
"""

from typing import Dict, Any, List
from datetime import datetime

DOW_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _is_flat_prior(evaluation_result: Dict[str, Any]) -> bool:
    """
    True only when the temporal model really carries no learned signal:
    a pilot model with no signal, or a cold-start / flat-prior fallback artifact.
    """
    if evaluation_result.get("dataBasis") == "pilot_no_signal":
        return True
    version = (evaluation_result.get("modelVersion") or "").lower()
    parts = [part.strip() for part in version.split("|") if part.strip()]
    tokens = ("flat", "cold-start", "fallback")
    return bool(parts) and all(any(tok in part for tok in tokens) for part in parts)


def get_day_period(hour: int) -> str:
    if 5 <= hour < 12:
        return "morning"
    elif 12 <= hour < 17:
        return "afternoon"
    elif 17 <= hour < 22:
        return "evening"
    return "night"

def format_age(age_hours: float) -> str:
    """Human-readable age; all times are Asia/Kolkata (IST)."""
    if age_hours < 1.0:
        return f"{int(round(age_hours * 60))} min ago"
    if age_hours < 48.0:
        hours = age_hours
        mins = int(round((hours - int(hours)) * 60))
        return f"{int(hours)} h {mins} m ago" if mins else f"{int(hours)} h ago"
    days = age_hours / 24.0
    return f"{days:.1f} d ago"


def build_explanation(evaluation_result: Dict[str, Any], calc_dt: datetime) -> Dict[str, Any]:
    """
    Builds explanation text and structured contribution factors.
    """
    factors = []
    text_lines = []

    nowcast = evaluation_result.get("nowcast", 0.0)
    forecast = evaluation_result.get("forecast", 0.0)
    data_basis = evaluation_result.get("dataBasis", "chicago_temporal_non_geographic")
    counted_alerts = evaluation_result.get("countedAlerts", [])
    signals = {s["id"]: s for s in evaluation_result.get("signals", [])}

    # 1. Nowcast Alerts Factor
    if counted_alerts:
        alert_desc_list = [f"{a['type']} ({int(a['age_minutes'])}m ago)" for a in counted_alerts[:3]]
        alert_text = f"Live alerts in last 30m ({', '.join(alert_desc_list)})"
        factors.append({
            "feature": "nowcast_live_alerts",
            "contribution": round(nowcast * 0.4, 2),
            "text": alert_text,
            "tone": "danger" if nowcast >= 0.5 else "warning",
            "label": "Recent live alert impact",
            "value": round(nowcast * 0.4, 2),
        })
        text_lines.append(f"{len(counted_alerts)} recent alert(s) in last 30m contribute {nowcast:.2f} to nowcast threat.")
    else:
        factors.append({
            "feature": "nowcast_quiescent",
            "contribution": 0.0,
            "text": "No live alerts detected in zone within last 30 minutes",
            "tone": "ok",
            "label": "Live signal baseline",
            "value": 0.0,
        })

    # 2. Dangerous Override Factor
    if evaluation_result.get("hasConfirmedDangerOverride"):
        factors.append({
            "feature": "confirmed_danger_override",
            "contribution": 1.0,
            "text": "Human-confirmed Danger alert active within 30m: Zone locked to Red tier",
            "tone": "danger",
            "label": "Confirmed danger override",
            "value": 0.66,
        })
        text_lines.append("Human-confirmed danger alert enforces mandatory Red tier lock.")

    # 3. Forecast Factor: Time features & Live Multiplier
    w_sig = signals.get("weapon", {})
    v_sig = signals.get("violence", {})

    w_mult = w_sig.get("multiplier", 1.0)
    v_mult = v_sig.get("multiplier", 1.0)

    dow_str = DOW_NAMES[calc_dt.weekday()]
    period_str = get_day_period(calc_dt.hour)

    if _is_flat_prior(evaluation_result):
        factors.append({
            "feature": "forecast_temporal_prior",
            "contribution": round(forecast * 0.6, 2),
            "text": "no historical time pattern available yet (uniform baseline)",
            "tone": "caution" if forecast >= 0.5 else "ok",
            "label": "Temporal baseline prior",
            "value": round(forecast * 0.6, 2),
        })
        text_lines.append(f"{dow_str} {period_str}: no historical time pattern available yet (flat baseline prior 1.0x).")
    else:
        w_idx = w_sig.get("final_index", 1.0)
        v_idx = v_sig.get("final_index", 1.0)
        factors.append({
            "feature": "forecast_ml_model",
            "contribution": round(forecast * 0.6, 2),
            "text": f"{dow_str} {period_str}: weapon index {w_idx:.1f}x, violence index {v_idx:.1f}x",
            "tone": "danger" if (w_idx > 1.3 or v_idx > 1.3) else "ok",
            "label": "Historical temporal index",
            "value": round(forecast * 0.6, 2),
        })
        text_lines.append(f"{dow_str} {period_str}: forecast weapon index {w_idx:.1f}x, violence index {v_idx:.1f}x.")

    # 4. Live Multiplier Factor (if active)
    if w_mult != 1.0 or v_mult != 1.0:
        eff_mult = max(w_mult, v_mult)
        factors.append({
            "feature": "live_adaptation_multiplier",
            "contribution": round(eff_mult - 1.0, 2),
            "text": f"Recent 30-day live alerts scaled zone index by {eff_mult:.2f}x",
            "tone": "warning" if eff_mult > 1.0 else "ok",
            "label": "30-day zone adaptation multiplier",
            "value": round(eff_mult - 1.0, 2),
        })
        text_lines.append(f"Recent live alerts raised this zone's index {eff_mult:.1f}x.")

    # 5. Face Match Factor
    face_sig = signals.get("face", {})
    if face_sig.get("level") in ("Medium", "High"):
        factors.append({
            "feature": "face_match_watchlist",
            "contribution": 0.25 if face_sig.get("level") == "High" else 0.12,
            "text": f"Live confirmed watchlist match in last 24h: {face_sig.get('level')} threat",
            "tone": "danger" if face_sig.get("level") == "High" else "warning",
            "label": "Watchlist face match (24h)",
            "value": 0.25 if face_sig.get("level") == "High" else 0.12,
        })
        text_lines.append(f"Watchlist alert: {face_sig.get('confirmed_24h', 1)} confirmed match(es) in last 24h ({face_sig.get('level')} level).")

    # 5b. Carryover factors (weapon & violence): evidence decaying over days.
    # All times Asia/Kolkata (IST), shown with date and time. Alert sources from the
    # Bandstand test camera are described as test data.
    carryover = evaluation_result.get("carryover") or {}
    for incident_type in ("weapon", "violence"):
        info = carryover.get(incident_type) or {}
        carry_val = float(info.get("carryover", 0.0) or 0.0)
        half_life = float(info.get("half_life_days", 0.0) or 0.0)
        alerts_counted = info.get("alerts_counted") or []
        if carry_val > 0.001:
            alert_descs = [
                f"{a.get('type')} ({a.get('severity')}) {format_age(float(a.get('age_hours', 0.0)))} [{a.get('ist_time')}]"
                for a in alerts_counted[:5]
            ]
            camera_note = ""
            if any((a.get("camera_id") or "") == "CAM-BANDSTAND-TEST" for a in alerts_counted):
                camera_note = " (test data from CAM-BANDSTAND-TEST)"
            factors.append({
                "feature": f"carryover_{incident_type}",
                "contribution": round(0.6 * 0.5 * carry_val, 2),
                "text": (
                    f"{incident_type} evidence carries over for ~{half_life:g} days: carryover {carry_val:.2f}{camera_note}."
                    + (f" Alerts counted ({len(alerts_counted)}): " + "; ".join(alert_descs) if alert_descs else "")
                ),
                "tone": "danger" if carry_val >= 0.5 else "warning",
                "label": f"{incident_type.capitalize()} carryover",
                "value": round(0.6 * 0.5 * carry_val, 2),
                "carryover": round(carry_val, 3),
                "half_life_days": half_life,
                "alerts": alerts_counted,
            })
            text_lines.append(
                f"{incident_type.capitalize()} carryover {carry_val:.2f} from {len(alerts_counted)} alert(s), "
                f"decaying over ~{half_life:g} days{camera_note}."
            )
        else:
            factors.append({
                "feature": f"carryover_{incident_type}",
                "contribution": 0.0,
                "text": f"No {incident_type} evidence in the last {half_life * 3:g} days; no carryover.",
                "tone": "ok",
                "label": f"{incident_type.capitalize()} carryover",
                "value": 0.0,
            })

    # 5c. Day floor factor
    if evaluation_result.get("dayFloorActive"):
        floor_day = calc_dt.strftime("%Y-%m-%d")
        factors.append({
            "feature": "day_floor",
            "contribution": 0.0,
            "text": (
                f"Weapon/violence alert of severity Warning or higher earlier on IST day {floor_day} "
                f"({evaluation_result.get('dayFloorAlertCount', 0)} alert(s)): tier held at least Yellow "
                f"until the end of that IST day."
            ),
            "tone": "warning",
            "label": "Same-day floor",
            "value": 0.33,
        })
        text_lines.append("Same-day floor keeps the tier at least Yellow until the end of the IST day.")

    # 5d. Face-match disclosure: 24h nowcast-only effect
    text_lines.append(
        "Face match affects the nowcast level only (24h window): no forecast percentage, no multi-day carryover."
    )

    # 6. Event context note
    event_note = None
    if evaluation_result.get("eventActive"):
        event_note = f"Active Scheduled Event: '{evaluation_result.get('eventTitle')}' (Operations note only; alert weights unsuppressed)."
        text_lines.append(event_note)

    summary_text = " ".join(text_lines)

    return {
        "summary": summary_text,
        "factors": factors,
        "eventNote": event_note,
        "alertsCounted": counted_alerts,
    }
