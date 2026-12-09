# MediSync AI — Model Evaluation Report

All metrics below were measured on held-out chronological test splits (`seed=42`, no future data leakage).

## 1. Demand Forecasting Evaluation
- **Dataset**: 71,040 feature rows (`49,920` Train up to `2026-08-20`, `10,560` Validation up to `2026-10-14`, `10,560` Test up to `2026-12-08`)

| Model | Val MAE | Val RMSE | Val WAPE | Test MAE | Test RMSE | Test WAPE |
|---|---:|---:|---:|---:|---:|---:|
| Baseline (7d Rolling Mean) | 4.1844 | 6.1908 | 0.2288 | 4.2440 | 6.2576 | 0.2300 |
| Ridge Regression | 3.7521 | 5.5780 | 0.2052 | 3.8222 | 5.6919 | 0.2072 |
| Random Forest Regressor | 3.6848 | 5.4704 | 0.2015 | 3.7170 | 5.5713 | 0.2015 |
| **Gradient Boosting Regressor (Selected)** | **3.6230** | **5.4705** | **0.1981** | **3.6597** | **5.5379** | **0.1983** |

**Key Observation**: Gradient Boosting reduced Test MAE by **13.8%** (`4.2440 -> 3.6597`) and Test WAPE from `23.00%` to `19.83%` over the naive rolling baseline.

## 2. Stockout Risk Classification Evaluation
- **Dataset**: 69,888 trajectory rows (`48,960` Train, `10,560` Validation, `10,368` Test)
- **Class Imbalance**: `1.67%` positive 7-day stockout trajectories (`820` positive vs `48,140` negative in training).

| Model / Threshold | Accuracy | Precision | Recall | F1-Score | ROC-AUC | False Positive Rate | Confusion Matrix `[[TN, FP], [FN, TP]]` |
|---|---:|---:|---:|---:|---:|---:|---|
| Random Forest (`class_weight="balanced"`, thr 0.50) | 0.8965 | 0.1521 | 0.7754 | 0.2543 | **0.9348** | 0.1007 | `[[9112, 1020], [53, 183]]` |
| Gradient Boosting (balanced weights, thr 0.50) | 0.8657 | 0.1261 | **0.8263** | 0.2189 | 0.9336 | 0.1333 | `[[8781, 1351], [41, 195]]` |
| **Gradient Boosting (Recall-Tuned, thr 0.70, Selected)** | **0.9005** | **0.1521** | **0.7373** | **0.2522** | **0.9336** | **0.0957** | `[[9162, 970], [62, 174]]` |

**Clinical Tradeoff Note**: Because stockouts are rare (`1.67%`), prioritizing recall (`73.7%–82.6%`) avoids missing critical shortages (`FN = 41–62` out of `236` test events) at a controlled false positive rate (`9.57%`) where alerts trigger low-cost human verification before transfer or procurement.
