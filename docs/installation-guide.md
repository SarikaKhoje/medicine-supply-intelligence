# MediSync AI — Installation & Local Setup Guide

## Prerequisites
- Python 3.12+
- Node.js 20+ & npm
- (Optional) Docker & Docker Compose

## 1. Environment Variables
```bash
cp .env.example .env
```
Edit `.env` and set a strong `JWT_SECRET_KEY` (e.g., `python -c "import secrets; print(secrets.token_urlsafe(48))"`).

## 2. Backend Setup (SQLite Local Fallback)
```bash
cd backend
pip install -r requirements.txt
alembic upgrade head
python scripts/seed_db.py
python scripts/train_models.py
uvicorn app.main:app --reload --port 8000
```
- Swagger API Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`

## 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
- Application URL: `http://localhost:5173`

## 4. Docker Compose (PostgreSQL + Backend + Frontend)
```bash
docker compose up --build
```
- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`
