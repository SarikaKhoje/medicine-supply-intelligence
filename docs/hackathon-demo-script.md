# MediSync AI — Competition Demonstration Script (Steps 1–9)

## Demo Credentials
- **System Administrator (Full Network)**: `admin@medisync.ai` / `Admin@1234`
- **Mumbai Hospital Director (Shortage Facility)**: `director.mumbai@medisync.ai` / `Hospital@1234`
- **Pune Hospital Director (Surplus Facility)**: `director.pune@medisync.ai` / `Hospital@1234`

## Live Walkthrough (3–5 Minutes)
1. **Login & RBAC**: Sign in as `System Admin` using the quick-fill button on `/login`. Highlight Argon2id + JWT + facility isolation.
2. **Executive Dashboard (`/`)**: Show the 6 hospitals, 32 essential medicines, **Network Resilience Score**, and Risk Distribution chart.
3. **Critical Stockout Prediction (`/predictions`)**: Inspect **Metro Apex Tertiary Hospital (`FAC-MUM-01`) — Meropenem 1g IV**, showing `< 2 days` cover and Critical risk. Click **SHAP** to show the exact `SHAP TreeExplainer` feature drivers (`days_of_cover`, `stock_to_safety_ratio`, `avg_daily_consumption_7d`).
4. **Expiry Intelligence (`/expiry`)**: Show **Sahyadri Regional Medical Center (`FAC-PUN-02`)** holding batch `BCH-DEMO-MERO-EXP14` (`220 units`, **14 days** remaining) that cannot be locally consumed in time.
5. **Smart Redistribution Optimization (`/redistribution`)**: Show the HiGHS MILP proposal transferring Meropenem from `FAC-PUN-02` → `FAC-MUM-01`, rescuing near-expiry stock while relieving the critical shortage, complete with counterfactual net benefit.
6. **Procurement Recalculation (`/procurement`)**: Show how net procurement deducts usable stock, confirmed incoming POs, and redistributed transfers before recommending MOQ-rounded replenishment.
7. **What-If Crisis Simulator (`/simulator`)**: Click `+50% Surge + 4d Delay` and execute live recalculation to compare Original vs Crisis shortage units, resilience drop, and counterfactual mitigation.
8. **AI Decision Assistant (`/assistant`)**: Click `"Which medicines may run out in the next 7 days?"` or `"Why is Metro Apex at critical risk for Meropenem?"` to show 100% DB-grounded answers.
9. **Approve Transfer (`/redistribution`)**: Click **Approve** on the Meropenem transfer proposal and return to `/` to see updated stock and pending transfer counts!
