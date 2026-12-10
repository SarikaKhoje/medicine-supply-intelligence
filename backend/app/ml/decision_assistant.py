from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.ml.expiry_intelligence import analyze_expiry_risks
from app.ml.pipeline import compute_live_predictions
from app.ml.procurement_engine import generate_procurement_recommendations
from app.ml.redistribution_optimizer import solve_redistribution_milp
from app.ml.simulator import run_whatif_simulation
from app.models.domain import Facility, Medicine

GROUNDED_SOURCE_LABEL = "Live SQLAlchemy DB + Trained ML Models + SHAP + HiGHS MILP"


def _handle_simulation_query(
    db: Session,
    q: str,
    facility_id: Optional[int],
    medicine_id: Optional[int],
    user_id: Optional[int],
) -> Tuple[str, List[str], List[Dict[str, Any]]]:
    """Run a grounded what-if simulation for surge or supplier-delay questions."""
    delay = 5 if "delay" in q else 0
    mult = 1.5 if "50%" in q else (2.0 if "100%" in q else (1.3 if ("30%" in q or "increase" in q or "surge" in q) else 1.0))
    if delay == 0 and mult == 1.0:
        delay = 4
    sim = run_whatif_simulation(
        db=db,
        name=f"Assistant Query Simulation ({mult}x demand, +{delay}d delay)",
        user_id=user_id,
        facility_id=facility_id,
        medicine_id=medicine_id,
        demand_multiplier=mult,
        supplier_delay_days=delay,
    )
    b, s, d = sim["baseline"], sim["simulated"], sim["delta"]
    lines = [
        f"Simulated scenario ({mult:.1f}x demand, +{delay}d supplier delay):",
        f"- Critical stockout alerts change from {b['critical_risk_count']} to {s['critical_risk_count']} ({d['critical_risk_delta']:+d}).",
        f"- Projected 14-day shortage increases from {b['total_shortage_units']} to {s['total_shortage_units']} units ({d['shortage_units_delta']:+.1f}).",
        f"- Network Resilience Score shifts from {b['resilience_score']} to {s['resilience_score']} ({d['resilience_score_delta']:+.1f} pts).",
        f"- MILP optimizer proposes {s['redistribution_units']} units across {s['redistribution_proposals']} transfers to offset crisis shortages.",
    ]
    return "simulation_impact", lines, s["top_at_risk"][:5]


def _handle_shap_query(filtered_preds: List[Dict[str, Any]]) -> Tuple[str, List[str], List[Dict[str, Any]]]:
    """Explain top stockout risks using live SHAP TreeExplainer attributions."""
    top_risks = [p for p in filtered_preds if p["risk_category"] in ("Critical", "High")] or filtered_preds[:3]
    if not top_risks:
        return "shap_explanation", ["No matching risk records found for the selected filter."], []
    lines = ["SHAP TreeExplainer root-cause breakdown for top at-risk items:"]
    records: List[Dict[str, Any]] = []
    for item in top_risks[:4]:
        shap_exp = item["shap_explanation"]
        lines.append(f"- {shap_exp['plain_language_explanation']} Recommended action: {item['recommended_intervention']}")
        records.append(
            {
                "facility": item["facility_name"],
                "medicine": item["medicine_name"],
                "risk": item["risk_category"],
                "probability": item["stockout_probability"],
                "days_to_stockout": item["days_to_stockout"],
                "top_shap_drivers": shap_exp["top_contributions"][:3],
            }
        )
    return "shap_explanation", lines, records


def _handle_expiry_query(db: Session, facility_id: Optional[int]) -> Tuple[str, List[str], List[Dict[str, Any]]]:
    """Summarize near-expiry batches and FEFO wastage estimates."""
    exp = analyze_expiry_risks(db, facility_id=facility_id)
    s = exp["summary"]
    lines = [
        f"Expiry Intelligence Summary: {s['within_7_days']} batches expire within 7 days, "
        f"{s['within_15_days']} within 15 days, and {s['within_30_days']} within 30 days. "
        f"Projected wastage without transfer is {s['total_expected_wastage_units']} units (${s['total_expected_wastage_value']:.2f})."
    ]
    records: List[Dict[str, Any]] = []
    for b in exp["batches"][:5]:
        lines.append(
            f"- {b['medicine_name']} at {b['facility_name']} (Batch {b['batch_number']}): {b['quantity_on_hand']} units, "
            f"{b['remaining_days']}d left, projected wastage {b['expected_wastage_units']} units."
        )
        records.append(b)
    return "expiry_intelligence", lines, records


def _handle_redistribution_query(
    db: Session,
    live: Dict[str, Any],
    facility_scope_id: Optional[int],
    matched_med_id: Optional[int],
) -> Tuple[str, List[str], List[Dict[str, Any]]]:
    """Recommend optimal constrained inter-facility transfers using HiGHS MILP."""
    redist = solve_redistribution_milp(
        db=db,
        demand_forecast_map=live["demand_14d_map"],
        stockout_risk_map=live["stockout_risk_map"],
    )
    recs = redist["recommendations"]
    if facility_scope_id is not None:
        recs = [r for r in recs if r["source_facility_id"] == facility_scope_id or r["destination_facility_id"] == facility_scope_id]
    if matched_med_id is not None:
        recs = [r for r in recs if r["medicine_id"] == matched_med_id]

    if not recs:
        return "redistribution_optimization", [
            "No feasible inter-facility transfers are currently required under reserve and expiry safety constraints."
        ], []
    lines = [f"MILP Optimizer recommends {len(recs)} feasible transfers totaling {sum(r['recommended_qty'] for r in recs)} units:"]
    lines.extend(f"- {r['explanation_text']}" for r in recs[:5])
    return "redistribution_optimization", lines, recs[:5]


def _handle_procurement_query(
    db: Session,
    live: Dict[str, Any],
    matched_fac_id: Optional[int],
    matched_med_id: Optional[int],
) -> Tuple[str, List[str], List[Dict[str, Any]]]:
    """Summarize replenishment order recommendations honoring MOQ and incoming stock."""
    proc = generate_procurement_recommendations(
        db=db,
        demand_forecast_map=live["demand_30d_map"],
        stockout_risk_map=live["stockout_risk_map"],
    )
    recs = proc["recommendations"]
    if matched_fac_id is not None:
        recs = [r for r in recs if r["facility_id"] == matched_fac_id]
    if matched_med_id is not None:
        recs = [r for r in recs if r["medicine_id"] == matched_med_id]

    lines = [
        f"Procurement Engine recommends {len(recs)} purchase orders totaling {sum(r['recommended_qty'] for r in recs)} units "
        f"(estimated cost ${sum(r['estimated_cost'] for r in recs):,.2f}):"
    ]
    for r in recs[:5]:
        lines.append(
            f"- [{r['priority']}] {r['medicine_name']} for {r['facility_name']}: order {r['recommended_qty']} units "
            f"(${r['estimated_cost']:,.2f}) from {r['supplier_name']} by {r['suggested_order_date']}."
        )
    return "procurement_planning", lines, recs[:5]


def _handle_stockout_alerts_query(filtered_preds: List[Dict[str, Any]]) -> Tuple[str, List[str], List[Dict[str, Any]]]:
    """List critical and high-risk items likely to stock out within 7 days."""
    at_risk = [p for p in filtered_preds if p["days_to_stockout"] <= 7.0 or p["risk_category"] in ("Critical", "High")]
    if not at_risk:
        return "stockout_alerts", ["All monitored medicines in scope currently have >7 days of projected cover."], []
    lines = [f"Identified {len(at_risk)} facility-medicine pairs at Critical/High stockout risk or <=7 days cover:"]
    records: List[Dict[str, Any]] = []
    for p in at_risk[:6]:
        lines.append(
            f"- [{p['risk_category']}] {p['medicine_name']} at {p['facility_name']}: "
            f"{p['current_stock']} units on hand (~{p['days_to_stockout']}d cover, "
            f"{p['stockout_probability'] * 100:.1f}% 7d stockout probability)."
        )
        records.append(
            {
                "facility": p["facility_name"],
                "medicine": p["medicine_name"],
                "current_stock": p["current_stock"],
                "days_to_stockout": p["days_to_stockout"],
                "stockout_probability": p["stockout_probability"],
                "risk_category": p["risk_category"],
            }
        )
    return "stockout_alerts", lines, records


def answer_grounded_query(
    db: Session,
    question: str,
    facility_scope_id: Optional[int] = None,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Deterministic, database-grounded AI Decision Assistant.
    Every quantity, probability, batch number, and facility name is retrieved strictly
    from live database records, ML predictions, SHAP explanations, and MILP outputs.
    """
    q = question.strip().lower()
    live = compute_live_predictions(db, facility_id=facility_scope_id)

    facilities = db.query(Facility).all()
    matched_fac = next((f for f in facilities if f.name.lower() in q or f.city.lower() in q or f.code.lower() in q), None)
    if facility_scope_id is not None:
        matched_fac = next((f for f in facilities if f.id == facility_scope_id), matched_fac)

    medicines = db.query(Medicine).all()
    matched_med = next((m for m in medicines if m.name.lower() in q or m.generic_name.lower() in q or m.sku.lower() in q), None)

    filtered_preds = [
        p
        for p in live["stockout_predictions"]
        if (not matched_fac or p["facility_id"] == matched_fac.id)
        and (not matched_med or p["medicine_id"] == matched_med.id)
    ]

    fac_target = matched_fac.id if matched_fac else facility_scope_id
    med_target = matched_med.id if matched_med else None

    if any(k in q for k in ("delay", "what if", "what-if", "increase", "surge", "disruption")):
        intent, lines, records = _handle_simulation_query(db, q, fac_target, med_target, user_id)
    elif any(k in q for k in ("why", "explain", "reason", "cause", "risk")):
        intent, lines, records = _handle_shap_query(filtered_preds)
    elif any(k in q for k in ("expir", "waste", "wastage", "fefo")):
        intent, lines, records = _handle_expiry_query(db, fac_target)
    elif any(k in q for k in ("excess", "surplus", "redistribut", "transfer", "best")):
        intent, lines, records = _handle_redistribution_query(db, live, facility_scope_id, med_target)
    elif any(k in q for k in ("procure", "purchase", "buy", "order", "how much")):
        intent, lines, records = _handle_procurement_query(db, live, fac_target, med_target)
    else:
        intent, lines, records = _handle_stockout_alerts_query(filtered_preds)

    return {
        "question": question,
        "intent": intent,
        "grounded_source": GROUNDED_SOURCE_LABEL,
        "answer": "\n".join(lines),
        "supporting_records": records,
    }
