from typing import Any, Dict, List


def compute_network_resilience_score(
    stockout_predictions: List[Dict[str, Any]],
    expiry_summary: Dict[str, Any],
    total_inventory_units: int,
    redistribution_summary: Dict[str, Any],
    avg_supplier_reliability: float,
) -> Dict[str, Any]:
    """
    Transparent, deterministic Healthcare Network Resilience Score (0 - 100).
    Explicitly publishes formula weights and individual factor contributions.
    Disclaimer: Operational composite index for supply-chain prioritization, not a clinical standard.
    """
    total_pairs = max(1, len(stockout_predictions))
    critical_items = [p for p in stockout_predictions if p.get("is_critical")]
    critical_healthy = sum(1 for p in critical_items if p.get("risk_category") in ("Low", "Medium"))
    critical_availability_score = (critical_healthy / max(1, len(critical_items))) * 100.0

    # Predicted unmet demand ratio
    total_forecast_14 = sum(max(1.0, p.get("forecast_7d_demand", 0.0) * 2.0) for p in stockout_predictions)
    total_shortage = sum(float(p.get("expected_shortage_qty", 0.0)) for p in stockout_predictions)
    unmet_ratio = min(1.0, total_shortage / max(1.0, total_forecast_14))
    unmet_demand_score = (1.0 - unmet_ratio) * 100.0

    # Stockout exposure (% of pairs NOT in Critical/High risk)
    high_crit_count = sum(1 for p in stockout_predictions if p.get("risk_category") in ("Critical", "High"))
    stockout_exposure_score = (1.0 - (high_crit_count / total_pairs)) * 100.0

    # Transfer feasibility (how much of predicted shortage can be offset via MILP redistribution)
    redist_units = float(redistribution_summary.get("total_shortage_reduction", 0))
    if total_shortage <= 0:
        transfer_feasibility_score = 100.0
    else:
        transfer_feasibility_score = min(100.0, (redist_units / max(1.0, total_shortage)) * 100.0)

    # Expiry wastage control
    wastage_units = float(expiry_summary.get("total_expected_wastage_units", 0))
    wastage_ratio = min(1.0, wastage_units / max(1.0, float(total_inventory_units)))
    expiry_control_score = (1.0 - wastage_ratio * 2.5) * 100.0
    expiry_control_score = max(0.0, min(100.0, expiry_control_score))

    # Supplier dependency & reliability
    supplier_score = max(0.0, min(100.0, avg_supplier_reliability * 100.0))

    weights = {
        "critical_medicine_availability": 0.25,
        "predicted_demand_coverage": 0.20,
        "stockout_exposure_control": 0.20,
        "redistribution_feasibility": 0.15,
        "expiry_wastage_control": 0.10,
        "supplier_reliability": 0.10,
    }

    components = [
        {
            "factor": "Critical Medicine Availability",
            "key": "critical_medicine_availability",
            "score": round(critical_availability_score, 1),
            "weight": weights["critical_medicine_availability"],
            "weighted_contribution": round(critical_availability_score * weights["critical_medicine_availability"], 2),
            "detail": f"{critical_healthy}/{max(1, len(critical_items))} critical facility-medicine pairs at Low/Medium risk",
        },
        {
            "factor": "Predicted Demand Coverage",
            "key": "predicted_demand_coverage",
            "score": round(unmet_demand_score, 1),
            "weight": weights["predicted_demand_coverage"],
            "weighted_contribution": round(unmet_demand_score * weights["predicted_demand_coverage"], 2),
            "detail": f"{round(total_shortage, 0):.0f} units projected deficit vs {round(total_forecast_14, 0):.0f} 14d network demand",
        },
        {
            "factor": "Stockout Exposure Control",
            "key": "stockout_exposure_control",
            "score": round(stockout_exposure_score, 1),
            "weight": weights["stockout_exposure_control"],
            "weighted_contribution": round(stockout_exposure_score * weights["stockout_exposure_control"], 2),
            "detail": f"{high_crit_count} of {total_pairs} facility-medicine lines flagged High/Critical",
        },
        {
            "factor": "Redistribution Feasibility",
            "key": "redistribution_feasibility",
            "score": round(transfer_feasibility_score, 1),
            "weight": weights["redistribution_feasibility"],
            "weighted_contribution": round(transfer_feasibility_score * weights["redistribution_feasibility"], 2),
            "detail": f"{int(redist_units)} shortage units offsettable via constrained inter-facility transfers",
        },
        {
            "factor": "Expiry Wastage Control",
            "key": "expiry_wastage_control",
            "score": round(expiry_control_score, 1),
            "weight": weights["expiry_wastage_control"],
            "weighted_contribution": round(expiry_control_score * weights["expiry_wastage_control"], 2),
            "detail": f"{int(wastage_units)} units projected at expiry risk across {max(1, total_inventory_units)} usable units",
        },
        {
            "factor": "Supplier Reliability",
            "key": "supplier_reliability",
            "score": round(supplier_score, 1),
            "weight": weights["supplier_reliability"],
            "weighted_contribution": round(supplier_score * weights["supplier_reliability"], 2),
            "detail": f"Network mean supplier reliability score {avg_supplier_reliability:.2f}",
        },
    ]

    overall = round(sum(c["weighted_contribution"] for c in components), 1)
    band = "Resilient" if overall >= 80 else ("Moderate Stress" if overall >= 62 else "Vulnerable")

    return {
        "overall_score": overall,
        "resilience_band": band,
        "methodology_note": (
            "Weighted operational composite index (0-100) derived from live inventory, ML stockout probabilities, "
            "MILP transfer feasibility, FEFO wastage projections, and supplier reliability. Operational metric only."
        ),
        "components": components,
    }
