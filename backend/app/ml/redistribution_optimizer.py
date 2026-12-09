from datetime import date
import math
from typing import Any, Dict, List, Tuple
import uuid

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from sqlalchemy.orm import Session

from app.models.domain import (
    Facility,
    Inventory,
    Medicine,
    MedicineBatch,
    TransportRoute,
)


def solve_redistribution_milp(
    db: Session,
    demand_forecast_map: Dict[Tuple[int, int], float],
    stockout_risk_map: Dict[Tuple[int, int], Dict[str, Any]],
    horizon_days: int = 14,
    transport_disruption_pct: float = 0.0,
    stock_depletion_pct: float = 0.0,
    reference_date: date | None = None,
) -> Dict[str, Any]:
    """
    Constrained Mixed-Integer Linear Program (HiGHS via scipy.optimize.milp) for
    inter-facility medicine redistribution.

    Objective (minimize):
      - Unmet critical/predicted demand penalty
      - Expected expiry wastage penalty (rewarding rescuing near-expiry surplus)
      - Inter-facility transportation cost
    Subject to:
      1. Batch transfer <= batch transferable surplus above facility reserve stock
      2. Total facility-medicine outbound <= total surplus above safety + reserve
      3. Destination inbound <= predicted shortage / demand deficit
      4. Route capacity constraints (scaled by transport disruption)
      5. Medicine remains usable until expected arrival + consumption window (>= 5 days remaining)
      6. Non-negativity & integer transfer quantities
    """
    today = reference_date or date.today()
    run_id = f"OPT-{uuid.uuid4().hex[:10].upper()}"

    facilities = {f.id: f for f in db.query(Facility).filter(Facility.is_active == True).all()}
    medicines = {m.id: m for m in db.query(Medicine).all()}
    routes = {
        (r.source_facility_id, r.destination_facility_id): r
        for r in db.query(TransportRoute).all()
    }

    inv_rows = (
        db.query(Inventory, MedicineBatch)
        .join(MedicineBatch, MedicineBatch.id == Inventory.batch_id)
        .filter(Inventory.quantity_on_hand > 0)
        .order_by(MedicineBatch.expiry_date.asc())
        .all()
    )

    # Aggregate facility-medicine stock & safety stock
    fac_med_stock: Dict[Tuple[int, int], int] = {}
    fac_med_safety: Dict[Tuple[int, int], int] = {}
    batches_by_fac_med: Dict[Tuple[int, int], List[Tuple[Inventory, MedicineBatch, int]]] = {}

    depletion_factor = max(0.0, 1.0 - stock_depletion_pct / 100.0)

    for inv, batch in inv_rows:
        remaining_days = (batch.expiry_date - today).days
        # Never transfer expired or unsafe-to-use batches
        if remaining_days <= 3 or batch.quality_status != "approved":
            continue
        usable = int(math.floor(max(0, inv.quantity_on_hand - inv.reserved_quantity) * depletion_factor))
        if usable <= 0:
            continue
        k = (inv.facility_id, inv.medicine_id)
        fac_med_stock[k] = fac_med_stock.get(k, 0) + usable
        fac_med_safety[k] = max(fac_med_safety.get(k, 0), inv.safety_stock)
        batches_by_fac_med.setdefault(k, []).append((inv, batch, usable))

    # Determine destination deficits and source transferable surpluses per medicine
    deficits: Dict[Tuple[int, int], int] = {}
    surpluses: Dict[Tuple[int, int], int] = {}

    for mid, med in medicines.items():
        for fid in facilities:
            k = (fid, mid)
            stock = fac_med_stock.get(k, 0)
            pred_horizon_demand = demand_forecast_map.get(k, 10.0)
            daily_rate = pred_horizon_demand / max(1, horizon_days)
            safety = fac_med_safety.get(k, max(12, int(round(daily_rate * 5.0))))
            # Reserve buffer kept at source: safety_stock + 7 days of local demand (unless warehouse hub)
            fac = facilities[fid]
            reserve_days = 2.0 if "Warehouse" in fac.facility_type else 7.0
            min_reserve = max(safety, int(math.ceil(daily_rate * reserve_days)))

            risk_info = stockout_risk_map.get(k, {})
            risk_cat = risk_info.get("risk_category", "Low")

            target_need = int(math.ceil(pred_horizon_demand + safety * 0.6))
            if stock < target_need and (risk_cat in ("Critical", "High", "Medium") or stock < pred_horizon_demand):
                shortage = max(0, target_need - stock)
                if shortage >= 5:
                    deficits[k] = shortage
            elif stock > min_reserve + 10:
                surpluses[k] = stock - min_reserve

    # Build candidate transfer variables x_e (batch at source -> destination)
    candidates: List[Dict[str, Any]] = []
    cap_scale = max(0.15, 1.0 - transport_disruption_pct / 100.0)
    time_scale = 1.0 + (transport_disruption_pct / 100.0) * 1.5

    for (src_fid, mid), total_surplus in surpluses.items():
        med = medicines[mid]
        src_fac = facilities[src_fid]
        batch_list = batches_by_fac_med.get((src_fid, mid), [])

        for (dst_fid, dst_mid), dst_deficit in deficits.items():
            if dst_mid != mid or dst_fid == src_fid:
                continue
            route = routes.get((src_fid, dst_fid))
            if not route:
                continue
            arrival_hours = round(route.transit_time_hours * time_scale, 1)
            arrival_days = arrival_hours / 24.0
            effective_route_cap = int(math.floor(route.max_capacity_units * cap_scale))
            if effective_route_cap < 5:
                continue

            dst_daily = max(0.5, demand_forecast_map.get((dst_fid, mid), 10.0) / max(1, horizon_days))

            for inv, batch, batch_usable in batch_list:
                rem_days = (batch.expiry_date - today).days
                # Medicine must remain usable after arrival + at least 3 days of dispensing window
                if rem_days < math.ceil(arrival_days) + 3:
                    continue
                # Max quantity destination can safely consume before batch expires
                max_consumable_before_exp = int(math.floor((rem_days - arrival_days) * dst_daily))
                ub = min(batch_usable, total_surplus, dst_deficit, effective_route_cap, max(0, max_consumable_before_exp))
                if ub < 5:
                    continue

                # Objective coefficient: negative = net benefit (maximize shortage relief & expiry rescue, minimize cost)
                crit_weight = 2.4 if med.is_critical else 1.2
                shortage_value = med.unit_cost * 3.2 * crit_weight
                expiry_bonus = med.unit_cost * 2.5 if rem_days <= 30 else (med.unit_cost * 0.6 if rem_days <= 60 else 0.0)
                transport_penalty = route.cost_per_unit * (1.0 + transport_disruption_pct / 100.0)
                net_obj = transport_penalty - shortage_value - expiry_bonus

                candidates.append(
                    {
                        "src_fid": src_fid,
                        "dst_fid": dst_fid,
                        "mid": mid,
                        "batch_id": batch.id,
                        "batch_number": batch.batch_number,
                        "rem_days": rem_days,
                        "ub": ub,
                        "obj": net_obj,
                        "arrival_hours": arrival_hours,
                        "cost_per_unit": round(route.cost_per_unit * (1.0 + transport_disruption_pct / 100.0), 2),
                        "route_cap": effective_route_cap,
                        "src_surplus": total_surplus,
                        "batch_usable": batch_usable,
                        "dst_deficit": dst_deficit,
                    }
                )

    if not candidates:
        return {
            "run_id": run_id,
            "solver_status": "no_feasible_transfers",
            "recommendations": [],
            "total_units_redistributed": 0,
            "total_transport_cost": 0.0,
            "total_expiry_saved_units": 0,
            "total_shortage_reduction": 0,
        }

    n_vars = len(candidates)
    c = np.array([cand["obj"] for cand in candidates], dtype=np.float64)
    upper_bounds = np.array([cand["ub"] for cand in candidates], dtype=np.float64)
    integrality = np.ones(n_vars, dtype=int)

    constraint_rows = []
    constraint_ubs = []

    # 1. Batch usable cap: sum over destinations <= batch_usable
    batch_groups: Dict[Tuple[int, int, int], List[int]] = {}
    for idx, cand in enumerate(candidates):
        batch_groups.setdefault((cand["src_fid"], cand["mid"], cand["batch_id"]), []).append(idx)
    for idxs in batch_groups.values():
        row = np.zeros(n_vars)
        row[idxs] = 1.0
        constraint_rows.append(row)
        constraint_ubs.append(float(candidates[idxs[0]]["batch_usable"]))

    # 2. Source facility-medicine reserve preservation: sum outbound <= src_surplus
    src_groups: Dict[Tuple[int, int], List[int]] = {}
    for idx, cand in enumerate(candidates):
        src_groups.setdefault((cand["src_fid"], cand["mid"]), []).append(idx)
    for idxs in src_groups.values():
        row = np.zeros(n_vars)
        row[idxs] = 1.0
        constraint_rows.append(row)
        constraint_ubs.append(float(candidates[idxs[0]]["src_surplus"]))

    # 3. Destination demand deficit cap: sum inbound <= dst_deficit
    dst_groups: Dict[Tuple[int, int], List[int]] = {}
    for idx, cand in enumerate(candidates):
        dst_groups.setdefault((cand["dst_fid"], cand["mid"]), []).append(idx)
    for idxs in dst_groups.values():
        row = np.zeros(n_vars)
        row[idxs] = 1.0
        constraint_rows.append(row)
        constraint_ubs.append(float(candidates[idxs[0]]["dst_deficit"]))

    # 4. Route capacity cap: sum across medicines on route <= route_cap
    route_groups: Dict[Tuple[int, int], List[int]] = {}
    for idx, cand in enumerate(candidates):
        route_groups.setdefault((cand["src_fid"], cand["dst_fid"]), []).append(idx)
    for idxs in route_groups.values():
        row = np.zeros(n_vars)
        row[idxs] = 1.0
        constraint_rows.append(row)
        constraint_ubs.append(float(candidates[idxs[0]]["route_cap"]))

    A = np.vstack(constraint_rows)
    ub_arr = np.array(constraint_ubs, dtype=np.float64)
    lb_arr = np.zeros_like(ub_arr)

    res = milp(
        c=c,
        integrality=integrality,
        bounds=Bounds(np.zeros(n_vars), upper_bounds),
        constraints=LinearConstraint(A, lb_arr, ub_arr),
    )

    recommendations: List[Dict[str, Any]] = []
    if res.success and res.x is not None:
        for idx, val in enumerate(res.x):
            qty = int(round(float(val)))
            if qty < 5:
                continue
            cand = candidates[idx]
            src_fac = facilities[cand["src_fid"]]
            dst_fac = facilities[cand["dst_fid"]]
            med = medicines[cand["mid"]]
            t_cost = round(qty * cand["cost_per_unit"], 2)
            expiry_saved = qty if cand["rem_days"] <= 30 else 0
            avoided_proc_savings = round(qty * med.unit_cost * 0.85, 2)
            wastage_savings = round(expiry_saved * med.unit_cost, 2)
            net_benefit = round(avoided_proc_savings + wastage_savings - t_cost, 2)

            explanation = (
                f"Transfer {qty} {med.unit_of_measure} of {med.name} (Batch {cand['batch_number']}, "
                f"{cand['rem_days']}d shelf life remaining) from {src_fac.name} (surplus {cand['src_surplus']}) "
                f"to {dst_fac.name} (predicted deficit {cand['dst_deficit']}). "
                f"Arrival in {cand['arrival_hours']}h; saves ${wastage_savings:.2f} in expiry wastage and "
                f"reduces shortage by {qty} units at ${t_cost:.2f} transport cost."
            )

            recommendations.append(
                {
                    "run_id": run_id,
                    "source_facility_id": src_fac.id,
                    "source_facility_name": src_fac.name,
                    "destination_facility_id": dst_fac.id,
                    "destination_facility_name": dst_fac.name,
                    "medicine_id": med.id,
                    "medicine_name": med.name,
                    "medicine_sku": med.sku,
                    "batch_id": cand["batch_id"],
                    "batch_number": cand["batch_number"],
                    "batch_remaining_days": cand["rem_days"],
                    "recommended_qty": qty,
                    "expected_arrival_hours": cand["arrival_hours"],
                    "estimated_shortage_reduction": qty,
                    "estimated_expiry_saved_qty": expiry_saved,
                    "transport_cost": t_cost,
                    "net_benefit_score": net_benefit,
                    "explanation_text": explanation,
                    "counterfactual_json": {
                        "without_intervention": {
                            "destination_unmet_shortage_units": qty,
                            "source_expiry_wastage_units": expiry_saved,
                            "estimated_loss_usd": round(wastage_savings + qty * med.unit_cost * 1.15, 2),
                        },
                        "with_intervention": {
                            "destination_unmet_shortage_units": 0,
                            "source_expiry_wastage_units": 0,
                            "transport_cost_usd": t_cost,
                            "net_financial_impact_usd": net_benefit,
                            "impact_basis": "Simulated counterfactual via MILP optimization",
                        },
                    },
                }
            )

    recommendations.sort(key=lambda r: r["net_benefit_score"], reverse=True)

    return {
        "run_id": run_id,
        "solver_status": "optimal" if res.success else "infeasible",
        "recommendations": recommendations,
        "total_units_redistributed": sum(r["recommended_qty"] for r in recommendations),
        "total_transport_cost": round(sum(r["transport_cost"] for r in recommendations), 2),
        "total_expiry_saved_units": sum(r["estimated_expiry_saved_qty"] for r in recommendations),
        "total_shortage_reduction": sum(r["estimated_shortage_reduction"] for r in recommendations),
    }
