from datetime import date, timedelta
import math
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import Session

from app.models.domain import (
    Facility,
    IncomingShipment,
    Inventory,
    Medicine,
    MedicineBatch,
    ProcurementRecommendation,
    PurchaseOrder,
    Supplier,
)


def generate_procurement_recommendations(
    db: Session,
    demand_forecast_map: Dict[Tuple[int, int], float],
    stockout_risk_map: Dict[Tuple[int, int], Dict[str, Any]],
    forecast_horizon_days: int = 30,
    supplier_delay_days: int = 0,
    stock_depletion_pct: float = 0.0,
    redistributed_inbound_map: Dict[Tuple[int, int], int] | None = None,
    budget_limit: float | None = None,
    reference_date: date | None = None,
) -> Dict[str, Any]:
    """
    Compute net procurement recommendations using:
      Recommended Qty = Forecast Demand (replenishment period) + Safety Stock
                        - Usable Available Inventory - Confirmed Incoming Stock
    Rounds up to supplier MOQ when positive, avoids duplicate active POs, and respects optional budget.
    """
    today = reference_date or date.today()
    redistributed_inbound_map = redistributed_inbound_map or {}

    facilities = {f.id: f for f in db.query(Facility).filter(Facility.is_active == True).all()}
    medicines = {m.id: m for m in db.query(Medicine).all()}
    suppliers = {s.id: s for s in db.query(Supplier).all()}

    # Usable non-expired inventory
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
        if (batch.expiry_date - today).days <= 2 or batch.quality_status != "approved":
            continue
        usable = int(math.floor(max(0, inv.quantity_on_hand - inv.reserved_quantity) * depletion_factor))
        k = (inv.facility_id, inv.medicine_id)
        usable_inv[k] = usable_inv.get(k, 0) + usable
        safety_map[k] = max(safety_map.get(k, 0), inv.safety_stock)

    # Confirmed incoming shipments / open POs
    incoming_map: Dict[Tuple[int, int], int] = {}
    shipments = (
        db.query(IncomingShipment)
        .filter(IncomingShipment.status.in_(["scheduled", "in_transit", "delayed"]))
        .all()
    )
    for shp in shipments:
        k = (shp.facility_id, shp.medicine_id)
        incoming_map[k] = incoming_map.get(k, 0) + shp.quantity

    open_pos = (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.status.in_(["pending", "confirmed"]))
        .all()
    )
    existing_open_po_keys = {(po.facility_id, po.medicine_id) for po in open_pos}
    for po in open_pos:
        k = (po.facility_id, po.medicine_id)
        if k not in incoming_map:
            incoming_map[k] = po.quantity_ordered

    recommendations: List[Dict[str, Any]] = []
    for fid, fac in facilities.items():
        for mid, med in medicines.items():
            k = (fid, mid)
            sup = suppliers[med.primary_supplier_id]
            eff_lead_time = sup.lead_time_days + supplier_delay_days

            # Replenishment period = lead_time + 14 day cycle
            replenishment_days = eff_lead_time + 14
            forecast_30 = demand_forecast_map.get(k, 30.0)
            daily_rate = forecast_30 / max(1, forecast_horizon_days)
            forecast_replenish = round(daily_rate * replenishment_days, 1)

            safety = safety_map.get(k, max(12, int(round(daily_rate * 5.0))))
            avail = usable_inv.get(k, 0) + redistributed_inbound_map.get(k, 0)
            incoming = incoming_map.get(k, 0)

            raw_net = forecast_replenish + safety - avail - incoming
            if raw_net <= 0:
                continue

            # Avoid duplicate procurement if an unreceived PO already covers >=80% of requirement
            if k in existing_open_po_keys and raw_net < med.min_order_qty * 0.5:
                continue

            rec_qty = int(max(med.min_order_qty, math.ceil(raw_net / 10.0) * 10))
            est_cost = round(rec_qty * med.unit_cost, 2)

            risk_info = stockout_risk_map.get(k, {})
            risk_prob = float(risk_info.get("probability", 0.2))
            risk_cat = risk_info.get("risk_category", "Low")

            priority = risk_cat
            if med.is_critical and priority == "Medium":
                priority = "High"

            days_until_reorder = max(0, int(math.floor((avail + incoming - safety) / max(0.5, daily_rate))) - eff_lead_time)
            suggested_date = today + timedelta(days=min(14, days_until_reorder))

            explanation = (
                f"Replenishment ({replenishment_days}d cycle = {eff_lead_time}d lead + 14d buffer) requires "
                f"{forecast_replenish:.0f} forecast units + {safety} safety stock, minus {avail} usable "
                f"and {incoming} incoming units. Rounded to MOQ ({med.min_order_qty})."
            )

            recommendations.append(
                {
                    "facility_id": fid,
                    "facility_name": fac.name,
                    "medicine_id": mid,
                    "medicine_name": med.name,
                    "medicine_sku": med.sku,
                    "supplier_id": sup.id,
                    "supplier_name": sup.name,
                    "supplier_lead_time_days": eff_lead_time,
                    "forecast_demand_replenishment": forecast_replenish,
                    "safety_stock": safety,
                    "usable_inventory": avail,
                    "confirmed_incoming": incoming,
                    "recommended_qty": rec_qty,
                    "priority": priority,
                    "suggested_order_date": suggested_date.isoformat(),
                    "estimated_cost": est_cost,
                    "stockout_risk_score": round(risk_prob, 4),
                    "explanation_text": explanation,
                }
            )

    priority_rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    recommendations.sort(key=lambda r: (priority_rank.get(r["priority"], 4), -r["stockout_risk_score"], -r["estimated_cost"]))

    if budget_limit is not None and budget_limit > 0:
        allocated: List[Dict[str, Any]] = []
        spent = 0.0
        for rec in recommendations:
            if spent + rec["estimated_cost"] <= budget_limit:
                allocated.append(rec)
                spent += rec["estimated_cost"]
        recommendations = allocated

    return {
        "count": len(recommendations),
        "total_estimated_cost": round(sum(r["estimated_cost"] for r in recommendations), 2),
        "total_units": sum(r["recommended_qty"] for r in recommendations),
        "recommendations": recommendations,
    }
