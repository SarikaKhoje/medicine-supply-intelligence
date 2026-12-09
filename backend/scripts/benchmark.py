import json
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal
from app.main import app
from app.ml.expiry_intelligence import analyze_expiry_risks
from app.ml.pipeline import compute_live_predictions, ensure_models_ready
from app.ml.redistribution_optimizer import solve_redistribution_milp


def measure_ms(fn, runs: int = 3) -> float:
    timings = []
    for _ in range(runs):
        t0 = time.perf_counter()
        fn()
        timings.append((time.perf_counter() - t0) * 1000.0)
    return round(sum(timings) / len(timings), 2)


def main() -> None:
    db = SessionLocal()
    ensure_models_ready(db)

    # 1. Database Query Benchmark
    db_ms = measure_ms(lambda: db.execute(text("SELECT COUNT(*) FROM consumption_history")).scalar(), runs=5)

    # 2. ML Inference + SHAP Benchmark (all 192 pairs)
    live_holder = {}
    def _run_ml():
        live_holder["res"] = compute_live_predictions(db)
    ml_all_ms = measure_ms(_run_ml, runs=3)

    # 3. Single pair ML + 30d forecast Benchmark
    ml_pair_ms = measure_ms(lambda: compute_live_predictions(db, facility_id=1, medicine_id=1, include_daily_series=True), runs=5)

    # 4. MILP Redistribution Optimization Benchmark
    live = live_holder["res"]
    milp_ms = measure_ms(
        lambda: solve_redistribution_milp(db, live["demand_14d_map"], live["stockout_risk_map"]),
        runs=3,
    )

    # 5. Expiry Intelligence Benchmark
    exp_ms = measure_ms(lambda: analyze_expiry_risks(db), runs=5)

    # 6. End-to-End FastAPI Endpoint Benchmarks
    client = TestClient(app)
    login_res = client.post("/api/auth/login", json={"email": "admin@medisync.ai", "password": "Admin@1234"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    health_ms = measure_ms(lambda: client.get("/health"), runs=5)
    inv_api_ms = measure_ms(lambda: client.get("/api/inventory?page=1&page_size=25", headers=headers), runs=5)
    dash_api_ms = measure_ms(lambda: client.get("/api/reports/dashboard", headers=headers), runs=3)
    sim_api_ms = measure_ms(
        lambda: client.post(
            "/api/simulations/run",
            headers=headers,
            json={"name": "Benchmark Sim", "demand_multiplier": 1.3, "supplier_delay_days": 3},
        ),
        runs=2,
    )

    report = {
        "db_count_76800_rows_ms": db_ms,
        "ml_inference_all_192_pairs_with_shap_ms": ml_all_ms,
        "ml_inference_single_pair_30d_series_ms": ml_pair_ms,
        "milp_highs_optimization_ms": milp_ms,
        "expiry_fefo_analysis_ms": exp_ms,
        "api_health_ms": health_ms,
        "api_inventory_paginated_ms": inv_api_ms,
        "api_executive_dashboard_ms": dash_api_ms,
        "api_whatif_simulation_ms": sim_api_ms,
    }
    print(json.dumps(report, indent=2))
    db.close()


if __name__ == "__main__":
    main()
