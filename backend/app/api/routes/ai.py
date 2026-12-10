from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission, resolve_facility_scope
from app.core.rate_limit import get_client_ip
from app.db.session import get_db
from app.ml.expiry_intelligence import analyze_expiry_risks
from app.ml.pipeline import compute_live_predictions, train_and_register_all_models
from app.models.domain import ConsumptionHistory, Facility, Medicine, ModelVersion, PredictionRecord, User
from app.services.audit import log_audit_event

router = APIRouter(prefix="/api/ai", tags=["AI & Machine Learning"])


@router.post("/train")
def trigger_training(
    request: Request,
    current_user: User = Depends(require_permission("train_models")),
    db: Session = Depends(get_db),
):
    """Retrain demand forecasting and stockout classification pipelines and persist model versions."""
    result = train_and_register_all_models(db)
    log_audit_event(
        db,
        action="AI_MODELS_RETRAINED",
        resource_type="model_version",
        resource_id=result["version_tag"],
        user=current_user,
        ip_address=get_client_ip(request),
        details={"version_tag": result["version_tag"]},
    )
    return result


@router.get("/model-metrics")
def get_model_metrics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return active model version metadata and validation/test evaluation metrics."""
    versions = (
        db.query(ModelVersion)
        .filter(ModelVersion.is_active == True)
        .order_by(ModelVersion.trained_at.desc())
        .all()
    )
    return {
        "models": [
            {
                "id": mv.id,
                "model_name": mv.model_name,
                "algorithm": mv.algorithm,
                "version_tag": mv.version_tag,
                "trained_at": mv.trained_at.isoformat(),
                "dataset_rows": mv.dataset_rows,
                "train_rows": mv.train_rows,
                "val_rows": mv.val_rows,
                "test_rows": mv.test_rows,
                "metrics": mv.metrics_json,
                "feature_names": mv.feature_names_json,
            }
            for mv in versions
        ]
    }


@router.get("/demand-forecast")
def get_demand_forecast(
    facility_id: Optional[int] = Query(default=None, gt=0),
    medicine_id: Optional[int] = Query(default=None, gt=0),
    include_series: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return 7/15/30-day ML demand forecasts with 80% prediction intervals."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    live = compute_live_predictions(
        db,
        facility_id=scoped_facility_id,
        medicine_id=medicine_id,
        include_daily_series=include_series or (scoped_facility_id is not None and medicine_id is not None),
    )

    historical_tail = []
    if scoped_facility_id is not None and medicine_id is not None:
        rows = (
            db.query(ConsumptionHistory)
            .filter(
                ConsumptionHistory.facility_id == scoped_facility_id,
                ConsumptionHistory.medicine_id == medicine_id,
            )
            .order_by(ConsumptionHistory.consumption_date.desc())
            .limit(30)
            .all()
        )
        historical_tail = [
            {"date": r.consumption_date.isoformat(), "actual_consumed": r.quantity_consumed}
            for r in reversed(rows)
        ]

    return {
        "forecasts": live["demand_forecasts"],
        "historical_30d": historical_tail,
    }


@router.get("/stockout-predictions")
def get_stockout_predictions(
    facility_id: Optional[int] = Query(default=None, gt=0),
    medicine_id: Optional[int] = Query(default=None, gt=0),
    risk_category: Optional[str] = Query(default=None, pattern="^(Low|Medium|High|Critical)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return live facility-medicine stockout probabilities, risk tiers, and SHAP summaries."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    live = compute_live_predictions(db, facility_id=scoped_facility_id, medicine_id=medicine_id)
    preds = live["stockout_predictions"]
    if risk_category:
        preds = [p for p in preds if p["risk_category"] == risk_category]

    counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    for p in live["stockout_predictions"]:
        counts[p["risk_category"]] = counts.get(p["risk_category"], 0) + 1

    return {"summary": counts, "predictions": preds}


@router.get("/expiry-risks")
def get_expiry_risks(
    facility_id: Optional[int] = Query(default=None, gt=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return FEFO batch-level expiry windows and projected wastage estimates."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    return analyze_expiry_risks(db, facility_id=scoped_facility_id)


@router.get("/explanations")
def get_shap_explanations(
    facility_id: Optional[int] = Query(default=None, gt=0),
    medicine_id: Optional[int] = Query(default=None, gt=0),
    limit: int = Query(default=15, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return top SHAP TreeExplainer feature attributions for stockout predictions."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    live = compute_live_predictions(db, facility_id=scoped_facility_id, medicine_id=medicine_id)
    items = live["stockout_predictions"][:limit]
    return {
        "explanations": [
            {
                "facility_id": p["facility_id"],
                "facility_name": p["facility_name"],
                "medicine_id": p["medicine_id"],
                "medicine_name": p["medicine_name"],
                "risk_category": p["risk_category"],
                "stockout_probability": p["stockout_probability"],
                "days_to_stockout": p["days_to_stockout"],
                "shap": p["shap_explanation"],
            }
            for p in items
        ]
    }


@router.get("/prediction-history")
def get_prediction_history(
    facility_id: Optional[int] = Query(default=None, gt=0),
    limit: int = Query(default=40, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return historical persisted demand forecast and stockout risk prediction records."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    q = (
        db.query(PredictionRecord, Facility, Medicine, ModelVersion)
        .join(Facility, Facility.id == PredictionRecord.facility_id)
        .join(Medicine, Medicine.id == PredictionRecord.medicine_id)
        .join(ModelVersion, ModelVersion.id == PredictionRecord.model_version_id)
    )
    if scoped_facility_id is not None:
        q = q.filter(PredictionRecord.facility_id == scoped_facility_id)

    rows = q.order_by(PredictionRecord.created_at.desc(), PredictionRecord.id.desc()).limit(limit).all()
    return {
        "records": [
            {
                "id": pr.id,
                "facility_name": fac.name,
                "medicine_name": med.name,
                "prediction_type": pr.prediction_type,
                "horizon_days": pr.horizon_days,
                "predicted_value": pr.predicted_value,
                "probability": pr.probability,
                "risk_category": pr.risk_category,
                "days_to_stockout": pr.days_to_stockout,
                "model_algorithm": mv.algorithm,
                "model_version": mv.version_tag,
                "created_at": pr.created_at.isoformat(),
            }
            for pr, fac, med, mv in rows
        ]
    }
