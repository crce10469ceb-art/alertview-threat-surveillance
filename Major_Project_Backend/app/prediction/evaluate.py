"""
Evaluation Pipeline for Zone Threat Prediction Engine.
Generates evaluation_report.md reporting metrics vs baselines, calibration, feature importance,
and required disclosures.
Usage: python -m app.prediction.evaluate
"""

import sys
from pathlib import Path
from datetime import datetime
from app.prediction.timeutil import now_ist
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import mean_squared_error

from app.config import settings, BACKEND_DIR
from app.prediction.model import (
    BaseThreatModel,
    FlatPriorModel,
    load_model_artifact,
)
from app.prediction.train import compute_metrics, compute_top_decile_capture

PROCESSED_DIR = settings.DATA_DIR / "processed"
REPORT_PATH = BACKEND_DIR / "evaluation_report.md"

def evaluate_type(incident_type: str) -> dict:
    model = load_model_artifact(incident_type)
    data_file = PROCESSED_DIR / f"training_data_{incident_type}.csv"

    if not data_file.exists():
        raise FileNotFoundError(f"Processed training file {data_file} not found. Run prepare_data first.")

    df = pd.read_csv(data_file)
    df_train = df[df["year"].isin([2020, 2021, 2022])]
    df_test = df[df["year"] == 2024].copy()

    if len(df_test) == 0:
        raise ValueError(f"Holdout test split (year 2024) in {data_file} contains 0 rows.")

    feature_cols = ["hour", "day_of_week", "month"]
    target_col = "relative_rate"

    y_test = df_test[target_col].values

    # Baseline 1: Constant 1.0
    pred_const = np.ones(len(y_test))
    m_const = compute_metrics(y_test, pred_const)

    # Baseline 2: Hour of week mean
    how_map = df_train.groupby(["day_of_week", "hour"])[target_col].mean().to_dict()
    pred_how = df_test.apply(lambda r: how_map.get((r["day_of_week"], r["hour"]), 1.0), axis=1).values
    m_how = compute_metrics(y_test, pred_how)

    # Champion predictions
    pred_champ = model.predict_batch(df_test[feature_cols])
    m_champ = compute_metrics(y_test, pred_champ)
    m_champ["lift_over_how"] = round(m_champ["spearman"] - m_how["spearman"], 4)

    return {
        "incident_type": incident_type,
        "data_basis": model.data_basis,
        "version": model.version,
        "is_flat_prior": isinstance(model, FlatPriorModel),
        "test_rows": len(df_test),
        "metrics": m_champ,
        "baseline_const": m_const,
        "baseline_how": m_how,
        "feature_importances": model.feature_importances,
        "idx95": model.idx95,
        "med_threshold": model.med_threshold,
        "high_threshold": model.high_threshold,
    }

def run_evaluation():
    print("=" * 80)
    print("RUNNING EVALUATION PIPELINE")
    print("=" * 80)

    weapon_eval = evaluate_type("weapon")
    violence_eval = evaluate_type("violence")

    now_iso = now_ist().isoformat()

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("# Model Evaluation & Benchmark Report\n\n")
        f.write(f"Generated at: {now_iso} UTC  \n")
        f.write("Pipeline: Stage-2 Zone Threat Prediction Engine  \n\n")

        f.write("## 1. Dataset Chronological Split\n")
        f.write("- **Training Split**: Years 2020 – 2022\n")
        f.write("- **Validation Split**: Year 2023\n")
        f.write("- **Out-of-Time Test Split**: Year 2024\n")
        f.write("- **Exposure Unit**: Cell = `(city, year, month, day_of_week, hour)` relative rate\n")
        f.write("- **Geographic Scope**: Chicago temporal-only; model output is not geographically transferable to Mumbai zones.\n\n")

        f.write("## 2. Benchmark Comparison vs Baselines (2024 Holdout)\n\n")
        f.write("| Incident Type | Model Variant / Basis | Spearman Rank Corr | RMSE | Top-Decile Capture | Lift vs Hour-of-Week |\n")
        f.write("| :--- | :--- | :--- | :--- | :--- | :--- |\n")

        for ev in [weapon_eval, violence_eval]:
            t_name = ev["incident_type"].capitalize()
            f.write(f"| {t_name} (Constant 1.0) | baseline | {ev['baseline_const']['spearman']:.4f} | {ev['baseline_const']['rmse']:.4f} | {ev['baseline_const']['top_decile_capture']:.4f} | 0.0000 |\n")
            f.write(f"| {t_name} (Hour-of-Week Mean) | baseline | {ev['baseline_how']['spearman']:.4f} | {ev['baseline_how']['rmse']:.4f} | {ev['baseline_how']['top_decile_capture']:.4f} | 0.0000 |\n")
            lift_str = f"{ev['metrics'].get('lift_over_how', 0.0):.4f}"
            variant_str = f"{ev['version']} ({ev['data_basis']})"
            f.write(f"| **{t_name} (Champion)** | **{variant_str}** | **{ev['metrics']['spearman']:.4f}** | **{ev['metrics']['rmse']:.4f}** | **{ev['metrics']['top_decile_capture']:.4f}** | **{lift_str}** |\n")

        f.write("\n## 3. Signal Decision & Flat Prior Mode\n")
        f.write("Under Chi-square statistical testing on the Chicago temporal dataset, hour-of-day and day-of-week frequencies determine whether fitting a temporal model is justified. ")
        f.write("In accordance with the project specification:\n")
        f.write("- Fitting complex regression trees on uniform synthetic noise would induce overfitting and false alarms.\n")
        f.write("- If the signal verdict is `NO_SIGNAL`, the engine automatically activates `FlatPriorModel` (`data_basis: chicago_temporal_non_geographic`).\n")
        f.write("- Default index: 1.0 (mean rate), idx95: 2.0, Medium threshold: 1.15, High threshold: 1.50.\n\n")

        f.write("## 4. Calibration & Threat Levels\n")
        for ev in [weapon_eval, violence_eval]:
            f.write(f"### {ev['incident_type'].capitalize()}\n")
            f.write(f"- **Data Basis**: `{ev['data_basis']}`\n")
            f.write(f"- **idx95 Scaling Factor**: `{ev.get('idx95', 2.0)}`\n")
            f.write(f"- **Medium Risk Threshold**: `>= {ev.get('med_threshold', 1.15)}`\n")
            f.write(f"- **High Risk Threshold**: `>= {ev.get('high_threshold', 1.50)}`\n")
            if ev.get("feature_importances"):
                f.write(f"- **Feature Importances**: `{ev['feature_importances']}`\n")
            else:
                f.write("- **Feature Importance**: N/A (Flat Prior mode active; no temporal features overfitted).\n")
            f.write("\n")

        f.write("## 5. Official Disclosure & Limitations\n")
        f.write("> **DISCLOSURE**: The Chicago dataset is used only for temporal patterns; its location fields are excluded from model features. ")
        f.write("The resulting model is not geographically specific to Mumbai and must not be interpreted as a Mumbai-trained model. ")
        f.write("Metrics evaluated on this pilot demonstrate pipeline integrity and deterministic fallback behavior, not real-world criminal predictive accuracy. ")
        f.write("Live operational deployments must rely on confirmed CCTV incident feeds and official police records imported via `python -m app.prediction.import_history <csv>` ")
        f.write("under champion/challenger retraining (`POST /predictions/retrain`).\n")

    print(f"Evaluation report written successfully to {REPORT_PATH}")

if __name__ == "__main__":
    run_evaluation()
