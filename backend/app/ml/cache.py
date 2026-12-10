from pathlib import Path
import threading
import time
from typing import Any, Dict, Optional, Tuple

import joblib

from app.ml.explainability import build_tree_explainer

_MODEL_CACHE: Dict[str, Any] = {}
_PREDICTION_CACHE: Dict[Tuple[Any, ...], Tuple[float, Dict[str, Any]]] = {}
_DASHBOARD_CACHE: Dict[Optional[int], Tuple[float, Dict[str, Any]]] = {}
_CACHE_LOCK = threading.Lock()
_PREDICTION_CACHE_TTL_SECONDS = 60.0


def clear_model_cache() -> None:
    """Clear in-memory ML model bundles, prediction cache, and dashboard cache."""
    with _CACHE_LOCK:
        _MODEL_CACHE.clear()
        _PREDICTION_CACHE.clear()
        _DASHBOARD_CACHE.clear()


def invalidate_prediction_cache() -> None:
    """Clear cached inference & dashboard snapshots after inventory, facility, transfer, or model mutations."""
    with _CACHE_LOCK:
        _PREDICTION_CACHE.clear()
        _DASHBOARD_CACHE.clear()


def get_cached_dashboard(scope_id: Optional[int]) -> Optional[Dict[str, Any]]:
    """Return cached dashboard summary if within TTL, else None."""
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _DASHBOARD_CACHE.get(scope_id)
        if cached and (now - cached[0]) < _PREDICTION_CACHE_TTL_SECONDS:
            return cached[1]
    return None


def set_cached_dashboard(scope_id: Optional[int], value: Dict[str, Any]) -> None:
    """Store computed dashboard payload in TTL cache."""
    with _CACHE_LOCK:
        _DASHBOARD_CACHE[scope_id] = (time.monotonic(), value)


def get_cached_prediction(cache_key: Tuple[Any, ...]) -> Optional[Dict[str, Any]]:
    """Return cached live ML inference payload if within TTL, else None."""
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _PREDICTION_CACHE.get(cache_key)
        if cached and (now - cached[0]) < _PREDICTION_CACHE_TTL_SECONDS:
            return cached[1]
    return None


def set_cached_prediction(cache_key: Tuple[Any, ...], value: Dict[str, Any]) -> None:
    """Store live ML inference payload in TTL cache."""
    with _CACHE_LOCK:
        _PREDICTION_CACHE[cache_key] = (time.monotonic(), value)


def load_model_bundles(artifacts_dir: Path) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Load and cache trained demand and stockout joblib bundles plus SHAP TreeExplainer."""
    demand_path = artifacts_dir / "demand_forecast_bundle.joblib"
    stockout_path = artifacts_dir / "stockout_classifier_bundle.joblib"

    with _CACHE_LOCK:
        if "demand" not in _MODEL_CACHE and demand_path.exists():
            _MODEL_CACHE["demand"] = joblib.load(demand_path)
        if "stockout" not in _MODEL_CACHE and stockout_path.exists():
            bundle = joblib.load(stockout_path)
            bundle["explainer"] = build_tree_explainer(bundle["model"])
            _MODEL_CACHE["stockout"] = bundle

        if "demand" not in _MODEL_CACHE or "stockout" not in _MODEL_CACHE:
            raise RuntimeError("ML model artifacts are not trained yet.")

        return _MODEL_CACHE["demand"], _MODEL_CACHE["stockout"]
