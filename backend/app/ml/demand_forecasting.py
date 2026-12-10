from dataclasses import dataclass
from datetime import date, timedelta
import math
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session

from app.models.domain import ConsumptionHistory, Facility, Medicine

FORECAST_FEATURE_NAMES = [
    "facility_id_num",
    "medicine_id_num",
    "category_code",
    "is_critical",
    "day_of_week",
    "month",
    "day_of_year_sin",
    "day_of_year_cos",
    "prev_1d_demand",
    "prev_7d_demand",
    "prev_14d_demand",
    "prev_30d_demand",
    "rolling_mean_7d",
    "rolling_mean_14d",
    "rolling_mean_30d",
    "rolling_std_7d",
    "rolling_std_30d",
    "inventory_availability",
]

CATEGORY_MAP = {
    "Critical Care": 0,
    "Antibiotics": 1,
    "Cardiovascular": 2,
    "Endocrinology": 3,
    "Emergency": 4,
    "Respiratory": 5,
    "Analgesics": 6,
    "Antivirals": 7,
}


def compute_wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Compute Weighted Absolute Percentage Error (WAPE) safely handling zero totals."""
    denom = float(np.sum(np.abs(y_true)))
    if denom <= 1e-9:
        return 0.0
    return float(np.sum(np.abs(y_true - y_pred)) / denom)


def build_forecast_feature_dataframe(db: Session) -> pd.DataFrame:
    """Build strictly causal lag/rolling feature matrix from consumption_history (no data leakage)."""
    rows = (
        db.query(
            ConsumptionHistory.facility_id,
            ConsumptionHistory.medicine_id,
            ConsumptionHistory.consumption_date,
            ConsumptionHistory.quantity_consumed,
            ConsumptionHistory.stock_at_day_end,
            Medicine.category,
            Medicine.is_critical,
        )
        .join(Medicine, Medicine.id == ConsumptionHistory.medicine_id)
        .order_by(
            ConsumptionHistory.facility_id,
            ConsumptionHistory.medicine_id,
            ConsumptionHistory.consumption_date,
        )
        .all()
    )

    df = pd.DataFrame(
        rows,
        columns=[
            "facility_id",
            "medicine_id",
            "consumption_date",
            "quantity_consumed",
            "stock_at_day_end",
            "category",
            "is_critical",
        ],
    )
    if df.empty:
        return df

    df["consumption_date"] = pd.to_datetime(df["consumption_date"])
    df = df.sort_values(["facility_id", "medicine_id", "consumption_date"]).reset_index(drop=True)

    grp = df.groupby(["facility_id", "medicine_id"], sort=False)

    # Strictly shifted by 1+ days so target day's values never leak into features
    df["prev_1d_demand"] = grp["quantity_consumed"].shift(1)
    df["prev_7d_demand"] = grp["quantity_consumed"].shift(7)
    df["prev_14d_demand"] = grp["quantity_consumed"].shift(14)
    df["prev_30d_demand"] = grp["quantity_consumed"].shift(30)

    shifted_demand = grp["quantity_consumed"].shift(1)
    df["_shifted_demand"] = shifted_demand
    r_grp = df.groupby(["facility_id", "medicine_id"], sort=False)["_shifted_demand"]
    df["rolling_mean_7d"] = r_grp.rolling(7, min_periods=7).mean().droplevel([0, 1]).sort_index()
    df["rolling_mean_14d"] = r_grp.rolling(14, min_periods=14).mean().droplevel([0, 1]).sort_index()
    df["rolling_mean_30d"] = r_grp.rolling(30, min_periods=30).mean().droplevel([0, 1]).sort_index()
    df["rolling_std_7d"] = r_grp.rolling(7, min_periods=7).std().fillna(0.0).droplevel([0, 1]).sort_index()
    df["rolling_std_30d"] = r_grp.rolling(30, min_periods=30).std().fillna(0.0).droplevel([0, 1]).sort_index()
    df.drop(columns=["_shifted_demand"], inplace=True)
    df["inventory_availability"] = grp["stock_at_day_end"].shift(1)

    # Calendar / seasonal features
    df["facility_id_num"] = df["facility_id"].astype(float)
    df["medicine_id_num"] = df["medicine_id"].astype(float)
    df["category_code"] = df["category"].map(CATEGORY_MAP).fillna(0).astype(float)
    df["is_critical"] = df["is_critical"].astype(float)
    df["day_of_week"] = df["consumption_date"].dt.dayofweek.astype(float)
    df["month"] = df["consumption_date"].dt.month.astype(float)
    doy = df["consumption_date"].dt.dayofyear.astype(float)
    df["day_of_year_sin"] = np.sin(2.0 * np.pi * doy / 365.0)
    df["day_of_year_cos"] = np.cos(2.0 * np.pi * doy / 365.0)

    df = df.dropna(subset=FORECAST_FEATURE_NAMES).reset_index(drop=True)
    return df


@dataclass
class ForecastTrainingResult:
    algorithm: str
    artifact_path: str
    dataset_rows: int
    train_rows: int
    val_rows: int
    test_rows: int
    metrics: Dict[str, Any]
    feature_names: List[str]


def train_demand_forecasting_models(
    db: Session,
    artifacts_dir: Path,
    seed: int = 42,
) -> ForecastTrainingResult:
    """Train chronological baseline, Ridge, HistGradientBoosting, RandomForest, and quantile models."""
    df = build_forecast_feature_dataframe(db)
    if df.empty:
        raise ValueError("No consumption history available for demand model training.")

    unique_dates = sorted(df["consumption_date"].unique())
    n_dates = len(unique_dates)
    train_end = unique_dates[int(n_dates * 0.70)]
    val_end = unique_dates[int(n_dates * 0.85)]

    train_df = df[df["consumption_date"] <= train_end]
    val_df = df[(df["consumption_date"] > train_end) & (df["consumption_date"] <= val_end)]
    test_df = df[df["consumption_date"] > val_end]

    X_train = train_df[FORECAST_FEATURE_NAMES].to_numpy(dtype=np.float32)
    y_train = train_df["quantity_consumed"].to_numpy(dtype=np.float32)
    X_val = val_df[FORECAST_FEATURE_NAMES].to_numpy(dtype=np.float32)
    y_val = val_df["quantity_consumed"].to_numpy(dtype=np.float64)
    X_test = test_df[FORECAST_FEATURE_NAMES].to_numpy(dtype=np.float32)
    y_test = test_df["quantity_consumed"].to_numpy(dtype=np.float64)

    # 1. Baseline: 7-day rolling mean
    base_val_pred = val_df["rolling_mean_7d"].to_numpy(dtype=np.float64)
    base_test_pred = test_df["rolling_mean_7d"].to_numpy(dtype=np.float64)

    # 2. Ridge Regression
    ridge = Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=1.0))])
    ridge.fit(X_train, y_train)
    ridge_val_pred = np.clip(ridge.predict(X_val), 0, None)
    ridge_test_pred = np.clip(ridge.predict(X_test), 0, None)

    # 3. Histogram Gradient Boosting Regressor
    gbr = HistGradientBoostingRegressor(
        max_iter=120,
        max_depth=5,
        learning_rate=0.06,
        l2_regularization=0.1,
        random_state=seed,
    )
    gbr.fit(X_train, y_train)
    gbr_val_pred = np.clip(gbr.predict(X_val), 0, None)
    gbr_test_pred = np.clip(gbr.predict(X_test), 0, None)

    # 4. Random Forest Regressor (n_jobs=1 & subsampled to stay safely within 512MB free-tier containers)
    rfr = RandomForestRegressor(
        n_estimators=35,
        max_depth=10,
        max_samples=0.35,
        min_samples_leaf=5,
        n_jobs=1,
        random_state=seed,
    )
    rfr.fit(X_train, y_train)
    rfr_val_pred = np.clip(rfr.predict(X_val), 0, None)
    rfr_test_pred = np.clip(rfr.predict(X_test), 0, None)

    # Quantile HistGradientBoosting for 80% uncertainty bounds (10th / 90th percentile)
    gbr_q10 = HistGradientBoostingRegressor(
        loss="quantile", quantile=0.10, max_iter=80, max_depth=4, learning_rate=0.06, random_state=seed
    )
    gbr_q90 = HistGradientBoostingRegressor(
        loss="quantile", quantile=0.90, max_iter=80, max_depth=4, learning_rate=0.06, random_state=seed
    )
    gbr_q10.fit(X_train, y_train)
    gbr_q90.fit(X_train, y_train)

    def _eval(yt: np.ndarray, yp: np.ndarray) -> Dict[str, float]:
        return {
            "mae": round(float(mean_absolute_error(yt, yp)), 4),
            "rmse": round(float(root_mean_squared_error(yt, yp)), 4),
            "wape": round(compute_wape(yt, yp), 4),
        }

    comparison = {
        "baseline_rolling_7d": {"val": _eval(y_val, base_val_pred), "test": _eval(y_test, base_test_pred)},
        "ridge_regression": {"val": _eval(y_val, ridge_val_pred), "test": _eval(y_test, ridge_test_pred)},
        "gradient_boosting": {"val": _eval(y_val, gbr_val_pred), "test": _eval(y_test, gbr_test_pred)},
        "random_forest": {"val": _eval(y_val, rfr_val_pred), "test": _eval(y_test, rfr_test_pred)},
    }

    # Select best tree model on validation MAE (both GBR and RFR support SHAP TreeExplainer)
    best_name = "gradient_boosting"
    best_model = gbr
    if comparison["random_forest"]["val"]["mae"] < comparison["gradient_boosting"]["val"]["mae"]:
        best_name = "random_forest"
        best_model = rfr

    # Store recent test-window actual vs predicted sample for inspection
    sample_test = test_df[["facility_id", "medicine_id", "consumption_date", "quantity_consumed"]].copy()
    sample_test["predicted"] = np.clip(best_model.predict(X_test), 0, None)
    sample_test["lower"] = np.clip(gbr_q10.predict(X_test), 0, None)
    sample_test["upper"] = np.maximum(sample_test["predicted"], np.clip(gbr_q90.predict(X_test), 0, None))

    metrics = {
        "selected_model": best_name,
        "test_mae": comparison[best_name]["test"]["mae"],
        "test_rmse": comparison[best_name]["test"]["rmse"],
        "test_wape": comparison[best_name]["test"]["wape"],
        "baseline_test_mae": comparison["baseline_rolling_7d"]["test"]["mae"],
        "baseline_test_wape": comparison["baseline_rolling_7d"]["test"]["wape"],
        "model_comparison": comparison,
        "split_dates": {
            "train_end": str(pd.Timestamp(train_end).date()),
            "val_end": str(pd.Timestamp(val_end).date()),
            "test_end": str(pd.Timestamp(unique_dates[-1]).date()),
        },
    }

    artifact_path = artifacts_dir / "demand_forecast_bundle.joblib"
    joblib.dump(
        {
            "model": best_model,
            "model_name": best_name,
            "q10_model": gbr_q10,
            "q90_model": gbr_q90,
            "feature_names": FORECAST_FEATURE_NAMES,
            "metrics": metrics,
        },
        artifact_path,
    )

    return ForecastTrainingResult(
        algorithm=best_name,
        artifact_path=str(artifact_path),
        dataset_rows=len(df),
        train_rows=len(train_df),
        val_rows=len(val_df),
        test_rows=len(test_df),
        metrics=metrics,
        feature_names=FORECAST_FEATURE_NAMES,
    )


def forecast_series_for_pair(
    bundle: Dict[str, Any],
    history_qty: List[float],
    last_date: date,
    facility_id: int,
    medicine: Medicine,
    current_inventory: float,
    horizon_days: int = 30,
    demand_multiplier: float = 1.0,
) -> Dict[str, Any]:
    """Generate iterative 30-day daily demand forecast with 80% prediction intervals."""
    model = bundle["model"]
    q10_model = bundle["q10_model"]
    q90_model = bundle["q90_model"]

    buf = list(history_qty[-35:]) if len(history_qty) >= 30 else ([float(np.mean(history_qty) if history_qty else 5.0)] * 30)
    inv_sim = float(current_inventory)

    daily_points: List[Dict[str, Any]] = []
    cat_code = float(CATEGORY_MAP.get(medicine.category, 0))
    is_crit = 1.0 if medicine.is_critical else 0.0

    for step in range(1, horizon_days + 1):
        target_dt = last_date + timedelta(days=step)
        doy = target_dt.timetuple().tm_yday
        arr = np.array(
            [
                [
                    float(facility_id),
                    float(medicine.id),
                    cat_code,
                    is_crit,
                    float(target_dt.weekday()),
                    float(target_dt.month),
                    math.sin(2.0 * math.pi * doy / 365.0),
                    math.cos(2.0 * math.pi * doy / 365.0),
                    float(buf[-1]),
                    float(buf[-7]),
                    float(buf[-14]),
                    float(buf[-30]),
                    float(np.mean(buf[-7:])),
                    float(np.mean(buf[-14:])),
                    float(np.mean(buf[-30:])),
                    float(np.std(buf[-7:], ddof=1)) if len(buf[-7:]) > 1 else 0.0,
                    float(np.std(buf[-30:], ddof=1)) if len(buf[-30:]) > 1 else 0.0,
                    max(0.0, inv_sim),
                ]
            ],
            dtype=np.float64,
        )
        pred = max(0.0, float(model.predict(arr)[0])) * demand_multiplier
        low = max(0.0, float(q10_model.predict(arr)[0])) * demand_multiplier
        high = max(pred, float(q90_model.predict(arr)[0]) * demand_multiplier)
        low = min(low, pred)

        daily_points.append(
            {
                "date": target_dt.isoformat(),
                "day_offset": step,
                "predicted": round(pred, 2),
                "lower_bound": round(low, 2),
                "upper_bound": round(high, 2),
            }
        )
        buf.append(pred)
        inv_sim = max(0.0, inv_sim - pred)

    total_7 = round(sum(p["predicted"] for p in daily_points[:7]), 1)
    total_15 = round(sum(p["predicted"] for p in daily_points[:15]), 1)
    total_30 = round(sum(p["predicted"] for p in daily_points[:30]), 1)
    lower_30 = round(sum(p["lower_bound"] for p in daily_points[:30]), 1)
    upper_30 = round(sum(p["upper_bound"] for p in daily_points[:30]), 1)

    return {
        "daily_forecast": daily_points,
        "forecast_7d": total_7,
        "forecast_15d": total_15,
        "forecast_30d": total_30,
        "lower_30d": lower_30,
        "upper_30d": upper_30,
        "avg_daily_forecast": round(total_30 / max(1, len(daily_points)), 2),
    }
