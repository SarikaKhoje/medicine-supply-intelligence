from typing import Any, Dict, List

import numpy as np
import shap

FEATURE_HUMAN_LABELS = {
    "current_stock": "Current usable inventory",
    "avg_daily_consumption_7d": "Recent 7-day daily demand",
    "avg_daily_consumption_30d": "30-day baseline daily demand",
    "demand_std_14d": "14-day demand volatility",
    "demand_cv": "Demand variability coefficient",
    "days_of_cover": "Estimated days of inventory cover",
    "forecast_7d_demand": "Predicted 7-day demand",
    "supplier_lead_time": "Supplier delivery lead time",
    "supplier_on_time_rate": "Supplier on-time reliability",
    "safety_stock": "Configured safety stock buffer",
    "stock_to_safety_ratio": "Stock-to-safety buffer ratio",
    "bed_capacity": "Facility bed capacity scale",
    "is_critical": "Critical-care medicine priority",
    "rolling_mean_7d": "Recent 7-day rolling consumption",
    "rolling_mean_30d": "30-day rolling consumption",
    "prev_1d_demand": "Prior day consumption",
}


def build_tree_explainer(model: Any) -> shap.TreeExplainer:
    """Initialize a SHAP TreeExplainer instance for tree-based sklearn ensembles."""
    return shap.TreeExplainer(model)


def explain_stockout_prediction(
    explainer: shap.TreeExplainer,
    feature_vector: np.ndarray,
    feature_names: List[str],
    probability: float,
    risk_category: str,
    facility_name: str,
    medicine_name: str,
    recommended_intervention: str,
) -> Dict[str, Any]:
    """Compute genuine SHAP feature attributions for a single stockout prediction."""
    raw_shap = explainer.shap_values(feature_vector)

    # Handle different SHAP output shapes across RandomForestClassifier vs GradientBoostingClassifier
    if isinstance(raw_shap, list):
        # Class 1 (stockout) SHAP values
        sv = np.asarray(raw_shap[1][0], dtype=float)
        base_val = explainer.expected_value[1] if isinstance(explainer.expected_value, (list, np.ndarray)) else explainer.expected_value
    else:
        arr = np.asarray(raw_shap, dtype=float)
        if arr.ndim == 3:
            sv = arr[0, :, 1]
            ev = explainer.expected_value
            base_val = ev[1] if isinstance(ev, (list, np.ndarray)) and len(ev) > 1 else ev
        else:
            sv = arr[0]
            ev = explainer.expected_value
            base_val = ev[0] if isinstance(ev, (list, np.ndarray)) else ev

    vals = feature_vector[0]
    contributions = []
    for idx, fname in enumerate(feature_names):
        s_val = float(sv[idx])
        contributions.append(
            {
                "feature": fname,
                "label": FEATURE_HUMAN_LABELS.get(fname, fname),
                "feature_value": round(float(vals[idx]), 3),
                "shap_value": round(s_val, 5),
                "direction": "increases_risk" if s_val > 0 else "reduces_risk",
            }
        )

    contributions.sort(key=lambda c: abs(c["shap_value"]), reverse=True)
    top_factors = contributions[:6]

    pos_drivers = [c for c in top_factors if c["shap_value"] > 0][:3]
    neg_drivers = [c for c in top_factors if c["shap_value"] < 0][:2]

    pos_text = ", ".join(f"{c['label']} ({c['feature_value']})" for c in pos_drivers)
    neg_text = ", ".join(f"{c['label']} ({c['feature_value']})" for c in neg_drivers)

    if pos_text and neg_text:
        summary = (
            f"{facility_name} shows {risk_category} stockout risk ({probability * 100:.1f}%) for {medicine_name}, "
            f"driven upward primarily by {pos_text}, partially offset by {neg_text}."
        )
    elif pos_text:
        summary = (
            f"{facility_name} shows {risk_category} stockout risk ({probability * 100:.1f}%) for {medicine_name}, "
            f"driven primarily by {pos_text}."
        )
    else:
        summary = (
            f"{facility_name} shows {risk_category} stockout risk ({probability * 100:.1f}%) for {medicine_name}, "
            f"supported by protective buffers in {neg_text or 'current stock levels'}."
        )

    return {
        "method": "SHAP TreeExplainer",
        "base_value": round(float(np.asarray(base_val).item()), 5),
        "predicted_probability": round(float(probability), 4),
        "risk_category": risk_category,
        "top_contributions": top_factors,
        "all_contributions": contributions,
        "plain_language_explanation": summary,
        "suggested_corrective_action": recommended_intervention,
    }
