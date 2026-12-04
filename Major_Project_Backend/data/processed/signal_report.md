# Signal Check Report: Chicago Temporal Dataset

Generated at: 2026-11-16T22:05:40.871762 UTC

## Overview
- Total rows inspected: 34396
- Source dataset: `C:\Users\Aditi\Downloads\Crimes_-_2001_to_Present.csv`
- Geographic scope: Chicago temporal-only; location fields are excluded from model features and are not mapped to Mumbai zones.
- Description Count Evenness (Coefficient of Variation): 3.3548
  *(A near-zero CV indicates uniform or synthetically generated incident frequency across crime categories.)*

## Statistical Uniformity Tests (Chi-Square)
Verdict threshold: `HAS_SIGNAL` if hour-of-day or day-of-week $p < 0.01$; else `NO_SIGNAL`.

### WEAPON
- Total Count: 568
- Hour-of-day Chi-Square: stat=242.7606, p=1.3557e-38
- Day-of-week Chi-Square: stat=11.8662, p=6.5021e-02
- Month Chi-Square: stat=17.3380, p=9.8267e-02
- **Verdict**: `HAS_SIGNAL`

### VIOLENCE
- Total Count: 3089
- Hour-of-day Chi-Square: stat=488.1343, p=1.0359e-88
- Day-of-week Chi-Square: stat=53.9320, p=7.6137e-10
- Month Chi-Square: stat=219.3911, p=6.9159e-41
- **Verdict**: `HAS_SIGNAL`

## Regulatory & Production Disclosure
The Chicago dataset is used only for temporal pattern preparation. Chicago location fields are not used as model features, and predictions are not geographically transferable to Mumbai zones. The source dataset has undocumented provenance and may contain historical reporting bias. If the signal test returns `NO_SIGNAL`, the engine adheres to safety specifications by falling back to configurable flat priors (`chicago_temporal_non_geographic`) rather than fitting spurious ML parameters on noise. Retraining with official Mumbai incident records (`official_import`) via champion/challenger protocol is required for geographically specific operational deployment.
