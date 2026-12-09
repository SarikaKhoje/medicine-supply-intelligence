# MediSync AI — Production Deployment Guide

## Architecture
- **Frontend**: Vercel (`frontend/` root directory)
- **Backend**: Render Web Service (`render.yaml` provided)
- **Database**: Managed PostgreSQL (Render PostgreSQL / Supabase / Neon)

## 1. Deploy Backend & PostgreSQL on Render
1. Push this repository to GitHub (`medicine-supply-intelligence`).
2. In Render, choose **New + -> Blueprint** and select the repository (`render.yaml` auto-configures `medisync-ai-backend` and `medisync-ai-db`).
3. Set `CORS_ORIGINS` to your Vercel production domain (e.g., `https://medicine-supply-intelligence.vercel.app`).
4. On startup, Render runs:
   ```bash
   alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT
   ```
   The FastAPI lifespan hook automatically seeds the demo network (if empty) and trains & persists model artifacts if not yet present.

## 2. Deploy Frontend on Vercel
1. Import the repository in Vercel with **Root Directory** = `frontend`.
2. Build Command: `npm run build` | Output Directory: `dist`.
3. Add Environment Variable:
   - `VITE_API_BASE_URL` = `https://medisync-ai-backend.onrender.com` (your live Render URL — never use `localhost`).
4. Deploy and verify login, Executive Dashboard, AI Prediction Center, Redistribution, Simulator, and Swagger `/docs`.

## 3. Backup & Recovery Guidance
- Enable automated daily PostgreSQL snapshots on your managed DB provider.
- Model artifacts (`backend/artifacts/*.joblib`) are deterministic (`RANDOM_SEED=42`) and can be regenerated via `POST /api/ai/train` or `python scripts/train_models.py` from database consumption records.
