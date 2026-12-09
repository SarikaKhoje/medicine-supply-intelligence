from datetime import date

import numpy as np

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.ml.demand_forecasting import build_forecast_feature_dataframe, forecast_series_for_pair
from app.ml.pipeline import _load_bundles, compute_live_predictions
from app.models.domain import Medicine, ModelVersion


def test_demand_features_have_zero_future_leakage():
    db = SessionLocal()
    try:
        df = build_forecast_feature_dataframe(db)
        assert not df.empty
        pair = df[(df["facility_id"] == 1) & (df["medicine_id"] == 1)].sort_values("consumption_date").reset_index(drop=True)
        # Verify prev_1d_demand at row t strictly equals quantity_consumed at row t-1
        for idx in range(1, min(25, len(pair))):
            assert float(pair.loc[idx, "prev_1d_demand"]) == float(pair.loc[idx - 1, "quantity_consumed"])
    finally:
        db.close()


def test_chronological_splits_and_realistic_metrics():
    db = SessionLocal()
    try:
        mv_demand = db.query(ModelVersion).filter(ModelVersion.model_name == "demand_forecasting", ModelVersion.is_active == True).first()
        mv_stock = db.query(ModelVersion).filter(ModelVersion.model_name == "stockout_prediction", ModelVersion.is_active == True).first()
        assert mv_demand is not None
        assert mv_stock is not None

        split = mv_demand.metrics_json["split_dates"]
        assert split["train_end"] < split["val_end"] < split["test_end"]
        # Demand model outperforms naive 7d baseline on test MAE
        assert mv_demand.metrics_json["test_mae"] < mv_demand.metrics_json["baseline_test_mae"]

        # Stockout model has realistic accuracy (< 1.0) and high ROC-AUC (> 0.80)
        tm = mv_stock.metrics_json["test_metrics"]
        assert 0.5 < tm["accuracy"] < 0.999
        assert tm["roc_auc"] > 0.80
        assert tm["recall"] >= 0.65
    finally:
        db.close()


def test_forecast_uncertainty_bounds_and_shap_attributions():
    db = SessionLocal()
    try:
        settings = get_settings()
        demand_bundle, _ = _load_bundles(settings.artifacts_path)
        med = db.query(Medicine).first()
        fc = forecast_series_for_pair(
            bundle=demand_bundle,
            history_qty=[14.0] * 35,
            last_date=date.today(),
            facility_id=1,
            medicine=med,
            current_inventory=120.0,
            horizon_days=30,
        )
        assert fc["forecast_7d"] <= fc["forecast_15d"] <= fc["forecast_30d"]
        assert fc["lower_30d"] <= fc["forecast_30d"] <= fc["upper_30d"]

        live = compute_live_predictions(db, facility_id=1, medicine_id=1)
        pred = live["stockout_predictions"][0]
        shap_exp = pred["shap_explanation"]
        assert shap_exp["method"] == "SHAP TreeExplainer"
        assert len(shap_exp["top_contributions"]) >= 3
        assert any(abs(c["shap_value"]) > 0 for c in shap_exp["top_contributions"])
        assert len(shap_exp["plain_language_explanation"]) > 20
    finally:
        db.close()
