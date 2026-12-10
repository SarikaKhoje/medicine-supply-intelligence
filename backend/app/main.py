from contextlib import asynccontextmanager
import threading

from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.deps import enforce_rate_limit
from app.api.routes import (
    ai,
    auth,
    facilities,
    inventory,
    procurement,
    redistribution,
    reports,
    simulations,
    users,
)
from app.core.config import get_settings
from app.core.logging_config import logger
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.ml.pipeline import compute_live_predictions, ensure_models_ready
from app.ml.synthetic_data import seed_database

settings = get_settings()


def _background_bootstrap() -> None:
    db = SessionLocal()
    try:
        seed_database(db, seed=settings.RANDOM_SEED)
        ensure_models_ready(db)
        compute_live_predictions(db)
    except Exception as exc:
        logger.exception("Startup initialization error: %s", exc)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Validate production secrets, initialize schema, and start background ML bootstrap."""
    settings.validate_production_secrets()
    Base.metadata.create_all(bind=engine)
    # Run seeding + ML artifact check asynchronously so free-tier PaaS port checks pass immediately
    threading.Thread(target=_background_bootstrap, daemon=True).start()
    yield


app = FastAPI(
    title="MediSync AI API",
    description=(
        "AI-Powered Medicine Supply Intelligence, Predictive Analytics & Smart Redistribution Platform. "
        "Provides Demand Forecasting, Stockout Prediction, SHAP Explainable AI, FEFO Expiry Intelligence, "
        "Constrained MILP Redistribution Optimization, Intelligent Procurement, and Crisis Simulations."
    ),
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
    dependencies=[Depends(enforce_rate_limit)],
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Attach HTTP security, CSP, HSTS, and cache-control response headers."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    if request.url.path.startswith(("/docs", "/redoc")):
        response.headers["Content-Security-Policy"] = "default-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; img-src 'self' data: https://fastapi.tiangolo.com; frame-ancestors 'none';"
    else:
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; object-src 'none';"
    if settings.ENVIRONMENT.lower() == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/auth") else "private, max-age=0"
    return response


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception):
    """Handle uncaught exceptions without leaking internal stack traces."""
    logger.exception("Unhandled server error: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal error occurred while processing the request."},
    )


@app.get("/health", tags=["System"])
def health_check():
    """Verify API liveness and SQL database connectivity."""
    db_ok = False
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    finally:
        db.close()
    return {
        "status": "healthy" if db_ok else "degraded",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "database": "connected" if db_ok else "error",
    }


app.include_router(auth.router)
app.include_router(facilities.router)
app.include_router(inventory.router)
app.include_router(ai.router)
app.include_router(redistribution.router)
app.include_router(procurement.router)
app.include_router(simulations.router)
app.include_router(reports.router)
app.include_router(users.router)
