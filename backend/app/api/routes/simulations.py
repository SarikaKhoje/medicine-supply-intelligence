from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission, resolve_facility_scope
from app.core.rate_limit import get_client_ip
from app.db.session import get_db
from app.ml.decision_assistant import answer_grounded_query
from app.ml.simulator import run_whatif_simulation
from app.models.domain import SimulationScenario, User
from app.schemas.schemas import AssistantQueryRequest, SimulationRunRequest
from app.services.audit import log_audit_event

router = APIRouter(prefix="/api", tags=["Simulations & AI Assistant"])


@router.post("/simulations/run")
def run_simulation(
    payload: SimulationRunRequest,
    request: Request,
    current_user: User = Depends(require_permission("run_simulations")),
    db: Session = Depends(get_db),
):
    """Execute live what-if disruption recalculation across ML, MILP, and resilience metrics."""
    scoped_facility_id = resolve_facility_scope(payload.facility_id, current_user)
    result = run_whatif_simulation(
        db=db,
        name=payload.name,
        user_id=current_user.id,
        facility_id=scoped_facility_id,
        medicine_id=payload.medicine_id,
        demand_multiplier=payload.demand_multiplier,
        supplier_delay_days=payload.supplier_delay_days,
        stock_depletion_pct=payload.stock_depletion_pct,
        transport_disruption_pct=payload.transport_disruption_pct,
    )
    log_audit_event(
        db,
        action="SIMULATION_EXECUTED",
        resource_type="simulation_scenario",
        resource_id=str(result["id"]),
        user=current_user,
        facility_id=scoped_facility_id,
        ip_address=get_client_ip(request),
        details=result["parameters"],
    )
    return result


@router.get("/simulations/history")
def get_simulation_history(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return facility-scoped simulation run history."""
    perms = current_user.role.permissions_json if current_user.role else {}
    q = db.query(SimulationScenario).order_by(SimulationScenario.created_at.desc())
    if not perms.get("cross_facility", False):
        q = q.filter(
            (SimulationScenario.facility_id == current_user.facility_id)
            | (SimulationScenario.created_by_user_id == current_user.id)
        )
    rows = q.limit(limit).all()
    return {
        "simulations": [
            {
                "id": s.id,
                "name": s.name,
                "demand_multiplier": s.demand_multiplier,
                "supplier_delay_days": s.supplier_delay_days,
                "stock_depletion_pct": s.stock_depletion_pct,
                "transport_disruption_pct": s.transport_disruption_pct,
                "baseline": s.baseline_summary_json,
                "simulated": s.simulated_summary_json,
                "delta_summary": s.delta_summary_json,
                "created_at": s.created_at.isoformat(),
            }
            for s in rows
        ]
    }


@router.post("/assistant/query")
def query_ai_assistant(
    payload: AssistantQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Answer natural-language supply-chain queries strictly from live DB and ML outputs."""
    scoped_facility_id = resolve_facility_scope(payload.facility_id, current_user)
    return answer_grounded_query(
        db=db,
        question=payload.question,
        facility_scope_id=scoped_facility_id,
        user_id=current_user.id,
    )
