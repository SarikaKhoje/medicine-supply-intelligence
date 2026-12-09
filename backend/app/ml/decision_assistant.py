from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.ml.expiry_intelligence import analyze_expiry_risks
from app.ml.pipeline import compute_live_predictions
from app.ml.procurement_engine import generate_procurement_recommendations
from app.ml.redistribution_optimizer import solve_redistribution_milp
from app.ml.simulator import run_whatif_simulation
from app.models.domain import Facility, Inventory, Medicine, MedicineBatch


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
    preds = live["stockout_predictions"]

    facilities = db.query(Facility).all()
    matched_fac = next((f for f in facilities if f.name.lower() in q or f.city.lower() in q or f.code.lower() in q), None)
    if facility_scope_id is not None:
        matched_fac = next((f for f in facilities if f.id == facility_scope_id), matched_fac)

    medicines = db.query(Medicine).all()
    matched_med = next((m for m in medicines if m.name.lower() in q or m.generic_name.lower() in q or m.sku.lower() in q), None)

    filtered_preds = preds
    if matched_fac:
        filtered_preds = [p for p in filtered_preds if p["facility_id"] == matched_fac.id]
    if matched_med:
        filtered_preds = [p for p in filtered_preds if p["medicine_id"] == matched_med.id]

    supporting_records: List[Dict[str, Any]] = []
    answer_lines: List[str] = []
    intent = "general_status"

    # 1. What-if / delay query
    if any(k in q for k in ("delay", "what if", "what-if", "increase", "surge", "disruption")):
        intent = "simulation_impact"
        delay = 5 if "delay" in q else 0
        mult = 1.5 if "50%" in q else (2.0 if "100%" in q else (1.3 if ("30%" in q or "increase" in q or "surge" in q) else 1.0))
        if delay == 0 and mult == 1.0:
            delay = 4
        sim = run_whatif_simulation(
            db=db,
            name=f"Assistant Query Simulation ({mult}x demand, +{delay}d delay)",
            user_id=user_id,
            facility_id=matched_fac.id if matched_fac else facility_scope_id,
            medicine_id=matched_med.id if matched_med else None,
            demand_multiplier=mult,
            supplier_delay_days=delay,
        )
        b = sim["baseline"]
        s = sim["simulated"]
        d = sim["delta"]
        answer_lines.append(
            f"Simulated scenario ({mult:.1f}x demand, +{delay}d supplier delay):"
        )
        answer_lines.append(
            f"- Critical stockout alerts change from {b['critical_risk_count']} to {s['critical_risk_count']} ({d['critical_risk_delta']:+d})."
        )
        answer_lines.append(
            f"- Projected 14-day shortage increases from {b['total_shortage_units']} to {s['total_shortage_units']} units ({d['shortage_units_delta']:+.1f})."
        )
        answer_lines.append(
            f"- Network Resilience Score shifts from {b['resilience_score']} to {s['resilience_score']} ({d['resilience_score_delta']:+.1f} pts)."
        )
        answer_lines.append(
            f"- MILP optimizer proposes {s['redistribution_units']} units across {s['redistribution_proposals']} transfers to offset crisis shortages."
        )
        supporting_records = s["top_at_risk"][:5]

    # 2. Why / SHAP explainability query
    elif any(k in q for k in ("why", "explain", "reason", "cause", "risk")):
        intent = "shap_explanation"
        top_risks = [p for p in filtered_preds if p["risk_category"] in ("Critical", "High")] or filtered_preds[:3]
        if not top_risks:
            answer_lines.append("No matching risk records found for the selected filter.")
        else:
            answer_lines.append("SHAP TreeExplainer root-cause breakdown for top at-risk items:")
            for item in top_risks[:4]:
                shap_exp = item["shap_explanation"]
                answer_lines.append(f"- {shap_exp['plain_language_explanation']} Recommended action: {item['recommended_intervention']}")
                supporting_records.append(
                    {
                        "facility": item["facility_name"],
                        "medicine": item["medicine_name"],
                        "risk": item["risk_category"],
                        "probability": item["stockout_probability"],
                        "days_to_stockout": item["days_to_stockout"],
                        "top_shap_drivers": shap_exp["top_contributions"][:3],
                    }
                )

    # 3. Expiry query
    elif any(k in q for k in ("expir", "waste", "wastage", "fefo")):
        intent = "expiry_intelligence"
        exp = analyze_expiry_risks(db, facility_id=matched_fac.id if matched_fac else facility_scope_id)
        s = exp["summary"]
        answer_lines.append(
            f"Expiry Intelligence Summary: {s['within_7_days']} batches expire within 7 days, "
            f"{s['within_15_days']} within 15 days, and {s['within_30_days']} within 30 days. "
            f"Projected wastage without transfer is {s['total_expected_wastage_units']} units (${s['total_expected_wastage_value']:.2f})."
        )
        for b in exp["batches"][:5]:
            answer_lines.append(
                f"- {b['medicine_name']} at {b['facility_name']} (Batch {b['batch_number']}): {b['quantity_on_hand']} units, "
                f"{b['remaining_days']}d left, projected wastage {b['expected_wastage_units']} units."
            )
            supporting_records.append(b)

    # 4. Excess / surplus / redistribution query
    elif any(k in q for k in ("excess", "surplus", "redistribut", "transfer", "best")):
        intent = "redistribution_optimization"
        redist = solve_redistribution_milp(
            db=db,
            demand_forecast_map=live["demand_14d_map"],
            stockout_risk_map=live["stockout_risk_map"],
        )
        recs = redist["recommendations"]
        if facility_scope_id is not None:
            recs = [r for r in recs if r["source_facility_id"] == facility_scope_id or r["destination_facility_id"] == facility_scope_id]
        if matched_med:
            recs = [r for r in recs if r["medicine_id"] == matched_med.id]

        if not recs:
            answer_lines.append("No feasible inter-facility transfers are currently required under reserve and expiry safety constraints.")
        else:
            answer_lines.append(
                f"MILP Optimizer recommends {len(recs)} feasible transfers totaling {sum(r['recommended_qty'] for r in recs)} units:"
            )
            for r in recs[:5]:
                answer_lines.append(f"- {r['explanation_text']}")
                supporting_records.append(r)

    # 5. Procurement query
    elif any(k in q for k in ("procure", "purchase", "buy", "order", "how much")):
        intent = "procurement_planning"
        proc = generate_procurement_recommendations(
            db=db,
            demand_forecast_map=live["demand_30d_map"],
            stockout_risk_map=live["stockout_risk_map"],
        )
        recs = proc["recommendations"]
        if matched_fac:
            recs = [r for r in recs if r["facility_id"] == matched_fac.id]
        if matched_med:
            recs = [r for r in recs if r["medicine_id"] == matched_med.id]
        answer_lines.append(
            f"Procurement Engine recommends {len(recs)} purchase orders totaling {sum(r['recommended_qty'] for r in recs)} units "
            f"(estimated cost ${sum(r['estimated_cost'] for r in recs):,.2f}):"
        )
        for r in recs[:5]:
            answer_lines.append(
                f"- [{r['priority']}] {r['medicine_name']} for {r['facility_name']}: order {r['recommended_qty']} units "
                f"(${r['estimated_cost']:,.2f}) from {r['supplier_name']} by {r['suggested_order_date']}."
            )
            supporting_records.append(r)

    # 6. Run out / stockout in next 7 days (default clinical alert query)
    else:
        intent = "stockout_alerts"
        at_risk = [p for p in filtered_preds if p["days_to_stockout"] <= 7.0 or p["risk_category"] in ("Critical", "High")]
        if not at_risk:
            answer_lines.append("All monitored medicines in scope currently have >7 days of projected cover.")
        else:
            answer_lines.append(
                f"Identified {len(at_risk)} facility-medicine pairs at Critical/High stockout risk or <=7 days cover:"
            )
            for p in at_risk[:6]:
                answer_lines.append(
                    f"- [{p['risk_category']}] {p['medicine_name']} at {p['facility_name']}: "
                    f"{p['current_stock']} units on hand (~{p['days_to_stockout']}d cover, "
                    f"{p['stockout_probability']*100:.1f}% 7d stockout probability)."
                )
                supporting_records.append(
                    {
                        "facility": p["facility_name"],
                        "medicine": p["medicine_name"],
                        "current_stock": p["current_stock"],
                        "days_to_stockout": p["days_to_stockout"],
                        "stockout_probability": p["stockout_probability"],
                        "risk_category": p["risk_category"],
                    }
                )

    return {
        "question": question,
        "intent": intent,
        "grounded_source": "Live SQLAlchemy DB + Trained ML Models + SHAP + HiGHS MILP",
        "answer": "\n".join(answer_lines),
        "supporting_records": supporting_records,
    }
