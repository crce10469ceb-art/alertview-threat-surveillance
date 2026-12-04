"""
Model definitions for Zone Threat Prediction Engine.
Supports FlatPriorModel (when NO_SIGNAL or lift <= 0) and XGBoostThreatModel (when HAS_SIGNAL).
"""

import os
import json
import joblib
from pathlib import Path
from typing import Dict, Any, Tuple, Optional
import numpy as np
import pandas as pd

from app.config import settings, BACKEND_DIR

MODELS_STORE_DIR = BACKEND_DIR / "models_store"
MODELS_STORE_DIR.mkdir(parents=True, exist_ok=True)

class BaseThreatModel:
    def __init__(
        self,
        incident_type: str,
        version: str = "v1.0-baseline",
        data_basis: str = "chicago_temporal_non_geographic",
        idx95: float = 2.0,
        med_threshold: float = 1.15,
        high_threshold: float = 1.50,
        metrics: Optional[Dict[str, Any]] = None,
    ):
        self.incident_type = incident_type
        self.version = version
        self.data_basis = data_basis
        self.idx95 = idx95
        self.med_threshold = med_threshold
        self.high_threshold = high_threshold
        self.metrics = metrics or {}
        self.feature_importances = {}

    def predict_index(self, hour: int, day_of_week: int, month: int) -> float:
        raise NotImplementedError

    def predict_batch(self, df_features: pd.DataFrame) -> np.ndarray:
        raise NotImplementedError

    def get_level(self, index_val: float) -> str:
        if self.data_basis == "pilot_no_signal":
            return "Low"
        if index_val >= self.high_threshold:
            return "High"
        elif index_val >= self.med_threshold:
            return "Medium"
        return "Low"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "incident_type": self.incident_type,
            "version": self.version,
            "data_basis": self.data_basis,
            "idx95": self.idx95,
            "med_threshold": self.med_threshold,
            "high_threshold": self.high_threshold,
            "metrics": self.metrics,
            "feature_importances": self.feature_importances,
            "model_type": self.__class__.__name__,
        }


class FlatPriorModel(BaseThreatModel):
    """
    Flat prior model used when NO_SIGNAL is detected or cold start.
    Always returns index = 1.0 (mean relative rate), idx95 = 2.0.
    """
    def __init__(
        self,
        incident_type: str,
        version: str = "v1.0-flat-prior",
        data_basis: str = "chicago_temporal_non_geographic",
        idx95: float = 2.0,
        med_threshold: float = 1.15,
        high_threshold: float = 1.50,
        metrics: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            incident_type=incident_type,
            version=version,
            data_basis=data_basis,
            idx95=idx95,
            med_threshold=med_threshold,
            high_threshold=high_threshold,
            metrics=metrics or {"spearman": 0.0, "rmse": 0.0, "lift_over_baseline": 0.0, "top_decile_capture": 0.10},
        )
        self.flat_index = 1.0

    def predict_index(self, hour: int, day_of_week: int, month: int) -> float:
        return self.flat_index

    def predict_batch(self, df_features: pd.DataFrame) -> np.ndarray:
        return np.full(len(df_features), self.flat_index, dtype=float)


class XGBoostThreatModel(BaseThreatModel):
    """
    Shallow regularized XGBoost model predicting relative incident rates.
    Trained strictly on prior aggregate time features: hour, day_of_week, month.
    """
    def __init__(
        self,
        incident_type: str,
        xgb_model: Any,
        version: str = "v1.0-xgb",
        data_basis: str = "chicago_temporal_non_geographic",
        idx95: float = 2.0,
        med_threshold: float = 1.15,
        high_threshold: float = 1.50,
        metrics: Optional[Dict[str, Any]] = None,
        feature_importances: Optional[Dict[str, float]] = None,
    ):
        super().__init__(
            incident_type=incident_type,
            version=version,
            data_basis=data_basis,
            idx95=idx95,
            med_threshold=med_threshold,
            high_threshold=high_threshold,
            metrics=metrics,
        )
        self.xgb_model = xgb_model
        self.feature_importances = feature_importances or {}

    def predict_index(self, hour: int, day_of_week: int, month: int) -> float:
        X = np.array([[hour, day_of_week, month]], dtype=float)
        pred = float(self.xgb_model.predict(X)[0])
        return max(0.1, pred)

    def predict_batch(self, df_features: pd.DataFrame) -> np.ndarray:
        cols = ["hour", "day_of_week", "month"]
        X = df_features[cols].to_numpy(dtype=float)
        preds = self.xgb_model.predict(X)
        return np.maximum(0.1, preds)


def save_model_artifact(model: BaseThreatModel, target_dir: Optional[Path] = None) -> Path:
    save_dir = target_dir or MODELS_STORE_DIR
    save_dir.mkdir(parents=True, exist_ok=True)
    file_path = save_dir / f"{model.incident_type}_model.joblib"
    meta_path = save_dir / f"{model.incident_type}_meta.json"

    joblib.dump(model, file_path)
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(model.to_dict(), f, indent=2)

    return file_path


def load_model_artifact(incident_type: str, store_dir: Optional[Path] = None) -> BaseThreatModel:
    target_dir = store_dir or MODELS_STORE_DIR
    file_path = target_dir / f"{incident_type}_model.joblib"

    if not file_path.exists():
        # Cold start fallback
        return FlatPriorModel(
            incident_type=incident_type,
            version="cold-start-baseline",
            data_basis="chicago_temporal_non_geographic",
        )

    try:
        model = joblib.load(file_path)
        return model
    except Exception:
        return FlatPriorModel(
            incident_type=incident_type,
            version="cold-start-fallback",
            data_basis="chicago_temporal_non_geographic",
        )
