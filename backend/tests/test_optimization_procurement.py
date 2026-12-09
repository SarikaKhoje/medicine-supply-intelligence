from datetime import date, timedelta

from app.db.session import SessionLocal
from app.ml.expiry_intelligence import analyze_expiry_risks
from app.ml.pipeline import compute_live_predictions
from app.ml.procurement_engine import generate_procurement_recommendations
from app.ml.redistribution_optimizer import solve_redistribution_milp
from app.ml.simulator import run_whatif_simulation
from app.models.domain import Inventory, MedicineBatch


def test_expiry_intelligence_and_fefo_safety():
    db = SessionLocal()
    try:
        res = analyze_expiry_risks(db)
        assert res["summary"]["within_15_days"] >= 1
        assert res["summary"]["total_expected_wastage_units"] > 0
        # Ensure remaining_days sorted ascending (FEFO)
        days_list = [b["remaining_days"] for b in res["batches"]]
        assert days_list == sorted(days_list)
        for b in res["batches"]:
            if b["remaining_days"] <= 0:
                assert b["is_safe_to_distribute"] is False
    finally:
        db.close()


def test_redistribution_milp_constraints():
    db = SessionLocal()
    try:
        live = compute_live_predictions(db)
        opt = solve_redistribution_milp(
            db=db,
            demand_forecast_map=live["demand_14d_map"],
            stockout_risk_map=live["stockout_risk_map"],
        )
        assert opt["solver_status"] == "optimal"
        assert len(opt["recommendations"]) > 0

        today = date.today()
        # Verify batch inventory bounds and shelf-life safety constraints
        for rec in opt["recommendations"]:
            assert rec["recommended_qty"] >= 5
            assert rec["source_facility_id"] != rec["destination_facility_id"]
            batch = db.query(MedicineBatch).filter(MedicineBatch.id == rec["batch_id"]).first()
            assert (batch.expiry_date - today).days >= 4
            inv = (
                db.query(Inventory)
                .filter(
                    Inventory.facility_id == rec["source_facility_id"],
                    Inventory.medicine_id == rec["medicine_id"],
                    Inventory.batch_id == rec["batch_id"],
                )
                .first()
            )
            assert inv is not None
            assert rec["recommended_qty"] <= (inv.quantity_on_hand - inv.reserved_quantity)
    finally:
        db.close()


def test_procurement_formula_and_moq():
    db = SessionLocal()
    try:
        live = compute_live_predictions(db)
        proc = generate_procurement_recommendations(
            db=db,
            demand_forecast_map=live["demand_30d_map"],
            stockout_risk_map=live["stockout_risk_map"],
        )
        assert proc["count"] > 0
        for rec in proc["recommendations"]:
            assert rec["recommended_qty"] > 0
            assert rec["estimated_cost"] > 0
            # Formula sanity: demand + safety > usable + incoming
            assert (
                rec["forecast_demand_replenishment"] + rec["safety_stock"]
                > rec["usable_inventory"] + rec["confirmed_incoming"]
            )
    finally:
        db.close()


def test_whatif_simulator_recalculation():
    db = SessionLocal()
    try:
        sim = run_whatif_simulation(
            db=db,
            name="Pytest Stress Test +50% Demand + 5d Delay",
            user_id=1,
            demand_multiplier=1.5,
            supplier_delay_days=5,
            stock_depletion_pct=15.0,
            transport_disruption_pct=10.0,
        )
        assert sim["simulated"]["total_demand_30d"] > sim["baseline"]["total_demand_30d"]
        assert sim["simulated"]["total_shortage_units"] >= sim["baseline"]["total_shortage_units"]
        assert sim["counterfactual"]["with_ai_intervention"]["shortage_reduction_units"] >= 0
    finally:
        db.close()
