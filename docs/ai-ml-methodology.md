# MediSync AI — AI/ML & Optimization Methodology

## 1. Synthetic Dataset Generation (`app/ml/synthetic_data.py`)
- **Fixed Seed**: `RANDOM_SEED = 42` (`numpy.random.default_rng(42)`).
- **Scale**: 6 healthcare facilities × 32 essential medicines × 400 daily observations = **76,800 consumption records** and **332 batch-level inventory lines**.
- **Correlations**: Incorporates facility scale, day-of-week patterns, category-specific annual seasonality, positive growth trends on critical care items, stochastic clinical surge events (`is_anomaly=True`), and simulated inventory reorder trajectories with supplier delivery delays generating realistic historical `had_stockout` labels.

## 2. Module A: Demand Forecasting (`app/ml/demand_forecasting.py`)
- **Zero-Leakage Feature Engineering**: All lag (`t-1, t-7, t-14, t-30`), rolling mean (`7d, 14d, 30d`), rolling standard deviation (`7d, 30d`), and `inventory_availability` features are shifted by $\ge 1$ day prior to target date $t$.
- **Chronological Split**: `Train <= 70%`, `Validation 70–85%`, `Test > 85%` by date.
- **Models Evaluated**:
  1. `baseline_rolling_7d` (naive 7-day moving average)
  2. `ridge_regression` (`StandardScaler` + `Ridge`)
  3. `gradient_boosting` (`GradientBoostingRegressor`)
  4. `random_forest` (`RandomForestRegressor`)
- **Uncertainty Intervals**: Two additional quantile regressors (`GradientBoostingRegressor(loss="quantile", alpha=0.10)` and `alpha=0.90)`) provide 80% prediction intervals for 7, 15, and 30-day iterative forecasts.

## 3. Module B: Predictive Stockout Intelligence (`app/ml/stockout_prediction.py`)
- **Label Formulation**: Future 7-day stockout indicator (`will_stockout_7d` over $[t, t+6]$) computed strictly from future inventory trajectory outcomes.
- **Imbalance Handling**: Historical stockout prevalence is ~1.67%. Both `RandomForestClassifier(class_weight="balanced")` and `GradientBoostingClassifier` (with `compute_sample_weight("balanced")`) are trained and threshold-tuned on the Validation set using $F_2$-score prioritizing **critical stockout recall**.

## 4. Module C: Expiry Intelligence & FEFO (`app/ml/expiry_intelligence.py`)
- Evaluates each batch's remaining shelf life (`<=7d`, `<=15d`, `<=30d`, `expired`) and computes expected unconsumed wastage by walking batches in strict **FEFO** (earliest expiry first) order against facility daily consumption. Expired/quarantined batches are never marked safe for distribution.

## 5. Module D: Constrained MILP Redistribution (`app/ml/redistribution_optimizer.py`)
- Uses **SciPy `milp` (HiGHS)** over integer decision variables $x_{s,d,m,b}$ representing units of medicine $m$, batch $b$ transferred from source $s$ to destination $d$.
- **Constraints**:
  - Batch transferable quantity cap
  - Source facility minimum reserve retention (safety stock + local reserve days)
  - Destination predicted demand deficit cap
  - Route capacity cap (adjusted by disruption scenarios)
  - Shelf-life feasibility (batch must remain usable past transit arrival + dispensing buffer)
  - Non-negativity and integrality

## 6. Module E: Intelligent Procurement (`app/ml/procurement_engine.py`)
$$\text{Recommended Qty} = \text{ForecastDemand}_{\text{lead}+14d} + \text{SafetyStock} - \text{UsableInventory} - \text{ConfirmedIncoming}$$
Rounded to supplier MOQ, deduplicated against active POs, and prioritized by stockout risk and clinical criticality.

## 7. Module F: Explainable AI (`app/ml/explainability.py`)
- Integrates `shap.TreeExplainer` directly on the trained tree classifier to produce exact per-feature SHAP attributions, sorted by $|\text{SHAP}|$, rendered into human-readable rationales and corrective actions.
