# MediSync AI — System Architecture

MediSync AI follows a modular three-tier architecture designed for hospital-network scalability, strict facility-level data isolation, and deterministic ML + mathematical optimization execution.

```mermaid
flowchart TB
    subgraph Client["Frontend Layer (React 18 + Vite + TypeScript + Tailwind + Recharts)"]
        UI["11 Functional Modules\n(Dashboard, Facilities, Inventory, AI Center, Expiry, Redistribution, Procurement, Simulator, Assistant, Reports)"]
        AuthCtx["JWT Auth Context + RBAC Route Guards"]
    end

    subgraph API["Backend API Layer (FastAPI + Pydantic v2 + Security Middleware)"]
        Gateway["CORS + Security Headers + Sliding-Window Rate Limiter"]
        Routes["REST Routers\n(/auth, /facilities, /inventory, /ai, /redistribution, /procurement, /simulations, /assistant, /reports)"]
        RBAC["JWT Verification + RBAC Permission Guards + Facility Scope Isolation"]
    end

    subgraph Intelligence["Core AI/ML & Optimization Engine (Python)"]
        Forecast["Module A: Demand Forecasting\n(GBR + Quantile GBR 10%/90% + RFR + Ridge + Baseline)"]
        Stockout["Module B: Stockout Prediction\n(Recall-Tuned GBC / RF + Trajectory Runway)"]
        SHAP["Module F: Explainable AI\n(SHAP TreeExplainer)"]
        Expiry["Module C: Expiry Intelligence\n(FEFO Queue + Wastage Estimation)"]
        MILP["Module D: Smart Redistribution\n(SciPy HiGHS Constrained MILP)"]
        Proc["Module E: Intelligent Procurement\n(Net Replenishment + MOQ)"]
        Sim["What-If Crisis Simulator & Resilience Score & Grounded Assistant"]
    end

    subgraph Storage["Persistence & Artifact Layer"]
        DB[("PostgreSQL (Production)\nSQLite WAL (Local Dev)\n19 Normalized Tables + Alembic")]
        Artifacts["Joblib Model Bundles\n(demand_forecast_bundle, stockout_classifier_bundle)"]
    end

    UI --> AuthCtx --> Gateway --> Routes --> RBAC
    RBAC --> Intelligence
    Intelligence --> DB
    Intelligence --> Artifacts
```

## Key Architectural Guarantees
1. **Zero Data Leakage Training**: Chronological date splits (`train <= 70%`, `val 70–85%`, `test > 85%`) with strictly shifted (`t-1` and earlier) features.
2. **Human-in-the-Loop Governance**: MILP redistribution proposals and procurement recommendations require explicit authorized approval before inventory balances or Purchase Orders are mutated.
3. **Atomic Transactions**: Approved transfers deduct source batch stock, credit destination batch stock, and append `StockMovement` + `AuditLog` rows within a single SQLAlchemy transaction.
4. **Facility-Level Isolation**: Non-admin roles (`Hospital Administrator`, `Inventory Manager`, `Authorized Staff`) are scoped at the dependency layer (`resolve_facility_scope`) to their assigned `facility_id`.
