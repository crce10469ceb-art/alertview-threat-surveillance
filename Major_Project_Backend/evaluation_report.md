# Model Evaluation & Benchmark Report

Generated at: 2026-11-16T22:06:19.671314 UTC  
Pipeline: Stage-2 Zone Threat Prediction Engine  

## 1. Dataset Chronological Split
- **Training Split**: Years 2020 – 2022
- **Validation Split**: Year 2023
- **Out-of-Time Test Split**: Year 2024
- **Exposure Unit**: Cell = `(city, year, month, day_of_week, hour)` relative rate
- **Geographic Scope**: Chicago temporal-only; model output is not geographically transferable to Mumbai zones.

## 2. Benchmark Comparison vs Baselines (2024 Holdout)

| Incident Type | Model Variant / Basis | Spearman Rank Corr | RMSE | Top-Decile Capture | Lift vs Hour-of-Week |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Weapon (Constant 1.0) | baseline | 0.0000 | 3.9960 | 0.5771 | 0.0000 |
| Weapon (Hour-of-Week Mean) | baseline | 0.0776 | 4.0663 | 0.0945 | 0.0000 |
| **Weapon (Champion)** | **v1.0-weapon-xgb (chicago_temporal_non_geographic)** | **0.1081** | **3.9840** | **0.0945** | **0.0305** |
| Violence (Constant 1.0) | baseline | 0.0000 | 3.0298 | 0.0846 | 0.0000 |
| Violence (Hour-of-Week Mean) | baseline | 0.1566 | 3.0208 | 0.1692 | 0.0000 |
| **Violence (Champion)** | **v1.0-violence-fallback (chicago_temporal_non_geographic)** | **0.0000** | **3.0298** | **0.0846** | **-0.1566** |

## 3. Signal Decision & Flat Prior Mode
Under Chi-square statistical testing on the Chicago temporal dataset, hour-of-day and day-of-week frequencies determine whether fitting a temporal model is justified. In accordance with the project specification:
- Fitting complex regression trees on uniform synthetic noise would induce overfitting and false alarms.
- If the signal verdict is `NO_SIGNAL`, the engine automatically activates `FlatPriorModel` (`data_basis: chicago_temporal_non_geographic`).
- Default index: 1.0 (mean rate), idx95: 2.0, Medium threshold: 1.15, High threshold: 1.50.

## 4. Calibration & Threat Levels
### Weapon
- **Data Basis**: `chicago_temporal_non_geographic`
- **idx95 Scaling Factor**: `2.4717869758605957`
- **Medium Risk Threshold**: `>= 1.349949836730957`
- **High Risk Threshold**: `>= 2.1446187496185303`
- **Feature Importances**: `{'hour': 0.5904070734977722, 'day_of_week': 0.2167346030473709, 'month': 0.19285830855369568}`

### Violence
- **Data Basis**: `chicago_temporal_non_geographic`
- **idx95 Scaling Factor**: `2.0`
- **Medium Risk Threshold**: `>= 1.15`
- **High Risk Threshold**: `>= 1.5`
- **Feature Importance**: N/A (Flat Prior mode active; no temporal features overfitted).

## 5. Official Disclosure & Limitations
> **DISCLOSURE**: The Chicago dataset is used only for temporal patterns; its location fields are excluded from model features. The resulting model is not geographically specific to Mumbai and must not be interpreted as a Mumbai-trained model. Metrics evaluated on this pilot demonstrate pipeline integrity and deterministic fallback behavior, not real-world criminal predictive accuracy. Live operational deployments must rely on confirmed CCTV incident feeds and official police records imported via `python -m app.prediction.import_history <csv>` under champion/challenger retraining (`POST /predictions/retrain`).

## 6. Carryover Policy Disclosure (Stage-2 scoring update)
- Per-type evidence carryover uses half-lives of **7 days (weapon)** and **3 days (violence)**. These values are **configured policy for preparedness** (enforcing the persistence ordering Weapon > Violence > Face), **not statistically learned** from any dataset. They are editable via `GET/PUT /settings` (`weapon_half_life_days`, `violence_half_life_days`, `carryover_lookback_half_lives`, `day_floor_enabled`).
- **Alerts from camera `CAM-BANDSTAND-TEST` (Bandstand Promenade) are test data** and must be shown as test data wherever the zone's evidence is described (explanations label such alerts with "(test data from CAM-BANDSTAND-TEST)").
- **Zone/time only**: the prediction engine uses zone-level and time-of-day/day-of-week features exclusively. No person-level, identity or demographic features are used. Face match affects the nowcast level only (24 h window): no forecast percentage and no multi-day carryover.
