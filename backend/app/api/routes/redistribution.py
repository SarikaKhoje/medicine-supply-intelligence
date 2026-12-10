from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission, resolve_facility_scope
from app.core.rate_limit import get_client_ip
from app.db.session import get_db
from app.ml.pipeline import compute_live_predictions, invalidate_prediction_cache
from app.ml.redistribution_optimizer import solve_redistribution_milp
from app.models.domain import (
    Facility,
    Inventory,
    Medicine,
    MedicineBatch,
    RedistributionRecommendation,
    StockMovement,
    TransferProposal,
    User,
)
from app.schemas.schemas import RedistributionOptimizeRequest, TransferDecisionRequest
from app.services.audit import log_audit_event

router = APIRouter(prefix="/api/redistribution", tags=["Smart Redistribution"])


@router.post("/optimize")
def run_redistribution_optimization(
    payload: RedistributionOptimizeRequest,
    request: Request,
    current_user: User = Depends(require_permission("manage_inventory")),
    db: Session = Depends(get_db),
):
    """Run constrained MILP optimizer and persist proposed transfer recommendations."""
    live = compute_live_predictions(db)
    result = solve_redistribution_milp(
        db=db,
        demand_forecast_map=live["demand_14d_map"],
        stockout_risk_map=live["stockout_risk_map"],
        horizon_days=payload.horizon_days,
        transport_disruption_pct=payload.transport_disruption_pct,
    )

    # Clear unapproved pending proposals and persist fresh optimizer run
    db.query(TransferProposal).filter(TransferProposal.status == "pending_approval").delete(synchronize_session=False)
    db.query(RedistributionRecommendation).filter(RedistributionRecommendation.status == "proposed").delete(synchronize_session=False)
    db.flush()

    created_ids = []
    for r in result["recommendations"]:
        rr = RedistributionRecommendation(
            run_id=r["run_id"],
            source_facility_id=r["source_facility_id"],
            destination_facility_id=r["destination_facility_id"],
            medicine_id=r["medicine_id"],
            batch_id=r["batch_id"],
            recommended_qty=r["recommended_qty"],
            expected_arrival_hours=r["expected_arrival_hours"],
            estimated_shortage_reduction=r["estimated_shortage_reduction"],
            estimated_expiry_saved_qty=r["estimated_expiry_saved_qty"],
            transport_cost=r["transport_cost"],
            net_benefit_score=r["net_benefit_score"],
            explanation_text=r["explanation_text"],
            counterfactual_json=r["counterfactual_json"],
            status="proposed",
        )
        db.add(rr)
        db.flush()
        db.add(
            TransferProposal(
                recommendation_id=rr.id,
                source_facility_id=rr.source_facility_id,
                destination_facility_id=rr.destination_facility_id,
                medicine_id=rr.medicine_id,
                batch_id=rr.batch_id,
                quantity=rr.recommended_qty,
                status="pending_approval",
            )
        )
        created_ids.append(rr.id)

    db.commit()
    log_audit_event(
        db,
        action="REDISTRIBUTION_OPTIMIZED",
        resource_type="redistribution_run",
        resource_id=result["run_id"],
        user=current_user,
        ip_address=get_client_ip(request),
        details={"proposals": len(created_ids), "units": result["total_units_redistributed"]},
    )
    return result


@router.get("/recommendations")
def list_redistribution_recommendations(
    facility_id: Optional[int] = Query(default=None, gt=0),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List facility-scoped redistribution recommendations and counterfactual impact."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    facilities = {f.id: f for f in db.query(Facility).all()}
    medicines = {m.id: m for m in db.query(Medicine).all()}
    batches = {b.id: b for b in db.query(MedicineBatch).all()}

    q = db.query(RedistributionRecommendation).order_by(RedistributionRecommendation.net_benefit_score.desc())
    if scoped_facility_id is not None:
        q = q.filter(
            (RedistributionRecommendation.source_facility_id == scoped_facility_id)
            | (RedistributionRecommendation.destination_facility_id == scoped_facility_id)
        )
    if status_filter:
        q = q.filter(RedistributionRecommendation.status == status_filter)

    recs = q.all()
    items = []
    for r in recs:
        src = facilities.get(r.source_facility_id)
        dst = facilities.get(r.destination_facility_id)
        med = medicines.get(r.medicine_id)
        bat = batches.get(r.batch_id)
        items.append(
            {
                "id": r.id,
                "run_id": r.run_id,
                "source_facility_id": r.source_facility_id,
                "source_facility_name": src.name if src else "Unknown",
                "destination_facility_id": r.destination_facility_id,
                "destination_facility_name": dst.name if dst else "Unknown",
                "medicine_id": r.medicine_id,
                "medicine_name": med.name if med else "Unknown",
                "medicine_sku": med.sku if med else "",
                "batch_id": r.batch_id,
                "batch_number": bat.batch_number if bat else "",
                "batch_expiry_date": bat.expiry_date.isoformat() if bat else "",
                "recommended_qty": r.recommended_qty,
                "expected_arrival_hours": r.expected_arrival_hours,
                "estimated_shortage_reduction": r.estimated_shortage_reduction,
                "estimated_expiry_saved_qty": r.estimated_expiry_saved_qty,
                "transport_cost": r.transport_cost,
                "net_benefit_score": r.net_benefit_score,
                "explanation_text": r.explanation_text,
                "counterfactual": r.counterfactual_json,
                "status": r.status,
                "created_at": r.created_at.isoformat(),
            }
        )

    return {"recommendations": items, "total": len(items)}


def _load_reviewable_recommendation(
    db: Session, recommendation_id: int, current_user: User, action_verb: str
) -> RedistributionRecommendation:
    """Validate recommendation existence, facility authorization, and pending status."""
    rec = db.query(RedistributionRecommendation).filter(RedistributionRecommendation.id == recommendation_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Redistribution recommendation not found.")
    perms = current_user.role.permissions_json if current_user.role else {}
    if not perms.get("cross_facility", False) and current_user.facility_id not in (
        rec.source_facility_id,
        rec.destination_facility_id,
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Cannot {action_verb} transfer outside your facility.")
    if rec.status != "proposed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Recommendation already in '{rec.status}' state.")
    return rec


@router.post("/{recommendation_id}/approve")
def approve_redistribution(
    recommendation_id: int,
    payload: TransferDecisionRequest,
    request: Request,
    current_user: User = Depends(require_permission("approve_transfers")),
    db: Session = Depends(get_db),
):
    """Approve a pending transfer proposal and atomically transfer batch inventory."""
    rec = _load_reviewable_recommendation(db, recommendation_id, current_user, "approve")

    src_inv = (
        db.query(Inventory)
        .filter(
            Inventory.facility_id == rec.source_facility_id,
            Inventory.medicine_id == rec.medicine_id,
            Inventory.batch_id == rec.batch_id,
        )
        .first()
    )
    if not src_inv or (src_inv.quantity_on_hand - src_inv.reserved_quantity) < rec.recommended_qty:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Insufficient transferable batch inventory at source facility.",
        )

    # Atomic inventory transfer execution inside DB transaction
    src_inv.quantity_on_hand -= rec.recommended_qty

    dst_inv = (
        db.query(Inventory)
        .filter(
            Inventory.facility_id == rec.destination_facility_id,
            Inventory.medicine_id == rec.medicine_id,
            Inventory.batch_id == rec.batch_id,
        )
        .first()
    )
    if dst_inv:
        dst_inv.quantity_on_hand += rec.recommended_qty
    else:
        db.add(
            Inventory(
                facility_id=rec.destination_facility_id,
                medicine_id=rec.medicine_id,
                batch_id=rec.batch_id,
                quantity_on_hand=rec.recommended_qty,
                reserved_quantity=0,
                safety_stock=src_inv.safety_stock,
                reorder_point=src_inv.reorder_point,
            )
        )

    db.add(
        StockMovement(
            facility_id=rec.source_facility_id,
            medicine_id=rec.medicine_id,
            batch_id=rec.batch_id,
            movement_type="transfer_out",
            quantity_delta=-rec.recommended_qty,
            reference_id=f"REDIST-{rec.id}",
            notes=f"Approved transfer to facility #{rec.destination_facility_id}",
            performed_by_user_id=current_user.id,
        )
    )
    db.add(
        StockMovement(
            facility_id=rec.destination_facility_id,
            medicine_id=rec.medicine_id,
            batch_id=rec.batch_id,
            movement_type="transfer_in",
            quantity_delta=rec.recommended_qty,
            reference_id=f"REDIST-{rec.id}",
            notes=f"Approved transfer from facility #{rec.source_facility_id}",
            performed_by_user_id=current_user.id,
        )
    )

    rec.status = "approved"
    proposal = db.query(TransferProposal).filter(TransferProposal.recommendation_id == rec.id).first()
    if proposal:
        proposal.status = "approved"
        proposal.approved_by_user_id = current_user.id
        proposal.decision_notes = payload.decision_notes or "Authorized via MediSync Redistribution Center"
        proposal.decided_at = datetime.now(timezone.utc)

    db.commit()
    invalidate_prediction_cache()
    log_audit_event(
        db,
        action="REDISTRIBUTION_APPROVED",
        resource_type="redistribution_recommendation",
        resource_id=str(rec.id),
        user=current_user,
        facility_id=rec.destination_facility_id,
        ip_address=get_client_ip(request),
        details={"qty": rec.recommended_qty, "medicine_id": rec.medicine_id},
    )
    return {"id": rec.id, "status": "approved", "quantity_transferred": rec.recommended_qty}


@router.post("/{recommendation_id}/reject")
def reject_redistribution(
    recommendation_id: int,
    payload: TransferDecisionRequest,
    request: Request,
    current_user: User = Depends(require_permission("approve_transfers")),
    db: Session = Depends(get_db),
):
    """Reject a pending redistribution proposal and record the reviewer decision."""
    rec = _load_reviewable_recommendation(db, recommendation_id, current_user, "reject")

    rec.status = "rejected"
    proposal = db.query(TransferProposal).filter(TransferProposal.recommendation_id == rec.id).first()
    if proposal:
        proposal.status = "rejected"
        proposal.approved_by_user_id = current_user.id
        proposal.decision_notes = payload.decision_notes or "Rejected by clinical logistics reviewer"
        proposal.decided_at = datetime.now(timezone.utc)

    db.commit()
    log_audit_event(
        db,
        action="REDISTRIBUTION_REJECTED",
        resource_type="redistribution_recommendation",
        resource_id=str(rec.id),
        user=current_user,
        facility_id=rec.destination_facility_id,
        ip_address=get_client_ip(request),
        details={"notes": payload.decision_notes},
    )
    return {"id": rec.id, "status": "rejected"}
