from typing import Any, Dict, Optional, Tuple

import numpy as np
from sqlalchemy.orm import Session

from app.ml.expiry_intelligence import analyze_expiry_risks
from app.ml.pipeline import compute_live_predictions
from app.ml.procurement_engine import generate_procurement_recommendations
from app.ml.redistribution_optimizer import solve_redistribution_milp
from app.ml.resilience_score import compute_network_resilience_score
from app.models.domain import SimulationScenario, Supplier


def _summarize_state(
    db: Session,
    facility_id: Optional[int],
    medicine_id: Optional[int],
    demand_multiplier: float,
    supplier_delay_days: int,
    stock_depletion_pct: float,
    transport_disruption_pct: float,
) -> Dict[str, Any]:
    live = compute_live_predictions(
        db=db,
        facility_id=facility_id,
        medicine_id=medicine_id,
        demand_multiplier=demand_multiplier,
        supplier_delay_days=supplier_delay_days,
        stock_depletion_pct=stock_depletion_pct,
        include_daily_series=False,
    )
    expiry = analyze_expiry_risks(db=db, facility_id=facility_id, demand_multiplier=demand_multiplier)
    redist = solve_redistribution_milp(
        db=db,
        demand_forecast_map=live["demand_14d_map"],
        stockout_risk_map=live["stockout_risk_map"],
        horizon_days=14,
        transport_disruption_pct=transport_disruption_pct,
        stock_depletion_pct=stock_depletion_pct,
    )
    inbound_map: Dict[Tuple[int, int], int] = {}
    for rec in redist["recommendations"]:
        k = (rec["destination_facility_id"], rec["medicine_id"])
        inbound_map[k] = inbound_map.get(k, 0) + rec["recommended_qty"]

    proc = generate_procurement_recommendations(
        db=db,
        demand_forecast_map=live["demand_30d_map"],
        stockout_risk_map=live["stockout_risk_map"],
        supplier_delay_days=supplier_delay_days,
        stock_depletion_pct=stock_depletion_pct,
        redistributed_inbound_map=inbound_map,
    )
    if facility_id is not None:
        proc_recs = [r for r in proc["recommendations"] if r["facility_id"] == facility_id]
        if medicine_id is not None:
            proc_recs = [r for r in proc_recs if r["medicine_id"] == medicine_id]
        proc = {
            "count": len(proc_recs),
            "total_estimated_cost": round(sum(r["estimated_cost"] for r in proc_recs), 2),
            "total_units": sum(r["recommended_qty"] for r in proc_recs),
            "recommendations": proc_recs,
        }

    suppliers = db.query(Supplier).all()
    avg_rel = float(np.mean([s.reliability_score for s in suppliers])) if suppliers else 0.9
    resilience = compute_network_resilience_score(
        stockout_predictions=live["stockout_predictions"],
        expiry_summary=expiry["summary"],
        total_inventory_units=live["total_usable_units"],
        redistribution_summary=redist,
        avg_supplier_reliability=avg_rel,
    )

    preds = live["stockout_predictions"]
    critical_count = sum(1 for p in preds if p["risk_category"] == "Critical")
    high_count = sum(1 for p in preds if p["risk_category"] == "High")
    total_shortage_units = round(sum(p["expected_shortage_qty"] for p in preds), 1)
    total_demand_30d = round(sum(d["forecast_30d"] for d in live["demand_forecasts"]), 1)

    return {
        "total_demand_30d": total_demand_30d,
        "critical_risk_count": critical_count,
        "high_risk_count": high_count,
        "total_shortage_units": total_shortage_units,
        "redistribution_proposals": len(redist["recommendations"]),
        "redistribution_units": redist["total_units_redistributed"],
        "redistribution_transport_cost": redist["total_transport_cost"],
        "procurement_orders_needed": proc["count"],
        "procurement_units": proc["total_units"],
        "procurement_estimated_cost": proc["total_estimated_cost"],
        "expiry_wastage_units": expiry["summary"]["total_expected_wastage_units"],
        "expiry_wastage_value": expiry["summary"]["total_expected_wastage_value"],
        "resilience_score": resilience["overall_score"],
        "resilience_band": resilience["resilience_band"],
        "top_at_risk": [
            {
                "facility_name": p["facility_name"],
                "medicine_name": p["medicine_name"],
                "risk_category": p["risk_category"],
                "stockout_probability": p["stockout_probability"],
                "days_to_stockout": p["days_to_stockout"],
                "expected_shortage_qty": p["expected_shortage_qty"],
            }
            for p in preds[:8]
        ],
        "top_redistributions": redist["recommendations"][:6],
    }


def run_whatif_simulation(
    db: Session,
    name: str,
    user_id: Optional[int],
    facility_id: Optional[int] = None,
    medicine_id: Optional[int] = None,
    demand_multiplier: float = 1.0,
    supplier_delay_days: int = 0,
    stock_depletion_pct: float = 0.0,
    transport_disruption_pct: float = 0.0,
) -> Dict[str, Any]:
    """
    Execute genuine before-and-after ML & MILP recalculation under stress conditions
    and compute Counterfactual Decision Intelligence impact.
    """
    baseline = _summarize_state(
        db=db,
        facility_id=facility_id,
        medicine_id=medicine_id,
        demand_multiplier=1.0,
        supplier_delay_days=0,
        stock_depletion_pct=0.0,
        transport_disruption_pct=0.0,
    )
    simulated = _summarize_state(
        db=db,
        facility_id=facility_id,
        medicine_id=medicine_id,
        demand_multiplier=demand_multiplier,
        supplier_delay_days=supplier_delay_days,
        stock_depletion_pct=stock_depletion_pct,
        transport_disruption_pct=transport_disruption_pct,
    )

    delta = {
        "demand_30d_delta": round(simulated["total_demand_30d"] - baseline["total_demand_30d"], 1),
        "critical_risk_delta": simulated["critical_risk_count"] - baseline["critical_risk_count"],
        "high_risk_delta": simulated["high_risk_count"] - baseline["high_risk_count"],
        "shortage_units_delta": round(simulated["total_shortage_units"] - baseline["total_shortage_units"], 1),
        "redistribution_units_delta": simulated["redistribution_units"] - baseline["redistribution_units"],
        "procurement_cost_delta": round(simulated["procurement_estimated_cost"] - baseline["procurement_estimated_cost"], 2),
        "expiry_wastage_units_delta": simulated["expiry_wastage_units"] - baseline["expiry_wastage_units"],
        "resilience_score_delta": round(simulated["resilience_score"] - baseline["resilience_score"], 1),
    }

    # Counterfactual under the simulated crisis: No Intervention vs AI Redistribution + Procurement
    no_intervention_shortage = simulated["total_shortage_units"]
    mitigated_by_redist = simulated["redistribution_units"]
    post_redist_shortage = max(0.0, round(no_intervention_shortage - mitigated_by_redist, 1))
    wastage_saved = sum(r.get("estimated_expiry_saved_qty", 0) for r in simulated["top_redistributions"])
    net_savings = round(
        sum(r.get("net_benefit_score", 0.0) for r in simulated["top_redistributions"]),
        2,
    )

    counterfactual = {
        "impact_basis": "Simulated counterfactual recalculation (not historical measured outcome)",
        "without_intervention": {
            "projected_shortage_units": no_intervention_shortage,
            "critical_facilities_exposed": simulated["critical_risk_count"],
            "projected_wastage_units": simulated["expiry_wastage_units"],
        },
        "with_ai_intervention": {
            "projected_shortage_units": post_redist_shortage,
            "shortage_reduction_units": mitigated_by_redist,
            "wastage_reduction_units": wastage_saved,
            "estimated_net_financial_impact_usd": net_savings,
        },
    }

    record = SimulationScenario(
        name=name,
        created_by_user_id=user_id,
        facility_id=facility_id,
        medicine_id=medicine_id,
        demand_multiplier=demand_multiplier,
        supplier_delay_days=supplier_delay_days,
        stock_depletion_pct=stock_depletion_pct,
        transport_disruption_pct=transport_disruption_pct,
        baseline_summary_json=baseline,
        simulated_summary_json=simulated,
        delta_summary_json={"delta": delta, "counterfactual": counterfactual},
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "id": record.id,
        "name": record.name,
        "parameters": {
            "facility_id": facility_id,
            "medicine_id": medicine_id,
            "demand_multiplier": demand_multiplier,
            "supplier_delay_days": supplier_delay_days,
            "stock_depletion_pct": stock_depletion_pct,
            "transport_disruption_pct": transport_disruption_pct,
        },
        "baseline": baseline,
        "simulated": simulated,
        "delta": delta,
        "counterfactual": counterfactual,
        "created_at": record.created_at.isoformat(),
    }
