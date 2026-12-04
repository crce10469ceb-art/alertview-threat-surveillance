"""
Model Training Pipeline for Zone Threat Prediction.
Usage: python -m app.prediction.train
"""

import sys
import json
from pathlib import Path
from datetime import datetime
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import mean_squared_error

import xgboost as xgb

from app.config import settings
from app.db.session import SessionLocal
from app.db.models import ModelRegistry
from app.prediction.model import (
    BaseThreatModel,
    FlatPriorModel,
    XGBoostThreatModel,
    save_model_artifact,
    MODELS_STORE_DIR,
)
from app.utils.time import now_ist_naive

PROCESSED_DIR = settings.DATA_DIR / "processed"
SIGNAL_REPORT_PATH = PROCESSED_DIR / "signal_report.md"

def load_signal_verdict(incident_type: str) -> str:
    """Read verdict from signal_report.md if present, else fallback to NO_SIGNAL."""
    if not SIGNAL_REPORT_PATH.exists():
        return "NO_SIGNAL"
    try:
        content = SIGNAL_REPORT_PATH.read_text(encoding="utf-8")
        type_section = content.split(f"### {incident_type.upper()}")
        if len(type_section) > 1:
            chunk = type_section[1].split("###")[0]
            if "**Verdict**: `HAS_SIGNAL`" in chunk:
                return "HAS_SIGNAL"
    except Exception:
        pass
    return "NO_SIGNAL"

def compute_top_decile_capture(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Calculate the proportion of true top-decile events captured in top-decile predictions."""
    if len(y_true) < 10:
        return 0.10
    n = len(y_true)
    k = max(1, int(0.10 * n))
    top_pred_indices = set(np.argsort(y_pred)[-k:])
    top_true_indices = set(np.argsort(y_true)[-k:])
    capture = len(top_pred_indices.intersection(top_true_indices)) / float(k)
    return round(float(capture), 4)

def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    if len(y_true) == 0 or len(y_pred) == 0:
        raise ValueError("Cannot compute evaluation metrics on an empty test set.")
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    spearman, _ = stats.spearmanr(y_true, y_pred)
    if np.isnan(spearman):
        spearman = 0.0
    top_decile = compute_top_decile_capture(y_true, y_pred)
    return {
        "rmse": round(rmse, 4),
        "spearman": round(float(spearman), 4),
        "top_decile_capture": top_decile,
    }

def train_incident_type(incident_type: str, force_signal: bool = False) -> BaseThreatModel:
    verdict = "HAS_SIGNAL" if force_signal else load_signal_verdict(incident_type)
    print("=" * 80)
    print(f"TRAINING PIPELINE: {incident_type.upper()} | Signal Check Verdict: {verdict}")
    print("=" * 80)

    # 1. If NO_SIGNAL: Fall back immediately to flat prior
    if verdict == "NO_SIGNAL":
        print(f"[{incident_type.upper()}] Verdict is NO_SIGNAL -> adhering to safety policy: skipping ML fit.")
        print(f"[{incident_type.upper()}] Initializing flat prior (index=1.0, idx95=2.0, Medium>=1.15, High>=1.50).")
        model = FlatPriorModel(
            incident_type=incident_type,
            version=f"v1.0-{incident_type}-flat",
            data_basis="chicago_temporal_non_geographic",
            idx95=2.0,
            med_threshold=1.15,
            high_threshold=1.50,
            metrics={"spearman": 0.0, "rmse": 0.0, "lift_over_baseline": 0.0, "top_decile_capture": 0.10},
        )
        art_path = save_model_artifact(model)
        log_to_registry(model)
        print(f"[{incident_type.upper()}] Flat prior artifact saved to {art_path}")
        return model

    # 2. If HAS_SIGNAL: Load processed data and fit shallow regularized XGBoost
    data_file = PROCESSED_DIR / f"training_data_{incident_type}.csv"
    if not data_file.exists():
        print(f"Processed file {data_file} not found! Run prepare_data first.")
        model = FlatPriorModel(incident_type=incident_type, data_basis="chicago_temporal_non_geographic")
        save_model_artifact(model)
        log_to_registry(model)
        return model

    df = pd.read_csv(data_file)
    feature_cols = ["hour", "day_of_week", "month"]
    target_col = "relative_rate"
    weight_col = "exposure_hours"

    # Chronological Split: Train 2020-2022, Validate 2023, Test 2024
    df_train = df[df["year"].isin([2020, 2021, 2022])].copy()
    df_val = df[df["year"] == 2023].copy()
    df_test = df[df["year"] == 2024].copy()

    print(f"Chronological split: Train={len(df_train)} (2020-22), Val={len(df_val)} (2023), Test={len(df_test)} (2024)")

    X_train, y_train, w_train = df_train[feature_cols], df_train[target_col], df_train[weight_col]
    X_val, y_val, w_val = df_val[feature_cols], df_val[target_col], df_val[weight_col]
    X_test, y_test, w_test = df_test[feature_cols], df_test[target_col], df_test[weight_col]

    # Baseline 1: Constant 1.0
    const_pred_test = np.ones(len(y_test))
    const_metrics = compute_metrics(y_test.values, const_pred_test)

    # Baseline 2: Hour-of-week historical mean from training set
    how_map = df_train.groupby(["day_of_week", "hour"])[target_col].mean().to_dict()
    how_pred_test = df_test.apply(lambda r: how_map.get((r["day_of_week"], r["hour"]), 1.0), axis=1).values
    how_metrics = compute_metrics(y_test.values, how_pred_test)

    print(f"Baselines on 2024 Test Set:")
    print(f" - Constant 1.0: RMSE={const_metrics['rmse']}, Spearman={const_metrics['spearman']}")
    print(f" - Hour-of-Week Mean: RMSE={how_metrics['rmse']}, Spearman={how_metrics['spearman']}, TopDecile={how_metrics['top_decile_capture']}")

    # Fit Shallow XGBoost (max_depth 3, strong regularization)
    xgb_reg = xgb.XGBRegressor(
        max_depth=3,
        n_estimators=100,
        learning_rate=0.05,
        reg_alpha=1.0,
        reg_lambda=1.0,
        objective="reg:tweedie",
        random_state=42,
    )
    xgb_reg.fit(X_train, y_train, sample_weight=w_train)

    val_preds = xgb_reg.predict(X_val)
    test_preds = xgb_reg.predict(X_test)

    test_metrics = compute_metrics(y_test.values, test_preds)
    lift = test_metrics["spearman"] - how_metrics["spearman"]
    test_metrics["lift_over_baseline"] = round(lift, 4)

    print(f"XGBoost Test Metrics: RMSE={test_metrics['rmse']}, Spearman={test_metrics['spearman']}, Lift={lift:.4f}")

    # Check lift over baseline
    if lift <= 0.0:
        print(f"[{incident_type.upper()}] XGBoost failed to beat baseline (Lift={lift:.4f} <= 0). Falling back to flat prior.")
        model = FlatPriorModel(
            incident_type=incident_type,
            version=f"v1.0-{incident_type}-fallback",
            data_basis="chicago_temporal_non_geographic",
            metrics=test_metrics,
        )
    else:
        # Determine percentiles on validation set
        p70 = float(np.percentile(val_preds, 70))
        p90 = float(np.percentile(val_preds, 90))
        p95 = float(np.percentile(val_preds, 95))

        feat_imp = {col: float(imp) for col, imp in zip(feature_cols, xgb_reg.feature_importances_)}

        model = XGBoostThreatModel(
            incident_type=incident_type,
            xgb_model=xgb_reg,
            version=f"v1.0-{incident_type}-xgb",
            data_basis="chicago_temporal_non_geographic",
            idx95=max(1.5, p95),
            med_threshold=p70,
            high_threshold=p90,
            metrics=test_metrics,
            feature_importances=feat_imp,
        )

    art_path = save_model_artifact(model)
    log_to_registry(model)
    print(f"Saved artifact to {art_path}")
    return model

def log_to_registry(model: BaseThreatModel) -> None:
    try:
        db = SessionLocal()
        # Retire any prior champion for this type
        db.query(ModelRegistry).filter(
            ModelRegistry.incident_type == model.incident_type,
            ModelRegistry.status == "champion"
        ).update({"status": "retired"})

        reg_entry = ModelRegistry(
            model_name=f"Threat_{model.incident_type.capitalize()}",
            version=model.version,
            incident_type=model.incident_type,
            metrics_json=model.metrics,
            status="champion",
            data_basis=model.data_basis,
            created_at=now_ist_naive(),
        )
        db.add(reg_entry)
        db.commit()
        db.close()
    except Exception as e:
        print(f"Warning: Failed to log into model_registry: {e}")

def train_all():
    train_incident_type("weapon")
    train_incident_type("violence")
    print("\nTraining pass completed successfully.")

if __name__ == "__main__":
    train_all()
