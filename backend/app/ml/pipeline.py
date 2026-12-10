from datetime import date, datetime, timezone
import gc
import threading
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging_config import logger
from app.ml.cache import clear_model_cache, invalidate_prediction_cache, load_model_bundles
from app.ml.demand_forecasting import train_demand_forecasting_models
from app.ml.expiry_intelligence import analyze_expiry_risks
from app.ml.inference import compute_live_predictions as _run_inference
from app.ml.procurement_engine import generate_procurement_recommendations
from app.ml.redistribution_optimizer import solve_redistribution_milp
from app.ml.resilience_score import compute_network_resilience_score
from app.ml.stockout_prediction import train_stockout_models
from app.models.domain import (
    ModelVersion,
    PredictionRecord,
    ProcurementRecommendation,
    RedistributionRecommendation,
    Supplier,
    TransferProposal,
)


def _load_bundles(artifacts_dir):
    return load_model_bundles(artifacts_dir)


def train_and_register_all_models(db: Session) -> Dict[str, Any]:
    """Train demand forecasting & stockout models, save artifacts, record ModelVersion rows, and refresh predictions."""
    settings = get_settings()
    artifacts_dir = settings.artifacts_path
    clear_model_cache()

    demand_res = train_demand_forecasting_models(db, artifacts_dir, seed=settings.RANDOM_SEED)
    gc.collect()
    stockout_res = train_stockout_models(db, artifacts_dir, seed=settings.RANDOM_SEED)
    gc.collect()

    db.query(ModelVersion).update({ModelVersion.is_active: False})

    ts_tag = datetime.now(timezone.utc).strftime("v%Y%m%d.%H%M%S")
    mv_demand = ModelVersion(
        model_name="demand_forecasting",
        algorithm=demand_res.algorithm,
        version_tag=ts_tag,
        dataset_rows=demand_res.dataset_rows,
        train_rows=demand_res.train_rows,
        val_rows=demand_res.val_rows,
        test_rows=demand_res.test_rows,
        metrics_json=demand_res.metrics,
        feature_names_json=demand_res.feature_names,
        artifact_path=demand_res.artifact_path,
        is_active=True,
    )
    mv_stockout = ModelVersion(
        model_name="stockout_prediction",
        algorithm=stockout_res.algorithm,
        version_tag=ts_tag,
        dataset_rows=stockout_res.dataset_rows,
        train_rows=stockout_res.train_rows,
        val_rows=stockout_res.val_rows,
        test_rows=stockout_res.test_rows,
        metrics_json=stockout_res.metrics,
        feature_names_json=stockout_res.feature_names,
        artifact_path=stockout_res.artifact_path,
        is_active=True,
    )
    db.add(mv_demand)
    db.add(mv_stockout)
    db.commit()
    db.refresh(mv_demand)
    db.refresh(mv_stockout)

    snapshot = refresh_network_intelligence(db, persist_records=True)
    logger.info("Models trained (%s) and network intelligence refreshed.", ts_tag)

    return {
        "version_tag": ts_tag,
        "demand_forecasting": {
            "id": mv_demand.id,
            "algorithm": mv_demand.algorithm,
            "metrics": mv_demand.metrics_json,
            "rows": {
                "total": mv_demand.dataset_rows,
                "train": mv_demand.train_rows,
                "val": mv_demand.val_rows,
                "test": mv_demand.test_rows,
            },
        },
        "stockout_prediction": {
            "id": mv_stockout.id,
            "algorithm": mv_stockout.algorithm,
            "metrics": mv_stockout.metrics_json,
            "rows": {
                "total": mv_stockout.dataset_rows,
                "train": mv_stockout.train_rows,
                "val": mv_stockout.val_rows,
                "test": mv_stockout.test_rows,
            },
        },
        "predictions_generated": len(snapshot["stockout_predictions"]),
        "redistribution_proposals": len(snapshot["redistribution"]["recommendations"]),
        "procurement_recommendations": snapshot["procurement"]["count"],
    }


_TRAIN_LOCK = threading.RLock()


def ensure_models_ready(db: Session) -> None:
    """Ensure trained ML bundles and active model version records exist, training if absent."""
    settings = get_settings()
    demand_path = settings.artifacts_path / "demand_forecast_bundle.joblib"
    stockout_path = settings.artifacts_path / "stockout_classifier_bundle.joblib"
    if demand_path.exists() and stockout_path.exists():
        if db.query(ModelVersion).filter(ModelVersion.is_active == True).count() >= 2:
            return
    with _TRAIN_LOCK:
        has_mv = db.query(ModelVersion).filter(ModelVersion.is_active == True).count() >= 2
        if not demand_path.exists() or not stockout_path.exists() or not has_mv:
            train_and_register_all_models(db)


def compute_live_predictions(
    db: Session,
    facility_id: Optional[int] = None,
    medicine_id: Optional[int] = None,
    demand_multiplier: float = 1.0,
    supplier_delay_days: int = 0,
    stock_depletion_pct: float = 0.0,
    include_daily_series: bool = False,
) -> Dict[str, Any]:
    """Compute live demand forecasts, stockout risk predictions, and SHAP explanations."""
    return _run_inference(
        db=db,
        facility_id=facility_id,
        medicine_id=medicine_id,
        demand_multiplier=demand_multiplier,
        supplier_delay_days=supplier_delay_days,
        stock_depletion_pct=stock_depletion_pct,
        include_daily_series=include_daily_series,
        ensure_ready_fn=ensure_models_ready,
    )


def _persist_prediction_records(db: Session, live: Dict[str, Any]) -> None:
    """Persist active demand forecast and stockout risk prediction snapshots."""
    mv_demand = db.query(ModelVersion).filter(ModelVersion.model_name == "demand_forecasting", ModelVersion.is_active == True).first()
    mv_stock = db.query(ModelVersion).filter(ModelVersion.model_name == "stockout_prediction", ModelVersion.is_active == True).first()
    if not mv_demand or not mv_stock:
        return

    fc_map = {(d["facility_id"], d["medicine_id"]): d for d in live["demand_forecasts"]}
    pred_objs: List[PredictionRecord] = []
    for sp in live["stockout_predictions"]:
        fc = fc_map[(sp["facility_id"], sp["medicine_id"])]
        pred_objs.extend(
            [
                PredictionRecord(
                    model_version_id=mv_demand.id,
                    facility_id=sp["facility_id"],
                    medicine_id=sp["medicine_id"],
                    prediction_type="demand_forecast",
                    horizon_days=30,
                    predicted_value=fc["forecast_30d"],
                    lower_bound=fc["lower_30d"],
                    upper_bound=fc["upper_30d"],
                    shap_explanation_json={"forecast_7d": fc["forecast_7d"], "forecast_15d": fc["forecast_15d"]},
                ),
                PredictionRecord(
                    model_version_id=mv_stock.id,
                    facility_id=sp["facility_id"],
                    medicine_id=sp["medicine_id"],
                    prediction_type="stockout_risk",
                    horizon_days=7,
                    predicted_value=sp["stockout_probability"],
                    probability=sp["stockout_probability"],
                    risk_category=sp["risk_category"],
                    days_to_stockout=sp["days_to_stockout"],
                    expected_shortage_qty=sp["expected_shortage_qty"],
                    shap_explanation_json=sp["shap_explanation"],
                ),
            ]
        )
    db.bulk_save_objects(pred_objs)


def _persist_redistribution_and_procurement(
    db: Session, redist: Dict[str, Any], procurement: Dict[str, Any]
) -> None:
    """Replace unapproved redistribution proposals and open procurement alerts atomically."""
    db.query(TransferProposal).filter(TransferProposal.status == "pending_approval").delete(synchronize_session=False)
    db.query(RedistributionRecommendation).filter(RedistributionRecommendation.status == "proposed").delete(synchronize_session=False)
    db.flush()

    rr_objs = [
        RedistributionRecommendation(
            run_id=r["run_id"],
            source_facility_id=r["source_facility_id"],
            destination_facility_id=r["destination_facility_id"],
            medicine_id=r["medicine_id"],
            batch_id=r["batch_id"],
            recommended_qty=r["recommended_qty"],
            expected_arrival_hours=r["expected_arrival_hours"],
            estimated_shortage_reduction=r["estimated_shortage_reduction"],
            estimated_expiry_saved_qty=r["estimated_expiry_saved_qty"],
            transport_cost=r["transport_cost"],
            net_benefit_score=r["net_benefit_score"],
            explanation_text=r["explanation_text"],
            counterfactual_json=r["counterfactual_json"],
            status="proposed",
        )
        for r in redist["recommendations"]
    ]
    if rr_objs:
        db.add_all(rr_objs)
        db.flush()
        db.add_all(
            [
                TransferProposal(
                    recommendation_id=rr.id,
                    source_facility_id=rr.source_facility_id,
                    destination_facility_id=rr.destination_facility_id,
                    medicine_id=rr.medicine_id,
                    batch_id=rr.batch_id,
                    quantity=rr.recommended_qty,
                    status="pending_approval",
                )
                for rr in rr_objs
            ]
        )

    db.query(ProcurementRecommendation).filter(ProcurementRecommendation.status == "recommended").delete(synchronize_session=False)
    db.flush()
    db.bulk_save_objects(
        [
            ProcurementRecommendation(
                facility_id=pr["facility_id"],
                medicine_id=pr["medicine_id"],
                supplier_id=pr["supplier_id"],
                forecast_demand_replenishment=pr["forecast_demand_replenishment"],
                safety_stock=pr["safety_stock"],
                usable_inventory=pr["usable_inventory"],
                confirmed_incoming=pr["confirmed_incoming"],
                recommended_qty=pr["recommended_qty"],
                priority=pr["priority"],
                suggested_order_date=date.fromisoformat(pr["suggested_order_date"]),
                estimated_cost=pr["estimated_cost"],
                stockout_risk_score=pr["stockout_risk_score"],
                explanation_text=pr["explanation_text"],
                status="recommended",
            )
            for pr in procurement["recommendations"]
        ]
    )
    db.commit()


def refresh_network_intelligence(db: Session, persist_records: bool = True) -> Dict[str, Any]:
    """Run full AI + Expiry + MILP Redistribution + Procurement + Resilience computation."""
    invalidate_prediction_cache()
    live = compute_live_predictions(db, include_daily_series=False)
    expiry = analyze_expiry_risks(db)
    redist = solve_redistribution_milp(
        db=db,
        demand_forecast_map=live["demand_14d_map"],
        stockout_risk_map=live["stockout_risk_map"],
        horizon_days=14,
    )

    inbound_map: Dict[Tuple[int, int], int] = {}
    for rec in redist["recommendations"]:
        k = (rec["destination_facility_id"], rec["medicine_id"])
        inbound_map[k] = inbound_map.get(k, 0) + rec["recommended_qty"]

    procurement = generate_procurement_recommendations(
        db=db,
        demand_forecast_map=live["demand_30d_map"],
        stockout_risk_map=live["stockout_risk_map"],
        redistributed_inbound_map=inbound_map,
    )

    suppliers = db.query(Supplier).all()
    avg_rel = float(np.mean([s.reliability_score for s in suppliers])) if suppliers else 0.9
    resilience = compute_network_resilience_score(
        stockout_predictions=live["stockout_predictions"],
        expiry_summary=expiry["summary"],
        total_inventory_units=live["total_usable_units"],
        redistribution_summary=redist,
        avg_supplier_reliability=avg_rel,
    )

    if persist_records:
        _persist_prediction_records(db, live)
        _persist_redistribution_and_procurement(db, redist, procurement)

    return {
        "demand_forecasts": live["demand_forecasts"],
        "stockout_predictions": live["stockout_predictions"],
        "expiry": expiry,
        "redistribution": redist,
        "procurement": procurement,
        "resilience": resilience,
    }
