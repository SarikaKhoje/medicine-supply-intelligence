from datetime import date, timedelta
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.models.domain import ConsumptionHistory, Facility, Inventory, Medicine, MedicineBatch


def analyze_expiry_risks(
    db: Session,
    facility_id: int | None = None,
    reference_date: date | None = None,
    demand_multiplier: float = 1.0,
) -> Dict[str, Any]:
    """
    Evaluate batch-level medicine expiry risks, FEFO order, and expected expiry wastage.
    Never recommends distributing expired or unsafe batches (remaining_days <= 2).
    """
    today = reference_date or date.today()

    # Compute recent 30-day average daily demand per (facility_id, medicine_id)
    cutoff_30 = today - timedelta(days=30)
    cons_rows = (
        db.query(
            ConsumptionHistory.facility_id,
            ConsumptionHistory.medicine_id,
            ConsumptionHistory.quantity_consumed,
        )
        .filter(ConsumptionHistory.consumption_date >= cutoff_30)
        .all()
    )
    demand_sums: Dict[tuple[int, int], float] = {}
    demand_counts: Dict[tuple[int, int], int] = {}
    for fid, mid, qty in cons_rows:
        k = (fid, mid)
        demand_sums[k] = demand_sums.get(k, 0.0) + float(qty)
        demand_counts[k] = demand_counts.get(k, 0) + 1

    avg_daily: Dict[tuple[int, int], float] = {
        k: (demand_sums[k] / max(1, demand_counts[k])) * demand_multiplier
        for k in demand_sums
    }

    q = (
        db.query(Inventory, MedicineBatch, Medicine, Facility)
        .join(MedicineBatch, MedicineBatch.id == Inventory.batch_id)
        .join(Medicine, Medicine.id == Inventory.medicine_id)
        .join(Facility, Facility.id == Inventory.facility_id)
        .filter(Inventory.quantity_on_hand > 0)
        .order_by(MedicineBatch.expiry_date.asc())
    )
    if facility_id is not None:
        q = q.filter(Inventory.facility_id == facility_id)

    batches = q.all()

    # Track cumulative FEFO consumption ahead of each batch at the same facility+medicine
    fefo_consumed_ahead: Dict[tuple[int, int], float] = {}
    items: List[Dict[str, Any]] = []
    summary = {
        "expired_count": 0,
        "within_7_days": 0,
        "within_15_days": 0,
        "within_30_days": 0,
        "total_at_risk_units": 0,
        "total_expected_wastage_units": 0,
        "total_expected_wastage_value": 0.0,
    }

    for inv, batch, med, fac in batches:
        usable_qty = max(0, inv.quantity_on_hand - inv.reserved_quantity)
        if usable_qty <= 0:
            continue

        remaining_days = (batch.expiry_date - today).days
        daily_rate = avg_daily.get((fac.id, med.id), 1.0)
        key = (fac.id, med.id)
        ahead_qty = fefo_consumed_ahead.get(key, 0.0)

        if remaining_days <= 0 or batch.quality_status != "approved":
            bucket = "expired"
            unlikely_to_consume = usable_qty
            is_safe_to_distribute = False
            fefo_action = "Quarantine & write-off immediately (expired/unsafe)."
            summary["expired_count"] += 1
        else:
            # Units that can be consumed at this facility before this batch expires (FEFO queue)
            total_consumable_window = daily_rate * remaining_days
            capacity_for_this_batch = max(0.0, total_consumable_window - ahead_qty)
            expected_consumed = min(float(usable_qty), capacity_for_this_batch)
            unlikely_to_consume = int(round(max(0.0, float(usable_qty) - expected_consumed)))
            fefo_consumed_ahead[key] = ahead_qty + float(usable_qty)
            is_safe_to_distribute = remaining_days >= 4

            if remaining_days <= 7:
                bucket = "within_7_days"
                summary["within_7_days"] += 1
            elif remaining_days <= 15:
                bucket = "within_15_days"
                summary["within_15_days"] += 1
            elif remaining_days <= 30:
                bucket = "within_30_days"
                summary["within_30_days"] += 1
            else:
                bucket = "healthy"

            if unlikely_to_consume > 0 and is_safe_to_distribute:
                fefo_action = f"FEFO Priority 1: Dispense locally first & redistribute ~{unlikely_to_consume} excess units before expiry."
            elif bucket != "healthy":
                fefo_action = "FEFO Priority: Dispense before newer batches."
            else:
                fefo_action = "Standard FEFO rotation."

        wastage_val = round(unlikely_to_consume * med.unit_cost, 2)
        if bucket != "healthy" or unlikely_to_consume > 0:
            summary["total_at_risk_units"] += usable_qty if bucket != "healthy" else unlikely_to_consume
            summary["total_expected_wastage_units"] += unlikely_to_consume
            summary["total_expected_wastage_value"] = round(summary["total_expected_wastage_value"] + wastage_val, 2)

            items.append(
                {
                    "inventory_id": inv.id,
                    "batch_id": batch.id,
                    "batch_number": batch.batch_number,
                    "facility_id": fac.id,
                    "facility_name": fac.name,
                    "facility_code": fac.code,
                    "medicine_id": med.id,
                    "medicine_name": med.name,
                    "medicine_sku": med.sku,
                    "quantity_on_hand": usable_qty,
                    "expiry_date": batch.expiry_date.isoformat(),
                    "remaining_days": remaining_days,
                    "expiry_bucket": bucket,
                    "avg_daily_consumption": round(daily_rate, 2),
                    "expected_wastage_units": unlikely_to_consume,
                    "expected_wastage_value": wastage_val,
                    "is_safe_to_distribute": is_safe_to_distribute,
                    "fefo_recommendation": fefo_action,
                }
            )

    items.sort(key=lambda x: (x["remaining_days"], -x["expected_wastage_value"]))
    return {"summary": summary, "batches": items}
