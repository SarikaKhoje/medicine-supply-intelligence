# MediSync AI
**Predict Shortages. Prevent Waste. Connect Healthcare.**

MediSync AI is an AI-powered medicine supply intelligence, predictive analytics, and constrained inter-facility redistribution platform built for the **PromptWars × Technical Community University competition on Hack2Skill**.

---

## Core Capabilities
- **Module A — AI Demand Forecasting**: Chronological `train/val/test` pipeline comparing Baseline (7-day rolling mean), Ridge Regression, Random Forest, and Gradient Boosting (`Test MAE: 3.6597`, `Test WAPE: 19.83%`) with 80% quantile prediction intervals (`10th/90th` percentiles) across 7, 15, and 30-day horizons.
- **Module B — Predictive Stockout Intelligence**: Balanced Random Forest & Gradient Boosting classifiers trained on simulated inventory trajectories (`ROC-AUC: 0.9336–0.9348`, recall-tuned `73.7%–82.6%`) producing risk tiers (`Low`, `Medium`, `High`, `Critical`), runway days, and expected shortage quantities.
- **Module C — Medicine Expiry Intelligence (FEFO)**: Batch-level expiry tracking (`<=7d`, `<=15d`, `<=30d`, `expired`), FEFO queue wastage estimation, and strict safety guards preventing expired distribution.
- **Module D — Smart Redistribution Optimization (MILP)**: Constrained Mixed-Integer Linear Program (`scipy.optimize.milp` / HiGHS) matching surplus and near-expiry batches to predicted shortages while respecting reserve stock, route capacities, and transit shelf life, with human-in-the-loop approval.
- **Module E — Intelligent Procurement**: Net replenishment calculation (`Forecast + Safety Stock - Usable Inventory - Confirmed Incoming`) with MOQ rounding and duplicate PO prevention.
- **Module F — Explainable AI (SHAP)**: Real `shap.TreeExplainer` feature attributions and plain-language clinical explanations for every risk prediction.
- **Innovation Features**:
  - **What-If Crisis Simulator**: Live ML + MILP recalculation under demand surges (`+30% / +50% / +100%`), supplier delays, stock depletion, and transport disruptions.
  - **Healthcare Network Resilience Score**: Transparent weighted operational index (`0–100`) with full factor decomposition.
  - **Counterfactual Decision Intelligence**: Without-intervention vs with-intervention shortage, wastage, and financial comparisons.
  - **Grounded AI Decision Assistant**: Queries live SQLAlchemy database records, ML predictions, SHAP explanations, and MILP outputs without inventing data.

---

## Technology Stack
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, Recharts, React Router, Axios, Lucide React, React Hook Form, Zod
- **Backend**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic
- **AI/ML & Optimization**: Pandas, NumPy, Scikit-learn, SHAP (`TreeExplainer`), SciPy (`scipy.optimize.milp` HiGHS)
- **Database**: PostgreSQL (production) / SQLite WAL (local fallback)
- **Security**: JWT (`PyJWT`), Argon2id (`argon2-cffi`), RBAC, Facility-Level Data Isolation, Sliding-Window Rate Limiting, Security Headers, Audit Logs

---

## Quick Start (Local)
```bash
# 1. Backend
cd backend
pip install -r requirements.txt
alembic upgrade head
python scripts/seed_db.py
python scripts/train_models.py
uvicorn app.main:app --reload --port 8000

# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` (API Swagger docs at `http://localhost:8000/docs`).

## Documentation Index
- [System Architecture](docs/architecture.md)
- [Database ER Diagram](docs/database-er.md)
- [AI/ML & Optimization Methodology](docs/ai-ml-methodology.md)
- [Model Evaluation Report](docs/model-evaluation.md)
- [Performance Benchmark Report](docs/performance-report.md)
- [Security Documentation](docs/security.md)
- [API Documentation](docs/api-documentation.md)
- [Installation Guide](docs/installation-guide.md)
- [Deployment Guide](docs/deployment-guide.md)
- [Hackathon Demo Script](docs/hackathon-demo-script.md)
- [Limitations & Future Scope](docs/limitations-and-future-scope.md)
