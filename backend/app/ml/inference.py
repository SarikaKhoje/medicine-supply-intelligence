from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.cache import (
    get_cached_prediction,
    load_model_bundles,
    set_cached_prediction,
)
from app.ml.demand_forecasting import CATEGORY_MAP
from app.ml.explainability import FEATURE_HUMAN_LABELS
from app.ml.stockout_prediction import STOCKOUT_FEATURE_NAMES, classify_stockout_risk
from app.models.domain import (
    ConsumptionHistory,
    Facility,
    IncomingShipment,
    Inventory,
    Medicine,
    MedicineBatch,
    Supplier,
)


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


def _build_stockout_feature_matrix(
    inputs: Dict[str, Any],
    fc_batch: Dict[str, Any],
    supplier_delay_days: int,
) -> Dict[str, Any]:
    """Assemble vectorized feature matrix for stockout classification and SHAP evaluation."""
    pairs = inputs["pairs"]
    suppliers = inputs["suppliers"]
    usable_inv = inputs["usable_inv"]
    safety_map = inputs["safety_map"]
    pred_mat = fc_batch["pred_mat"]
    hist_scaled_list = fc_batch["hist_scaled_list"]

    n_pairs = len(pairs)
    X_cls = np.zeros((n_pairs, len(STOCKOUT_FEATURE_NAMES)), dtype=np.float64)
    eff_dailies = np.zeros(n_pairs, dtype=np.float64)
    days_covers = np.zeros(n_pairs, dtype=np.float64)
    safeties = np.zeros(n_pairs, dtype=np.float64)
    eff_leads = np.zeros(n_pairs, dtype=int)
    f7_totals = np.sum(pred_mat[:, :7], axis=1)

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

    return {
        "X_cls": X_cls,
        "eff_dailies": eff_dailies,
        "days_covers": days_covers,
        "safeties": safeties,
        "eff_leads": eff_leads,
        "f7_totals": f7_totals,
    }


def _format_shap_entry(
    sv: np.ndarray,
    vals: np.ndarray,
    base_val: float,
    prob: float,
    risk_cat: str,
    fac_name: str,
    med_name: str,
    intervention: str,
) -> Dict[str, Any]:
    """Format SHAP attributions and plain-language clinical explanation for one prediction."""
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
    pos_text = ", ".join([f"{c['label']} ({c['feature_value']})" for c in top_factors if c["shap_value"] > 0][:3])
    neg_text = ", ".join([f"{c['label']} ({c['feature_value']})" for c in top_factors if c["shap_value"] < 0][:2])

    if pos_text and neg_text:
        summary = f"{fac_name} shows {risk_cat} stockout risk ({prob * 100:.1f}%) for {med_name}, driven upward primarily by {pos_text}, partially offset by {neg_text}."
    elif pos_text:
        summary = f"{fac_name} shows {risk_cat} stockout risk ({prob * 100:.1f}%) for {med_name}, driven primarily by {pos_text}."
    else:
        summary = f"{fac_name} shows {risk_cat} stockout risk ({prob * 100:.1f}%) for {med_name}, supported by protective buffers in {neg_text or 'current stock levels'}."

    return {
        "method": "SHAP TreeExplainer",
        "base_value": base_val,
        "predicted_probability": round(prob, 4),
        "risk_category": risk_cat,
        "top_contributions": top_factors,
        "all_contributions": contributions,
        "plain_language_explanation": summary,
        "suggested_corrective_action": intervention,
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
    usable_inv = inputs["usable_inv"]
    incoming_map = inputs["incoming_map"]
    pred_mat, low_mat, high_mat, step_dates = fc_batch["pred_mat"], fc_batch["low_mat"], fc_batch["high_mat"], fc_batch["step_dates"]

    feat_ctx = _build_stockout_feature_matrix(inputs, fc_batch, supplier_delay_days)
    X_cls = feat_ctx["X_cls"]

    ml_probs = stockout_bundle["model"].predict_proba(X_cls)[:, 1]
    explainer = stockout_bundle["explainer"]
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

    f15_totals = np.sum(pred_mat[:, :15], axis=1)
    f30_totals = np.sum(pred_mat, axis=1)
    l30_totals = np.sum(low_mat, axis=1)
    h30_totals = np.sum(high_mat, axis=1)

    demand_forecasts: List[Dict[str, Any]] = []
    stockout_predictions: List[Dict[str, Any]] = []
    demand_14d_map: Dict[Tuple[int, int], float] = {}
    demand_30d_map: Dict[Tuple[int, int], float] = {}
    stockout_risk_map: Dict[Tuple[int, int], Dict[str, Any]] = {}

    for i, (fac, med) in enumerate(pairs):
        k = (fac.id, med.id)
        curr_stock = int(usable_inv.get(k, 0))
        f7 = round(float(feat_ctx["f7_totals"][i]), 1)
        f15 = round(float(f15_totals[i]), 1)
        f30 = round(float(f30_totals[i]), 1)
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
            "lower_30d": round(float(l30_totals[i]), 1),
            "upper_30d": round(float(h30_totals[i]), 1),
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

        days_cover = float(feat_ctx["days_covers"][i])
        eff_lead = int(feat_ctx["eff_leads"][i])
        ml_prob = float(ml_probs[i])
        if days_cover <= 2.5:
            prob = max(ml_prob, min(0.97, 0.78 + (2.5 - days_cover) * 0.07))
        elif days_cover <= 5.0 and supplier_delay_days > 0:
            prob = max(ml_prob, 0.62)
        else:
            prob = ml_prob

        risk_cat, intervention = classify_stockout_risk(prob, days_cover, eff_lead)
        expected_shortage_14d = max(0.0, round(demand_14d_map[k] + feat_ctx["safeties"][i] * 0.4 - curr_stock - incoming_map.get(k, 0), 1))
        shap_info = _format_shap_entry(shap_mat[i], X_cls[i], base_val, prob, risk_cat, fac.name, med.name, intervention)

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
                "safety_stock": int(feat_ctx["safeties"][i]),
                "incoming_stock": incoming_map.get(k, 0),
                "avg_daily_consumption": round(float(feat_ctx["eff_dailies"][i]), 2),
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
        stockout_risk_map[k] = {"probability": round(prob, 4), "risk_category": risk_cat, "days_to_stockout": round(days_cover, 1)}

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
    ensure_ready_fn: Any = None,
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
    cached = get_cached_prediction(cache_key)
    if cached is not None:
        return cached

    if ensure_ready_fn is not None:
        ensure_ready_fn(db)
    settings = get_settings()
    demand_bundle, stockout_bundle = load_model_bundles(settings.artifacts_path)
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
    set_cached_prediction(cache_key, result)
    return result
