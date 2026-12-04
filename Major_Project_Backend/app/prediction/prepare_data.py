"""
Data preparation and statistical signal check pipeline for the Chicago temporal dataset.
Usage: python -m app.prediction.prepare_data
"""

import sys
import os
import io
from pathlib import Path
from datetime import datetime
import pandas as pd
import numpy as np
from scipy import stats

from app.config import settings

PROCESSED_DIR = settings.DATA_DIR / "processed"
RAW_DIR = settings.DATA_DIR / "raw"
PILOT_CSV = settings.PREDICTION_DATASET_PATH
DATA_BASIS = "chicago_temporal_non_geographic"

def inspect_dataset(df: pd.DataFrame) -> None:
    print("=" * 80)
    print("DATASET INSPECTION")
    print("=" * 80)
    print(f"Total Rows: {len(df)}")
    print("Columns:", df.columns.tolist())
    print("\n--- 5 Sample Rows ---")
    for idx, row in df.head(5).iterrows():
        print(f"Row {idx}: {dict(row)}")

    print("\n--- Distinct Value Counts ---")
    print("\n[Primary Type]:")
    print(df["Primary Type"].value_counts())

    print("\n[Description]:")
    print(df["Description"].value_counts().head(20))

def parse_date_column(series: pd.Series, col_name: str) -> pd.Series:
    """Detect supported source date formats and validate years 2020-2024."""
    formats = [
        "%d-%m-%Y %H:%M",
        "%m-%d-%Y %H:%M",
        "%d/%m/%Y %H:%M",
        "%Y-%m-%d %H:%M",
        "%m/%d/%Y %I:%M:%S %p",
    ]
    parsed = None
    best_fmt = None
    best_success_count = -1

    for fmt in formats:
        try:
            cand = pd.to_datetime(series, format=fmt, errors="coerce")
            valid_count = cand.notna().sum()
            if valid_count > best_success_count:
                best_success_count = valid_count
                parsed = cand
                best_fmt = fmt
        except Exception:
            continue

    if parsed is None:
        parsed = pd.to_datetime(series, errors="coerce")
        best_fmt = "inferred"

    fail_count = parsed.isna().sum()
    print(f"[{col_name}] Format detected: '{best_fmt}' | Valid: {parsed.notna().sum()} | Parse Failures: {fail_count}")

    # Validate years 2020-2024
    valid_years = parsed.dt.year.dropna().unique()
    print(f"[{col_name}] Distinct years: {sorted(valid_years)}")
    invalid_year_count = (~parsed.dt.year.isin(range(2020, 2025)) & parsed.notna()).sum()
    if invalid_year_count > 0:
        print(f"[{col_name}] Warning: {invalid_year_count} rows outside 2020-2024!")
    return parsed

def compute_signal_checks(df: pd.DataFrame) -> dict:
    """
    Signal check:
    - Chi-square tests on hour-of-day, day-of-week, month (uniformity test).
    - Evenness of description counts (coefficient of variation CV = std / mean).
    - Chicago row counts.
    - Verdict per type: HAS_SIGNAL (hour or day-of-week p < 0.01) or NO_SIGNAL.
    """
    cd_counts = df["Description"].value_counts()
    cv_crime_desc = float(cd_counts.std() / cd_counts.mean())

    types = {
        "weapon": df["Primary Type"].isin(
            ["WEAPONS VIOLATION", "CONCEALED CARRY LICENSE VIOLATION"]
        ),
        "violence": (
            df["Primary Type"].isin(["ASSAULT", "BATTERY", "HOMICIDE"])
            & ~df["Description"].str.contains("DOMESTIC", case=False, na=False)
            & ~df["Primary Type"].isin(["CRIMINAL SEXUAL ASSAULT", "CRIM SEXUAL ASSAULT"])
        ),
    }

    results = {}
    for t_name, mask in types.items():
        sub = df[mask]
        count = len(sub)
        # Chi-square tests
        h_dist = sub["hour"].value_counts().reindex(range(24), fill_value=0)
        dow_dist = sub["day_of_week"].value_counts().reindex(range(7), fill_value=0)
        m_dist = sub["month"].value_counts().reindex(range(1, 13), fill_value=0)

        chi_h = stats.chisquare(h_dist)
        chi_dow = stats.chisquare(dow_dist)
        chi_m = stats.chisquare(m_dist)

        has_sig = bool((chi_h.pvalue < 0.01) or (chi_dow.pvalue < 0.01))
        verdict = "HAS_SIGNAL" if has_sig else "NO_SIGNAL"

        results[t_name] = {
            "count": count,
            "chi_hour": {"stat": float(chi_h.statistic), "p": float(chi_h.pvalue)},
            "chi_dow": {"stat": float(chi_dow.statistic), "p": float(chi_dow.pvalue)},
            "chi_month": {"stat": float(chi_m.statistic), "p": float(chi_m.pvalue)},
            "verdict": verdict,
        }

    return {
        "cv_crime_desc": cv_crime_desc,
        "types": results,
    }

def generate_exposure_calendar(start_year: int = 2020, end_year: int = 2024) -> pd.DataFrame:
    """Generate all calendar hours from 2020 to 2024 to compute exact cell exposure hours."""
    dates = pd.date_range(start=f"{start_year}-01-01 00:00:00", end=f"{end_year}-12-31 23:00:00", freq="h")
    cal = pd.DataFrame({"dt": dates})
    cal["year"] = cal["dt"].dt.year
    cal["month"] = cal["dt"].dt.month
    cal["day_of_week"] = cal["dt"].dt.day_of_week
    cal["hour"] = cal["dt"].dt.hour
    exposure = cal.groupby(["year", "month", "day_of_week", "hour"]).size().reset_index(name="exposure_hours")
    return exposure

def build_training_data(df: pd.DataFrame, mask: pd.Series, incident_type: str) -> pd.DataFrame:
    """
    Build a single Chicago temporal population.
    Cell = (city, year, month, day_of_week, hour), where city is a
    non-geographic source label and is not a model feature.
    rate = incidents / exposure hours.
    Divide by that city's mean rate to get relative_rate (1.0 = that city's average hour).
    Drop cities with < 100 incidents of the type.
    Features: hour, day_of_week, month only.
    """
    sub = df[mask].copy()

    # Drop cities with < 100 incidents
    sub["City"] = "Chicago"
    valid_cities = ["Chicago"] if len(sub) >= 100 else []
    print(f"[{incident_type.upper()}] Chicago incidents: {len(sub)}")
    sub = sub[sub["City"].isin(valid_cities)]

    # Incident counts per cell (city, year, month, day_of_week, hour)
    counts = sub.groupby(["City", "year", "month", "day_of_week", "hour"]).size().reset_index(name="incidents")

    # Merge with exact calendar exposure hours
    cal_exposure = generate_exposure_calendar(2020, 2024)
    # Cartesian product of valid cities and calendar exposure
    city_df = pd.DataFrame({"City": valid_cities})
    full_cells = city_df.merge(cal_exposure, how="cross")

    merged = full_cells.merge(counts, on=["City", "year", "month", "day_of_week", "hour"], how="left")
    merged["incidents"] = merged["incidents"].fillna(0)
    merged["rate"] = merged["incidents"] / merged["exposure_hours"]

    # Compute city mean rate across all hours
    city_means = merged.groupby("City")["rate"].mean().to_dict()
    merged["city_mean_rate"] = merged["City"].map(city_means)
    # Relative rate (avoid division by 0)
    merged["relative_rate"] = merged["rate"] / np.maximum(merged["city_mean_rate"], 1e-6)

    # Features: hour, day_of_week, month only
    # Retain year for chronological split
    output_df = merged[["City", "year", "month", "day_of_week", "hour", "exposure_hours", "incidents", "rate", "relative_rate"]].copy()
    output_df["incident_type"] = incident_type
    return output_df

def prepare_data():
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    if not PILOT_CSV.exists():
        print(f"ERROR: Chicago prediction dataset not found at '{PILOT_CSV}'.")
        sys.exit(1)

    print(f"Loading pilot dataset from {PILOT_CSV}...")
    with open(PILOT_CSV, "r", encoding="utf-8-sig", errors="replace") as source:
        raw_lines = source.readlines()
    valid_lines = []
    discarded_lines = 0
    discarding_tail = False
    for line in raw_lines:
        stripped = line.strip()
        if discarding_tail or (
            valid_lines and (
            stripped.startswith("{")
            or (',"({' in line and not stripped.endswith(')")'))
            )
        ):
            discarding_tail = True
            discarded_lines += 1
            continue
        valid_lines.append(line)
    if discarded_lines:
        print(
            f"Discarded {discarded_lines} malformed trailing source lines "
            "after the CSV export's embedded error response."
        )
    df = pd.read_csv(io.StringIO("".join(valid_lines)))

    inspect_dataset(df)

    print("\n--- Date Parsing & Validation ---")
    df["dt_parsed"] = parse_date_column(df["Date"], "Date")
    df = df[df["dt_parsed"].notna()].copy()
    df = df[df["dt_parsed"].dt.year.isin(range(2020, 2025))].copy()

    df["hour"] = df["dt_parsed"].dt.hour
    df["day_of_week"] = df["dt_parsed"].dt.day_of_week
    df["month"] = df["dt_parsed"].dt.month
    df["year"] = df["dt_parsed"].dt.year

    # Keep only temporal and incident classification fields. Chicago location,
    # demographics, arrest, domestic, and deployment fields are not model inputs.
    allowed_cols = [
        "dt_parsed", "hour", "day_of_week", "month", "year",
        "Primary Type", "Description",
    ]
    df = df[allowed_cols].copy()

    print("\n--- Incident Type Mapping ---")
    weapon_mask = df["Primary Type"].isin(
        ["WEAPONS VIOLATION", "CONCEALED CARRY LICENSE VIOLATION"]
    )
    violence_mask = (
        df["Primary Type"].isin(["ASSAULT", "BATTERY", "HOMICIDE"])
        & ~df["Description"].str.contains("DOMESTIC", case=False, na=False)
        & ~df["Primary Type"].isin(["CRIMINAL SEXUAL ASSAULT", "CRIM SEXUAL ASSAULT"])
    )

    print(f"Weapon Incidents: {weapon_mask.sum()}")
    print(f"Violence Incidents: {violence_mask.sum()}")

    # Signal Check
    print("\n--- Running Chi-Square Signal Checks ---")
    signals = compute_signal_checks(df)

    # Write data/processed/signal_report.md
    report_path = PROCESSED_DIR / "signal_report.md"
    with open(report_path, "w", encoding="utf-8") as rf:
        rf.write("# Signal Check Report: Chicago Temporal Dataset\n\n")
        rf.write(f"Generated at: {datetime.utcnow().isoformat()} UTC\n\n")
        rf.write("## Overview\n")
        rf.write(f"- Total rows inspected: {len(df)}\n")
        rf.write(f"- Source dataset: `{PILOT_CSV}`\n")
        rf.write("- Geographic scope: Chicago temporal-only; location fields are excluded from model features and are not mapped to Mumbai zones.\n")
        rf.write(f"- Description Count Evenness (Coefficient of Variation): {signals['cv_crime_desc']:.4f}\n")
        rf.write("  *(A near-zero CV indicates uniform or synthetically generated incident frequency across crime categories.)*\n\n")
        rf.write("## Statistical Uniformity Tests (Chi-Square)\n")
        rf.write("Verdict threshold: `HAS_SIGNAL` if hour-of-day or day-of-week $p < 0.01$; else `NO_SIGNAL`.\n\n")

        for t_name, t_info in signals["types"].items():
            rf.write(f"### {t_name.upper()}\n")
            rf.write(f"- Total Count: {t_info['count']}\n")
            rf.write(f"- Hour-of-day Chi-Square: stat={t_info['chi_hour']['stat']:.4f}, p={t_info['chi_hour']['p']:.4e}\n")
            rf.write(f"- Day-of-week Chi-Square: stat={t_info['chi_dow']['stat']:.4f}, p={t_info['chi_dow']['p']:.4e}\n")
            rf.write(f"- Month Chi-Square: stat={t_info['chi_month']['stat']:.4f}, p={t_info['chi_month']['p']:.4e}\n")
            rf.write(f"- **Verdict**: `{t_info['verdict']}`\n\n")

        rf.write("## Regulatory & Production Disclosure\n")
        rf.write("The Chicago dataset is used only for temporal pattern preparation. Chicago location fields are not used as model features, and predictions are not geographically transferable to Mumbai zones. ")
        rf.write("The source dataset has undocumented provenance and may contain historical reporting bias. ")
        rf.write("If the signal test returns `NO_SIGNAL`, the engine adheres to safety specifications by falling back to configurable flat priors (`chicago_temporal_non_geographic`) rather than fitting spurious ML parameters on noise. ")
        rf.write("Retraining with official Mumbai incident records (`official_import`) via champion/challenger protocol is required for geographically specific operational deployment.\n")

    print(f"Signal report successfully written to {report_path}")

    # Build and save processed pooled cell training data
    print("\n--- Aggregating Pooled City Relative Rates ---")
    df_weapon = build_training_data(df, weapon_mask, "weapon")
    df_violence = build_training_data(df, violence_mask, "violence")

    weapon_out = PROCESSED_DIR / "training_data_weapon.csv"
    violence_out = PROCESSED_DIR / "training_data_violence.csv"

    df_weapon.to_csv(weapon_out, index=False)
    df_violence.to_csv(violence_out, index=False)
    print(f"Processed Chicago temporal training datasets saved:\n - {weapon_out} ({len(df_weapon)} cells)\n - {violence_out} ({len(df_violence)} cells)")

if __name__ == "__main__":
    prepare_data()
