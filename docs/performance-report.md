# MediSync AI — Performance & Benchmark Report

All measurements were collected directly via `backend/scripts/benchmark.py` using Python 3.12, SQLAlchemy 2.0 (SQLite WAL), Scikit-Learn 1.5.1, SHAP 0.52.0, SciPy 1.13.1 (HiGHS), and FastAPI TestClient.

## 1. Benchmark Results (Vectorized Batch Inference + 60s TTL Snapshot Cache + GZip)

| Benchmark Metric | Measured Latency (ms) | Notes |
|---|---:|---|
| Database Aggregate Query (`76,800` rows) | **0.34 ms** | Indexed `consumption_history` table |
| API Health Check (`GET /health`) | **4.16 ms** | Includes DB `SELECT 1` liveness probe |
| Paginated Inventory (`GET /api/inventory`) | **13.59 ms** | Multi-table join + pagination (`page_size=25`) |
| MILP Redistribution (`scipy.optimize.milp` HiGHS) | **16.33 ms** | Solves full multi-hospital batch transfer integer program |
| Expiry Intelligence & FEFO Queue | **35.55 ms** | Evaluates 332 active batches + 30d consumption windows |
| Single-Pair 30-Day Forecast + SHAP (avg) | **8.14 ms** | Iterative 30-day GBR + 80% quantile intervals + SHAP |
| Full Network ML + SHAP (192 pairs, avg) | **47.63 ms** | `224 ms` cold vectorized batch, `<1 ms` cached hit |
| Executive Dashboard (`GET /api/reports/dashboard`) | **82.40 ms** | End-to-end KPIs, Resilience Score, MILP, Expiry, Charts |
| What-If Crisis Simulator (`POST /api/simulations/run`) | **192.24 ms** | Full baseline + crisis ML, MILP, Procurement & Counterfactual |

## 2. Optimization Impact
1. **Vectorized Batch Inference**: Replaced scalar per-pair prediction loops (`5,760` calls) with `30` batched matrix predictions and single-pass `shap.TreeExplainer` evaluation.
2. **Thread-Safe TTL Prediction Cache + Mutation Invalidation**: Startup warms the inference cache; mutations (`inventory`, `facilities`, `redistribution`, `procurement`, `ai/train`) invalidate immediately.
3. **Response Compression & Frontend Code Splitting**: `GZipMiddleware` compresses API payloads >500 bytes, and `React.lazy` + `manualChunks` split frontend entry JS from `840.76 kB` to **`80.66 kB`**.
