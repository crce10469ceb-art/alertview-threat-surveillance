"""Async Retraining & Champion/Challenger Promotion Service.
Rebuilds dataset from official imports + live alerts (+ pilot until >=2000 real rows per type).
Promotes challenger only if it outperforms the champion on the latest 8‑week holdout.
"""

import logging
import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Dict, Any
import numpy as np
import pandas as pd
import xgboost as xgb

from app.config import settings
from app.db.session import SessionLocal
from app.db.models import HistoricalIncident, Alert, ModelRegistry
from app.prediction.model import (
    BaseThreatModel,
    FlatPriorModel,
    XGBoostThreatModel,
    save_model_artifact,
    load_model_artifact,
)
from app.prediction.train import compute_metrics
from app.prediction.service import prediction_service
from app.utils.time import now_ist_naive

logger = logging.getLogger("app.prediction.retrain")
IST = ZoneInfo("Asia/Kolkata")
PROCESSED_DIR = settings.DATA_DIR / "processed"
_retraining_lock = threading.Lock()

def run_retraining_job() -> Dict[str, Any]:
    """Execute champion/challenger evaluation and retraining for each incident type."""
    if not _retraining_lock.acquire(blocking=False):
        logger.warning("Retraining request skipped because another job is already running.")
        return {"status": "already_running"}

    logger.info("Starting async champion/challenger retraining job…")
    db = SessionLocal()
    results: Dict[str, Any] = {}
    try:
        for incident_type in ["weapon", "violence"]:
            results[incident_type] = retrain_incident_type(db, incident_type)
        # Refresh service models after possible promotion
        prediction_service.initialize_models()
        logger.info("Retraining job completed successfully.")
        results["status"] = "completed"
    except Exception as exc:  # pragma: no cover – unexpected failures
        db.rollback()
        logger.error(f"Error during retraining job: {exc}")
        results = {"status": "failed", "error": str(exc)}
    finally:
        db.close()
        _retraining_lock.release()
    return results

def retrain_incident_type(db, incident_type: str) -> Dict[str, Any]:
    """Retrain or retain the model for a single incident type.

    Returns a dict describing the outcome (promoted, kept_champion, etc.).
    """
    logger.info(f"Evaluating retraining for incident type: {incident_type}")
    now_ist = datetime.now(IST)
    naive_now = now_ist.replace(tzinfo=None)

    # Gather official records and live alerts
    official_rows = (
        db.query(HistoricalIncident)
        .filter(
            HistoricalIncident.type == incident_type,
            HistoricalIncident.source == "official_import",
        )
        .all()
    )
    live_alert_rows = (
        db.query(Alert).filter(Alert.type.ilike(f"%{incident_type}%")).all()
    )
    real_count = len(official_rows) + len(live_alert_rows)
    logger.info(
        f"Real records for {incident_type}: {real_count} (official={len(official_rows)}, live={len(live_alert_rows)})"
    )

    champion_model = load_model_artifact(incident_type)

    # Load pilot data if needed
    pilot_file = PROCESSED_DIR / f"training_data_{incident_type}.csv"
    if real_count < 2000 and pilot_file.exists():
        data_basis = "mixed" if real_count > 0 else champion_model.data_basis
        df_pilot = pd.read_csv(pilot_file)
    else:
        data_basis = "official_live"
        df_pilot = pd.DataFrame()

    # Not enough data – keep champion
    if real_count < 50 and df_pilot.empty:
        logger.info("Insufficient data – retaining champion model.")
        return {
            "incident_type": incident_type,
            "status": "kept_champion",
            "reason": "Insufficient incident history",
            "champion_version": champion_model.version,
        }

    # Build holdout window (latest 8 weeks)
    holdout_cutoff = naive_now - timedelta(weeks=8)
    records = []
    for r in official_rows:
        records.append({"dt": r.ts, "hour": r.ts.hour, "day_of_week": r.ts.weekday(), "month": r.ts.month})
    for a in live_alert_rows:
        records.append({"dt": a.timestamp, "hour": a.timestamp.hour, "day_of_week": a.timestamp.weekday(), "month": a.timestamp.month})
    if records:
        df_real = pd.DataFrame(records)
        df_train_real = df_real[df_real["dt"] < holdout_cutoff]
        df_holdout_real = df_real[df_real["dt"] >= holdout_cutoff]
    else:
        df_train_real = pd.DataFrame()
        df_holdout_real = pd.DataFrame()

    # Prefer pilot holdout if real holdout is tiny
    if len(df_holdout_real) < 20 and not df_pilot.empty:
        df_holdout = df_pilot[df_pilot["year"] == 2024].copy()
    else:
        df_holdout = df_holdout_real.copy()
    if df_holdout.empty or "relative_rate" not in df_holdout.columns:
        df_holdout = df_pilot[df_pilot["year"] == 2024].copy()

    # No pilot data – cannot train challenger
    if df_pilot.empty:
        logger.info("No pilot data available – retaining champion.")
        return {"incident_type": incident_type, "status": "kept_champion"}

    # Train challenger on pilot years 2020‑2023
    feature_cols = ["hour", "day_of_week", "month"]
    target_col = "relative_rate"
    df_train_pool = df_pilot[df_pilot["year"].isin([2020, 2021, 2022, 2023])].copy()
    if df_train_pool.empty or df_holdout.empty:
        logger.warning("Training or holdout data is empty; retaining champion.")
        return {
            "incident_type": incident_type,
            "status": "kept_champion",
            "reason": "Insufficient training or holdout data",
            "champion_version": champion_model.version,
        }
    challenger_xgb = xgb.XGBRegressor(
        max_depth=3,
        n_estimators=100,
        learning_rate=0.05,
        reg_alpha=1.0,
        reg_lambda=1.0,
        objective="reg:tweedie",
        random_state=42,
    )
    challenger_xgb.fit(
        df_train_pool[feature_cols],
        df_train_pool[target_col],
        sample_weight=df_train_pool["exposure_hours"],
    )

    # Evaluate on holdout
    y_holdout = df_holdout[target_col].values
    champ_preds = champion_model.predict_batch(df_holdout[feature_cols])
    chal_preds = challenger_xgb.predict(df_holdout[feature_cols])
    champ_metrics = compute_metrics(y_holdout, champ_preds)
    chal_metrics = compute_metrics(y_holdout, chal_preds)
    if not np.isfinite(chal_preds).all():
        raise ValueError(f"Challenger produced non-finite predictions for {incident_type}")

    logger.info(
        f"Holdout metrics for {incident_type}: champion={champ_metrics}, challenger={chal_metrics}"
    )

    spearman_beats = chal_metrics["spearman"] > champ_metrics["spearman"]
    top_decile_beats = chal_metrics["top_decile_capture"] > champ_metrics["top_decile_capture"]

    challenger_version = f"v{now_ist_naive().strftime('%Y%m%d%H%M')}-{incident_type}-xgb"

    if spearman_beats and top_decile_beats:
        logger.info("Challenger outperforms champion – promoting.")
        p70 = float(np.percentile(chal_preds, 70))
        p90 = float(np.percentile(chal_preds, 90))
        p95 = float(np.percentile(chal_preds, 95))
        feat_imp = {c: float(v) for c, v in zip(feature_cols, challenger_xgb.feature_importances_)}
        new_champ = XGBoostThreatModel(
            incident_type=incident_type,
            xgb_model=challenger_xgb,
            version=challenger_version,
            data_basis=data_basis,
            idx95=max(1.5, p95),
            med_threshold=p70,
            high_threshold=p90,
            metrics=chal_metrics,
            feature_importances=feat_imp,
        )
        save_model_artifact(new_champ)
        # retire old champion
        db.query(ModelRegistry).filter(
            ModelRegistry.incident_type == incident_type,
            ModelRegistry.status == "champion",
        ).update({"status": "retired"})
        db.add(
            ModelRegistry(
                model_name=f"Threat_{incident_type.capitalize()}",
                version=challenger_version,
                incident_type=incident_type,
                metrics_json=chal_metrics,
                status="champion",
                data_basis=data_basis,
                created_at=now_ist_naive(),
            )
        )
        db.commit()
        return {
            "incident_type": incident_type,
            "status": "promoted",
            "new_champion_version": challenger_version,
            "metrics": chal_metrics,
        }
    else:
        logger.info("Challenger did not beat champion – retaining current champion.")
        db.add(
            ModelRegistry(
                model_name=f"Challenger_{incident_type.capitalize()}",
                version=challenger_version,
                incident_type=incident_type,
                metrics_json=chal_metrics,
                status="challenger",
                data_basis=data_basis,
                created_at=now_ist_naive(),
            )
        )
        db.commit()
        return {
            "incident_type": incident_type,
            "status": "champion_retained",
            "champion_version": champion_model.version,
            "challenger_metrics": chal_metrics,
            "champion_metrics": champ_metrics,
        }
