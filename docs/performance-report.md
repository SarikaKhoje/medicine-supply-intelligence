# MediSync AI — Performance & Benchmark Report

All measurements were collected directly via `backend/scripts/benchmark.py` using Python 3.12, SQLAlchemy 2.0 (SQLite WAL), Scikit-Learn 1.5.1, SHAP 0.52.0, SciPy 1.13.1 (HiGHS), and FastAPI TestClient.

## 1. Benchmark Results (Post Vectorized Batch Inference Optimization)

| Benchmark Metric | Measured Latency (ms) | Notes |
|---|---:|---|
| Database Aggregate Query (`76,800` rows) | **0.36 ms** | Indexed `consumption_history` table |
| API Health Check (`GET /health`) | **5.67 ms** | Includes DB `SELECT 1` liveness probe |
| Paginated Inventory (`GET /api/inventory`) | **16.19 ms** | Multi-table join + pagination (`page_size=25`) |
| MILP Redistribution (`scipy.optimize.milp` HiGHS) | **18.18 ms** | Solves full multi-hospital batch transfer integer program |
| Expiry Intelligence & FEFO Queue | **62.58 ms** | Evaluates 332 active batches + 30d consumption windows |
| Single-Pair 30-Day Forecast + SHAP | **80.76 ms** | Iterative 30-day GBR + 80% quantile intervals + SHAP |
| Full Network ML Inference + SHAP (192 pairs) | **224.44 ms** | Vectorized batch inference (`30` matrix calls vs `5,760` scalar calls) |
| Executive Dashboard (`GET /api/reports/dashboard`) | **292.60 ms** | End-to-end KPIs, Resilience Score, MILP, Expiry, Charts |
| What-If Crisis Simulator (`POST /api/simulations/run`) | **685.32 ms** | Full baseline + crisis ML, MILP, Procurement & Counterfactual |

## 2. Optimization Impact
Vectorizing the 30-day autoregressive forecast and SHAP TreeExplainer batch evaluation across all 192 facility-medicine pairs reduced:
- **Full-network ML + SHAP inference**: `4,835.15 ms -> 224.44 ms` (**21.5× faster**)
- **Executive Dashboard endpoint**: `5,613.87 ms -> 292.60 ms` (**19.2× faster**)
- **What-If Crisis Simulation endpoint**: `9,445.35 ms -> 685.32 ms` (**13.8× faster**)
