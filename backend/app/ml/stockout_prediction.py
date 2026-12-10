from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    fbeta_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sqlalchemy.orm import Session

from app.models.domain import ConsumptionHistory, Facility, Medicine, Supplier

STOCKOUT_FEATURE_NAMES = [
    "current_stock",
    "avg_daily_consumption_7d",
    "avg_daily_consumption_30d",
    "demand_std_14d",
    "demand_cv",
    "days_of_cover",
    "forecast_7d_demand",
    "supplier_lead_time",
    "supplier_on_time_rate",
    "safety_stock",
    "stock_to_safety_ratio",
    "bed_capacity",
    "is_critical",
]


def build_stockout_training_dataframe(db: Session) -> pd.DataFrame:
    """
    Construct realistic trajectory-based stockout prediction samples.
    Target: whether a stockout event (stock_at_day_end == 0 or had_stockout == True)
    occurs within the next 7 days [t, t+6] given only information available BEFORE day t.
    """
    rows = (
        db.query(
            ConsumptionHistory.facility_id,
            ConsumptionHistory.medicine_id,
            ConsumptionHistory.consumption_date,
            ConsumptionHistory.quantity_consumed,
            ConsumptionHistory.stock_at_day_end,
            ConsumptionHistory.had_stockout,
            Facility.bed_capacity,
            Medicine.is_critical,
            Supplier.lead_time_days,
            Supplier.on_time_rate,
        )
        .join(Facility, Facility.id == ConsumptionHistory.facility_id)
        .join(Medicine, Medicine.id == ConsumptionHistory.medicine_id)
        .join(Supplier, Supplier.id == Medicine.primary_supplier_id)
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
            "had_stockout",
            "bed_capacity",
            "is_critical",
            "supplier_lead_time",
            "supplier_on_time_rate",
        ],
    )
    if df.empty:
        return df

    df["consumption_date"] = pd.to_datetime(df["consumption_date"])
    df = df.sort_values(["facility_id", "medicine_id", "consumption_date"]).reset_index(drop=True)

    grp = df.groupby(["facility_id", "medicine_id"], sort=False)
    df["_shifted_demand"] = grp["quantity_consumed"].shift(1)
    df["current_stock"] = grp["stock_at_day_end"].shift(1)

    r_grp = df.groupby(["facility_id", "medicine_id"], sort=False)["_shifted_demand"]
    df["avg_daily_consumption_7d"] = r_grp.rolling(7, min_periods=7).mean().droplevel([0, 1]).sort_index()
    df["avg_daily_consumption_30d"] = r_grp.rolling(30, min_periods=30).mean().droplevel([0, 1]).sort_index()
    df["demand_std_14d"] = r_grp.rolling(14, min_periods=14).std().fillna(0.0).droplevel([0, 1]).sort_index()
    df.drop(columns=["_shifted_demand"], inplace=True)

    df["demand_cv"] = df["demand_std_14d"] / np.maximum(df["avg_daily_consumption_30d"], 0.25)
    df["days_of_cover"] = df["current_stock"] / np.maximum(df["avg_daily_consumption_7d"], 0.25)
    df["forecast_7d_demand"] = df["avg_daily_consumption_7d"] * 7.0
    df["safety_stock"] = np.maximum(12.0, df["avg_daily_consumption_30d"] * 5.0)
    df["stock_to_safety_ratio"] = df["current_stock"] / np.maximum(df["safety_stock"], 1.0)
    df["bed_capacity"] = df["bed_capacity"].astype(float)
    df["is_critical"] = df["is_critical"].astype(float)
    df["supplier_lead_time"] = df["supplier_lead_time"].astype(float)
    df["supplier_on_time_rate"] = df["supplier_on_time_rate"].astype(float)

    # Future 7-day stockout indicator (strictly future outcome label)
    zero_or_short = ((df["had_stockout"]) | (df["stock_at_day_end"] <= 0)).astype(np.float32)
    # Forward-looking 7-day window: max over [t, t+6]
    rev_df = df[["facility_id", "medicine_id"]].iloc[::-1].copy()
    rev_df["_z"] = zero_or_short.iloc[::-1]
    rev_max = (
        rev_df.groupby(["facility_id", "medicine_id"], sort=False)["_z"]
        .rolling(7, min_periods=7)
        .max()
        .droplevel([0, 1])
        .sort_index()
    )
    df["target_stockout_7d"] = rev_max

    df = df.dropna(subset=STOCKOUT_FEATURE_NAMES + ["target_stockout_7d"]).reset_index(drop=True)
    df["target_stockout_7d"] = df["target_stockout_7d"].astype(int)
    return df


@dataclass
class StockoutTrainingResult:
    algorithm: str
    artifact_path: str
    dataset_rows: int
    train_rows: int
    val_rows: int
    test_rows: int
    metrics: Dict[str, Any]
    feature_names: List[str]


def train_stockout_models(
    db: Session,
    artifacts_dir: Path,
    seed: int = 42,
) -> StockoutTrainingResult:
    """Train balanced RandomForest and HistGradientBoosting classifiers with recall-tuned thresholding."""
    df = build_stockout_training_dataframe(db)
    if df.empty:
        raise ValueError("No trajectory data available for stockout training.")

    unique_dates = sorted(df["consumption_date"].unique())
    n_dates = len(unique_dates)
    train_end = unique_dates[int(n_dates * 0.70)]
    val_end = unique_dates[int(n_dates * 0.85)]

    train_df = df[df["consumption_date"] <= train_end]
    val_df = df[(df["consumption_date"] > train_end) & (df["consumption_date"] <= val_end)]
    test_df = df[df["consumption_date"] > val_end]

    X_train = train_df[STOCKOUT_FEATURE_NAMES].to_numpy(dtype=np.float32)
    y_train = train_df["target_stockout_7d"].to_numpy(dtype=int)
    X_val = val_df[STOCKOUT_FEATURE_NAMES].to_numpy(dtype=np.float32)
    y_val = val_df["target_stockout_7d"].to_numpy(dtype=int)
    X_test = test_df[STOCKOUT_FEATURE_NAMES].to_numpy(dtype=np.float32)
    y_test = test_df["target_stockout_7d"].to_numpy(dtype=int)

    rf = RandomForestClassifier(
        n_estimators=40,
        max_depth=9,
        max_samples=0.35,
        min_samples_leaf=5,
        class_weight="balanced",
        n_jobs=1,
        random_state=seed,
    )
    rf.fit(X_train, y_train)

    gb = HistGradientBoostingClassifier(
        max_iter=100,
        max_depth=5,
        learning_rate=0.06,
        class_weight="balanced",
        random_state=seed,
    )
    gb.fit(X_train, y_train)

    def _eval_cls(model: Any, X: np.ndarray, y: np.ndarray, threshold: float = 0.5) -> Dict[str, Any]:
        probs = model.predict_proba(X)[:, 1]
        preds = (probs >= threshold).astype(int)
        cm = confusion_matrix(y, preds, labels=[0, 1])
        tn, fp, fn, tp = int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1])
        auc = float(roc_auc_score(y, probs)) if len(np.unique(y)) > 1 else 0.5
        return {
            "accuracy": round(float(accuracy_score(y, preds)), 4),
            "precision": round(float(precision_score(y, preds, zero_division=0)), 4),
            "recall": round(float(recall_score(y, preds, zero_division=0)), 4),
            "f1_score": round(float(f1_score(y, preds, zero_division=0)), 4),
            "roc_auc": round(auc, 4),
            "false_positive_rate": round(float(fp / max(1, fp + tn)), 4),
            "confusion_matrix": [[tn, fp], [fn, tp]],
        }

    # Tune threshold on validation set to prioritize critical stockout recall (F2-score) while tracking false positives
    best_model_name = "random_forest"
    best_model = rf
    if roc_auc_score(y_val, gb.predict_proba(X_val)[:, 1]) > roc_auc_score(y_val, rf.predict_proba(X_val)[:, 1]):
        best_model_name = "gradient_boosting"
        best_model = gb

    val_probs = best_model.predict_proba(X_val)[:, 1]
    best_thresh = 0.50
    best_score = -1.0
    for thr in np.linspace(0.20, 0.70, 21):
        preds_t = (val_probs >= thr).astype(int)
        rec_t = recall_score(y_val, preds_t, zero_division=0)
        f2_t = fbeta_score(y_val, preds_t, beta=2.0, zero_division=0)
        if rec_t >= 0.75:
            score = f2_t + 0.1 * rec_t
            if score > best_score:
                best_score = score
                best_thresh = float(round(thr, 3))
    if best_score < 0:
        best_thresh = 0.45

    rf_test = _eval_cls(rf, X_test, y_test, threshold=0.50)
    gb_test = _eval_cls(gb, X_test, y_test, threshold=0.50)
    selected_test = _eval_cls(best_model, X_test, y_test, threshold=best_thresh)

    pos_rate = float(np.mean(y_train))
    metrics = {
        "selected_model": best_model_name,
        "decision_threshold": best_thresh,
        "class_imbalance": {
            "positive_stockout_rate": round(pos_rate, 4),
            "negative_rate": round(1.0 - pos_rate, 4),
            "train_positive_count": int(np.sum(y_train)),
            "train_negative_count": int(len(y_train) - np.sum(y_train)),
        },
        "test_metrics": selected_test,
        "model_comparison": {
            "random_forest_default_0.5": rf_test,
            "gradient_boosting_default_0.5": gb_test,
            f"{best_model_name}_recall_tuned_{best_thresh}": selected_test,
        },
    }

    artifact_path = artifacts_dir / "stockout_classifier_bundle.joblib"
    joblib.dump(
        {
            "model": best_model,
            "model_name": best_model_name,
            "decision_threshold": best_thresh,
            "feature_names": STOCKOUT_FEATURE_NAMES,
            "metrics": metrics,
        },
        artifact_path,
    )

    return StockoutTrainingResult(
        algorithm=best_model_name,
        artifact_path=str(artifact_path),
        dataset_rows=len(df),
        train_rows=len(train_df),
        val_rows=len(val_df),
        test_rows=len(test_df),
        metrics=metrics,
        feature_names=STOCKOUT_FEATURE_NAMES,
    )


def classify_stockout_risk(
    probability: float,
    days_to_stockout: float,
    lead_time_days: int,
) -> Tuple[str, str]:
    """Map probability + lead-time runway to clinical risk tier and recommended action."""
    if probability >= 0.72 or days_to_stockout <= 3.0:
        return "Critical", "Immediate inter-facility redistribution + emergency PO expedited dispatch."
    if probability >= 0.48 or days_to_stockout <= max(5.0, float(lead_time_days) * 0.85):
        return "High", "Initiate transfer proposal from surplus hub and release replenishment PO."
    if probability >= 0.25 or days_to_stockout <= float(lead_time_days) + 4.0:
        return "Medium", "Schedule preventive procurement review and monitor daily consumption variance."
    return "Low", "Maintain standard FEFO dispensing and routine reorder monitoring."
