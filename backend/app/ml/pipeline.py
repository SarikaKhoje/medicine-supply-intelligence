from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging_config import logger
from app.ml.demand_forecasting import (
    CATEGORY_MAP,
    train_demand_forecasting_models,
)
from app.ml.explainability import FEATURE_HUMAN_LABELS, build_tree_explainer
from app.ml.expiry_intelligence import analyze_expiry_risks
from app.ml.procurement_engine import generate_procurement_recommendations
from app.ml.redistribution_optimizer import solve_redistribution_milp
from app.ml.resilience_score import compute_network_resilience_score
from app.ml.stockout_prediction import (
    STOCKOUT_FEATURE_NAMES,
    classify_stockout_risk,
    train_stockout_models,
)
from app.models.domain import (
    ConsumptionHistory,
    Facility,
    IncomingShipment,
    Inventory,
    Medicine,
    MedicineBatch,
    ModelVersion,
    PredictionRecord,
    ProcurementRecommendation,
    RedistributionRecommendation,
    Supplier,
    TransferProposal,
)

# In-memory cache of loaded joblib bundles + SHAP explainer & short-lived inference cache
_MODEL_CACHE: Dict[str, Any] = {}
_PREDICTION_CACHE: Dict[Tuple[Any, ...], Tuple[float, Dict[str, Any]]] = {}
_CACHE_LOCK = threading.Lock()
_PREDICTION_CACHE_TTL_SECONDS = 60.0


def clear_model_cache() -> None:
    with _CACHE_LOCK:
        _MODEL_CACHE.clear()
        _PREDICTION_CACHE.clear()


def invalidate_prediction_cache() -> None:
    """Clear cached inference snapshots after inventory, facility, transfer, or model mutations."""
    with _CACHE_LOCK:
        _PREDICTION_CACHE.clear()


def _load_bundles(artifacts_dir: Path) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    demand_path = artifacts_dir / "demand_forecast_bundle.joblib"
    stockout_path = artifacts_dir / "stockout_classifier_bundle.joblib"

    with _CACHE_LOCK:
        if "demand" not in _MODEL_CACHE and demand_path.exists():
            _MODEL_CACHE["demand"] = joblib.load(demand_path)
        if "stockout" not in _MODEL_CACHE and stockout_path.exists():
            bundle = joblib.load(stockout_path)
            bundle["explainer"] = build_tree_explainer(bundle["model"])
            _MODEL_CACHE["stockout"] = bundle

        if "demand" not in _MODEL_CACHE or "stockout" not in _MODEL_CACHE:
            raise RuntimeError("ML model artifacts are not trained yet.")

        return _MODEL_CACHE["demand"], _MODEL_CACHE["stockout"]


def train_and_register_all_models(db: Session) -> Dict[str, Any]:
    """Train demand forecasting & stockout models, save artifacts, record ModelVersion rows, and refresh predictions."""
    settings = get_settings()
    artifacts_dir = settings.artifacts_path
    clear_model_cache()

    demand_res = train_demand_forecasting_models(db, artifacts_dir, seed=settings.RANDOM_SEED)
    stockout_res = train_stockout_models(db, artifacts_dir, seed=settings.RANDOM_SEED)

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


def ensure_models_ready(db: Session) -> None:
    settings = get_settings()
    demand_path = settings.artifacts_path / "demand_forecast_bundle.joblib"
    stockout_path = settings.artifacts_path / "stockout_classifier_bundle.joblib"
    has_mv = db.query(ModelVersion).filter(ModelVersion.is_active == True).count() >= 2
    if not demand_path.exists() or not stockout_path.exists() or not has_mv:
        train_and_register_all_models(db)


def _load_prediction_inputs(
    db: Session,
    facility_id: Optional[int],
    medicine_id: Optional[int],
    stock_depletion_pct: float,
    today: date,
) -> Dict[str, Any]:
    """Load scoped facilities, medicines, suppliers, usable stock, history, and incoming shipments."""
    facilities = db.query(Facility).filter(Facility.is_active == True).all()
    if facility_id is not None:
        facilities = [f for f in facilities if f.id == facility_id]

    medicines = db.query(Medicine).all()
    if medicine_id is not None:
        medicines = [m for m in medicines if m.id == medicine_id]

    suppliers = {s.id: s for s in db.query(Supplier).all()}

    inv_rows = (
        db.query(Inventory, MedicineBatch)
        .join(MedicineBatch, MedicineBatch.id == Inventory.batch_id)
        .filter(Inventory.quantity_on_hand > 0)
        .all()
    )
    depletion_factor = max(0.0, 1.0 - stock_depletion_pct / 100.0)
    usable_inv: Dict[Tuple[int, int], int] = {}
    safety_map: Dict[Tuple[int, int], int] = {}
    for inv, batch in inv_rows:
        if (batch.expiry_date - today).days <= 0 or batch.quality_status != "approved":
            continue
        k = (inv.facility_id, inv.medicine_id)
        usable_inv[k] = usable_inv.get(k, 0) + int(
            round(max(0, inv.quantity_on_hand - inv.reserved_quantity) * depletion_factor)
        )
        safety_map[k] = max(safety_map.get(k, 0), inv.safety_stock)

    cutoff_35 = today - timedelta(days=36)
    cons_rows = (
        db.query(
            ConsumptionHistory.facility_id,
            ConsumptionHistory.medicine_id,
            ConsumptionHistory.consumption_date,
            ConsumptionHistory.quantity_consumed,
        )
        .filter(ConsumptionHistory.consumption_date >= cutoff_35)
        .order_by(ConsumptionHistory.consumption_date.asc())
        .all()
    )
    history_map: Dict[Tuple[int, int], List[float]] = {}
    last_date_map: Dict[Tuple[int, int], date] = {}
    for fid, mid, cdate, qty in cons_rows:
        k = (fid, mid)
        history_map.setdefault(k, []).append(float(qty))
        last_date_map[k] = cdate

    incoming_map: Dict[Tuple[int, int], int] = {}
    for shp in db.query(IncomingShipment).filter(IncomingShipment.status.in_(["scheduled", "in_transit", "delayed"])).all():
        k = (shp.facility_id, shp.medicine_id)
        incoming_map[k] = incoming_map.get(k, 0) + shp.quantity

    return {
        "pairs": [(fac, med) for fac in facilities for med in medicines],
        "suppliers": suppliers,
        "usable_inv": usable_inv,
        "safety_map": safety_map,
        "history_map": history_map,
        "last_date_map": last_date_map,
        "incoming_map": incoming_map,
    }


def _forecast_batch_30d(
    pairs: List[Tuple[Facility, Medicine]],
    history_map: Dict[Tuple[int, int], List[float]],
    last_date_map: Dict[Tuple[int, int], date],
    usable_inv: Dict[Tuple[int, int], int],
    demand_bundle: Dict[str, Any],
    demand_multiplier: float,
    today: date,
) -> Dict[str, Any]:
    """Run vectorized 30-day iterative forecasting + 80% prediction intervals across all pairs."""
    d_model = demand_bundle["model"]
    q10_model = demand_bundle["q10_model"]
    q90_model = demand_bundle["q90_model"]

    n_pairs = len(pairs)
    buf = np.zeros((n_pairs, 35 + 30), dtype=np.float64)
    inv_sim = np.zeros(n_pairs, dtype=np.float64)
    last_dates: List[date] = []
    hist_scaled_list: List[np.ndarray] = []

    for i, (fac, med) in enumerate(pairs):
        k = (fac.id, med.id)
        hist = history_map.get(k, [10.0] * 30)
        tail = hist[-35:] if len(hist) >= 35 else ([float(np.mean(hist) if hist else 5.0)] * (35 - len(hist)) + list(hist))
        buf[i, :35] = np.asarray(tail, dtype=np.float64)
        inv_sim[i] = float(usable_inv.get(k, 0))
        last_dates.append(last_date_map.get(k, today - timedelta(days=1)))
        hist_scaled_list.append(np.asarray(hist, dtype=np.float64) * demand_multiplier)

    fac_ids = np.array([float(fac.id) for fac, _ in pairs], dtype=np.float64)
    med_ids = np.array([float(med.id) for _, med in pairs], dtype=np.float64)
    cat_codes = np.array([float(CATEGORY_MAP.get(med.category, 0)) for _, med in pairs], dtype=np.float64)
    crit_flags = np.array([1.0 if med.is_critical else 0.0 for _, med in pairs], dtype=np.float64)

    pred_mat = np.zeros((n_pairs, 30), dtype=np.float64)
    low_mat = np.zeros((n_pairs, 30), dtype=np.float64)
    high_mat = np.zeros((n_pairs, 30), dtype=np.float64)
    step_dates: List[List[str]] = [[] for _ in range(n_pairs)]

    for step in range(30):
        pos = 35 + step
        target_dts = [ld + timedelta(days=step + 1) for ld in last_dates]
        for i, dt in enumerate(target_dts):
            step_dates[i].append(dt.isoformat())

        dows = np.array([float(dt.weekday()) for dt in target_dts], dtype=np.float64)
        months = np.array([float(dt.month) for dt in target_dts], dtype=np.float64)
        doys = np.array([float(dt.timetuple().tm_yday) for dt in target_dts], dtype=np.float64)

        w7 = buf[:, pos - 7 : pos]
        w14 = buf[:, pos - 14 : pos]
        w30 = buf[:, pos - 30 : pos]

        X_step = np.column_stack(
            [
                fac_ids,
                med_ids,
                cat_codes,
                crit_flags,
                dows,
                months,
                np.sin(2.0 * np.pi * doys / 365.0),
                np.cos(2.0 * np.pi * doys / 365.0),
                buf[:, pos - 1],
                buf[:, pos - 7],
                buf[:, pos - 14],
                buf[:, pos - 30],
                np.mean(w7, axis=1),
                np.mean(w14, axis=1),
                np.mean(w30, axis=1),
                np.std(w7, axis=1, ddof=1),
                np.std(w30, axis=1, ddof=1),
                np.maximum(0.0, inv_sim),
            ]
        )
        p_step = np.clip(d_model.predict(X_step), 0.0, None) * demand_multiplier
        l_step = np.clip(q10_model.predict(X_step), 0.0, None) * demand_multiplier
        h_step = np.maximum(p_step, np.clip(q90_model.predict(X_step), 0.0, None) * demand_multiplier)
        l_step = np.minimum(l_step, p_step)

        pred_mat[:, step] = p_step
        low_mat[:, step] = l_step
        high_mat[:, step] = h_step
        buf[:, pos] = p_step
        inv_sim = np.maximum(0.0, inv_sim - p_step)

    return {
        "pred_mat": pred_mat,
        "low_mat": low_mat,
        "high_mat": high_mat,
        "step_dates": step_dates,
        "hist_scaled_list": hist_scaled_list,
    }


def _score_stockout_and_shap(
    inputs: Dict[str, Any],
    fc_batch: Dict[str, Any],
    stockout_bundle: Dict[str, Any],
    supplier_delay_days: int,
    include_daily_series: bool,
) -> Dict[str, Any]:
    """Compute stockout probabilities, batch SHAP TreeExplainer attributions, and structured outputs."""
    pairs = inputs["pairs"]
    suppliers = inputs["suppliers"]
    usable_inv = inputs["usable_inv"]
    safety_map = inputs["safety_map"]
    incoming_map = inputs["incoming_map"]

    pred_mat = fc_batch["pred_mat"]
    low_mat = fc_batch["low_mat"]
    high_mat = fc_batch["high_mat"]
    step_dates = fc_batch["step_dates"]
    hist_scaled_list = fc_batch["hist_scaled_list"]

    n_pairs = len(pairs)
    X_cls = np.zeros((n_pairs, len(STOCKOUT_FEATURE_NAMES)), dtype=np.float64)
    eff_dailies = np.zeros(n_pairs, dtype=np.float64)
    days_covers = np.zeros(n_pairs, dtype=np.float64)
    safeties = np.zeros(n_pairs, dtype=np.float64)
    eff_leads = np.zeros(n_pairs, dtype=int)

    f7_totals = np.sum(pred_mat[:, :7], axis=1)
    f15_totals = np.sum(pred_mat[:, :15], axis=1)
    f30_totals = np.sum(pred_mat, axis=1)
    l30_totals = np.sum(low_mat, axis=1)
    h30_totals = np.sum(high_mat, axis=1)

    for i, (fac, med) in enumerate(pairs):
        k = (fac.id, med.id)
        curr_stock = float(usable_inv.get(k, 0))
        sup = suppliers[med.primary_supplier_id]
        hs = hist_scaled_list[i]
        avg_7 = float(np.mean(hs[-7:])) if len(hs) else 1.0
        avg_30 = float(np.mean(hs[-30:])) if len(hs) else 1.0
        std_14 = float(np.std(hs[-14:], ddof=1)) if len(hs[-14:]) > 1 else 0.0
        cv = std_14 / max(avg_30, 0.25)
        eff_daily = max(0.25, max(avg_7, float(f7_totals[i]) / 7.0))
        days_cover = curr_stock / eff_daily
        safety = float(safety_map.get(k, max(12, int(round(avg_30 * 5.0)))))
        eff_lead = sup.lead_time_days + supplier_delay_days

        eff_dailies[i] = eff_daily
        days_covers[i] = days_cover
        safeties[i] = safety
        eff_leads[i] = eff_lead
        X_cls[i] = [
            curr_stock,
            avg_7,
            avg_30,
            std_14,
            cv,
            days_cover,
            float(f7_totals[i]),
            float(eff_lead),
            float(sup.on_time_rate),
            safety,
            curr_stock / max(safety, 1.0),
            float(fac.bed_capacity),
            1.0 if med.is_critical else 0.0,
        ]

    cls_model = stockout_bundle["model"]
    explainer = stockout_bundle["explainer"]
    ml_probs = cls_model.predict_proba(X_cls)[:, 1]
    raw_shap_batch = explainer.shap_values(X_cls)

    if isinstance(raw_shap_batch, list):
        shap_mat = np.asarray(raw_shap_batch[1], dtype=float)
        ev = explainer.expected_value[1] if isinstance(explainer.expected_value, (list, np.ndarray)) else explainer.expected_value
    else:
        arr_s = np.asarray(raw_shap_batch, dtype=float)
        if arr_s.ndim == 3:
            shap_mat = arr_s[:, :, 1]
            ev = explainer.expected_value[1] if isinstance(explainer.expected_value, (list, np.ndarray)) and len(explainer.expected_value) > 1 else explainer.expected_value
        else:
            shap_mat = arr_s
            ev = explainer.expected_value[0] if isinstance(explainer.expected_value, (list, np.ndarray)) else explainer.expected_value
    base_val = round(float(np.asarray(ev).item()), 5)

    demand_forecasts: List[Dict[str, Any]] = []
    stockout_predictions: List[Dict[str, Any]] = []
    demand_14d_map: Dict[Tuple[int, int], float] = {}
    demand_30d_map: Dict[Tuple[int, int], float] = {}
    stockout_risk_map: Dict[Tuple[int, int], Dict[str, Any]] = {}

    for i, (fac, med) in enumerate(pairs):
        k = (fac.id, med.id)
        curr_stock = int(usable_inv.get(k, 0))
        f7 = round(float(f7_totals[i]), 1)
        f15 = round(float(f15_totals[i]), 1)
        f30 = round(float(f30_totals[i]), 1)
        l30 = round(float(l30_totals[i]), 1)
        h30 = round(float(h30_totals[i]), 1)

        demand_14d_map[k] = f15 * (14.0 / 15.0)
        demand_30d_map[k] = f30

        fc_entry: Dict[str, Any] = {
            "facility_id": fac.id,
            "facility_name": fac.name,
            "facility_code": fac.code,
            "medicine_id": med.id,
            "medicine_name": med.name,
            "medicine_sku": med.sku,
            "category": med.category,
            "is_critical": med.is_critical,
            "current_stock": curr_stock,
            "forecast_7d": f7,
            "forecast_15d": f15,
            "forecast_30d": f30,
            "lower_30d": l30,
            "upper_30d": h30,
            "avg_daily_forecast": round(f30 / 30.0, 2),
        }
        if include_daily_series:
            fc_entry["daily_forecast"] = [
                {
                    "date": step_dates[i][s],
                    "day_offset": s + 1,
                    "predicted": round(float(pred_mat[i, s]), 2),
                    "lower_bound": round(float(low_mat[i, s]), 2),
                    "upper_bound": round(float(high_mat[i, s]), 2),
                }
                for s in range(30)
            ]
        demand_forecasts.append(fc_entry)

        days_cover = float(days_covers[i])
        eff_lead = int(eff_leads[i])
        ml_prob = float(ml_probs[i])
        if days_cover <= 2.5:
            prob = max(ml_prob, min(0.97, 0.78 + (2.5 - days_cover) * 0.07))
        elif days_cover <= 5.0 and supplier_delay_days > 0:
            prob = max(ml_prob, 0.62)
        else:
            prob = ml_prob

        risk_cat, intervention = classify_stockout_risk(prob, days_cover, eff_lead)
        expected_shortage_14d = max(0.0, round(demand_14d_map[k] + safeties[i] * 0.4 - curr_stock - incoming_map.get(k, 0), 1))

        sv = shap_mat[i]
        vals = X_cls[i]
        contributions = [
            {
                "feature": fname,
                "label": FEATURE_HUMAN_LABELS.get(fname, fname),
                "feature_value": round(float(vals[idx]), 3),
                "shap_value": round(float(sv[idx]), 5),
                "direction": "increases_risk" if float(sv[idx]) > 0 else "reduces_risk",
            }
            for idx, fname in enumerate(STOCKOUT_FEATURE_NAMES)
        ]
        contributions.sort(key=lambda c: abs(c["shap_value"]), reverse=True)
        top_factors = contributions[:6]
        pos_drivers = [c for c in top_factors if c["shap_value"] > 0][:3]
        neg_drivers = [c for c in top_factors if c["shap_value"] < 0][:2]
        pos_text = ", ".join(f"{c['label']} ({c['feature_value']})" for c in pos_drivers)
        neg_text = ", ".join(f"{c['label']} ({c['feature_value']})" for c in neg_drivers)

        if pos_text and neg_text:
            summary = f"{fac.name} shows {risk_cat} stockout risk ({prob * 100:.1f}%) for {med.name}, driven upward primarily by {pos_text}, partially offset by {neg_text}."
        elif pos_text:
            summary = f"{fac.name} shows {risk_cat} stockout risk ({prob * 100:.1f}%) for {med.name}, driven primarily by {pos_text}."
        else:
            summary = f"{fac.name} shows {risk_cat} stockout risk ({prob * 100:.1f}%) for {med.name}, supported by protective buffers in {neg_text or 'current stock levels'}."

        shap_info = {
            "method": "SHAP TreeExplainer",
            "base_value": base_val,
            "predicted_probability": round(prob, 4),
            "risk_category": risk_cat,
            "top_contributions": top_factors,
            "all_contributions": contributions,
            "plain_language_explanation": summary,
            "suggested_corrective_action": intervention,
        }

        stockout_predictions.append(
            {
                "facility_id": fac.id,
                "facility_name": fac.name,
                "facility_code": fac.code,
                "medicine_id": med.id,
                "medicine_name": med.name,
                "medicine_sku": med.sku,
                "category": med.category,
                "is_critical": med.is_critical,
                "current_stock": curr_stock,
                "safety_stock": int(safeties[i]),
                "incoming_stock": incoming_map.get(k, 0),
                "avg_daily_consumption": round(float(eff_dailies[i]), 2),
                "forecast_7d_demand": f7,
                "supplier_lead_time_days": eff_lead,
                "stockout_probability": round(prob, 4),
                "risk_category": risk_cat,
                "days_to_stockout": round(days_cover, 1),
                "expected_shortage_qty": expected_shortage_14d,
                "recommended_intervention": intervention,
                "shap_explanation": shap_info,
            }
        )
        stockout_risk_map[k] = {
            "probability": round(prob, 4),
            "risk_category": risk_cat,
            "days_to_stockout": round(days_cover, 1),
        }

    risk_order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    stockout_predictions.sort(key=lambda x: (risk_order.get(x["risk_category"], 4), -x["stockout_probability"], x["days_to_stockout"]))

    return {
        "demand_forecasts": demand_forecasts,
        "stockout_predictions": stockout_predictions,
        "demand_14d_map": demand_14d_map,
        "demand_30d_map": demand_30d_map,
        "stockout_risk_map": stockout_risk_map,
        "total_usable_units": sum(usable_inv.values()),
    }


def compute_live_predictions(
    db: Session,
    facility_id: Optional[int] = None,
    medicine_id: Optional[int] = None,
    demand_multiplier: float = 1.0,
    supplier_delay_days: int = 0,
    stock_depletion_pct: float = 0.0,
    include_daily_series: bool = False,
) -> Dict[str, Any]:
    """Run (or serve TTL-cached) live ML inference + SHAP across scoped facility-medicine pairs."""
    cache_key = (
        facility_id,
        medicine_id,
        round(float(demand_multiplier), 4),
        int(supplier_delay_days),
        round(float(stock_depletion_pct), 4),
        bool(include_daily_series),
    )
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _PREDICTION_CACHE.get(cache_key)
        if cached and (now - cached[0]) < _PREDICTION_CACHE_TTL_SECONDS:
            return cached[1]

    settings = get_settings()
    ensure_models_ready(db)
    demand_bundle, stockout_bundle = _load_bundles(settings.artifacts_path)
    today = date.today()

    inputs = _load_prediction_inputs(db, facility_id, medicine_id, stock_depletion_pct, today)
    if not inputs["pairs"]:
        return {
            "demand_forecasts": [],
            "stockout_predictions": [],
            "demand_14d_map": {},
            "demand_30d_map": {},
            "stockout_risk_map": {},
            "total_usable_units": sum(inputs["usable_inv"].values()),
        }

    fc_batch = _forecast_batch_30d(
        pairs=inputs["pairs"],
        history_map=inputs["history_map"],
        last_date_map=inputs["last_date_map"],
        usable_inv=inputs["usable_inv"],
        demand_bundle=demand_bundle,
        demand_multiplier=demand_multiplier,
        today=today,
    )
    result = _score_stockout_and_shap(
        inputs=inputs,
        fc_batch=fc_batch,
        stockout_bundle=stockout_bundle,
        supplier_delay_days=supplier_delay_days,
        include_daily_series=include_daily_series,
    )

    with _CACHE_LOCK:
        _PREDICTION_CACHE[cache_key] = (time.monotonic(), result)

    return result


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
        mv_demand = db.query(ModelVersion).filter(ModelVersion.model_name == "demand_forecasting", ModelVersion.is_active == True).first()
        mv_stock = db.query(ModelVersion).filter(ModelVersion.model_name == "stockout_prediction", ModelVersion.is_active == True).first()

        if mv_demand and mv_stock:
            fc_map = {(d["facility_id"], d["medicine_id"]): d for d in live["demand_forecasts"]}
            pred_objs: List[PredictionRecord] = []
            for sp in live["stockout_predictions"]:
                k = (sp["facility_id"], sp["medicine_id"])
                fc = fc_map[k]
                pred_objs.append(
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
                    )
                )
                pred_objs.append(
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
                    )
                )
            db.bulk_save_objects(pred_objs)

        db.query(TransferProposal).filter(TransferProposal.status == "pending_approval").delete(synchronize_session=False)
        db.query(RedistributionRecommendation).filter(RedistributionRecommendation.status == "proposed").delete(synchronize_session=False)
        db.flush()

        for r in redist["recommendations"]:
            rr = RedistributionRecommendation(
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
            db.add(rr)
            db.flush()
            db.add(
                TransferProposal(
                    recommendation_id=rr.id,
                    source_facility_id=rr.source_facility_id,
                    destination_facility_id=rr.destination_facility_id,
                    medicine_id=rr.medicine_id,
                    batch_id=rr.batch_id,
                    quantity=rr.recommended_qty,
                    status="pending_approval",
                )
            )

        db.query(ProcurementRecommendation).filter(ProcurementRecommendation.status == "recommended").delete(synchronize_session=False)
        db.flush()
        for pr in procurement["recommendations"]:
            db.add(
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
            )
        db.commit()

    return {
        "demand_forecasts": live["demand_forecasts"],
        "stockout_predictions": live["stockout_predictions"],
        "expiry": expiry,
        "redistribution": redist,
        "procurement": procurement,
        "resilience": resilience,
    }
