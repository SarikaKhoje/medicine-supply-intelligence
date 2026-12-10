from datetime import date, timedelta
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission, resolve_facility_scope
from app.core.rate_limit import get_client_ip
from app.db.session import get_db
from app.ml.pipeline import invalidate_prediction_cache
from app.models.domain import (
    Facility,
    IncomingShipment,
    Medicine,
    ProcurementRecommendation,
    PurchaseOrder,
    Supplier,
    User,
)
from app.services.audit import log_audit_event

router = APIRouter(prefix="/api/procurement", tags=["Intelligent Procurement"])


@router.get("/recommendations")
def list_procurement_recommendations(
    facility_id: Optional[int] = Query(default=None, gt=0),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List facility-scoped procurement recommendations ordered by risk and cost."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    facilities = {f.id: f for f in db.query(Facility).all()}
    medicines = {m.id: m for m in db.query(Medicine).all()}
    suppliers = {s.id: s for s in db.query(Supplier).all()}

    q = db.query(ProcurementRecommendation)
    if scoped_facility_id is not None:
        q = q.filter(ProcurementRecommendation.facility_id == scoped_facility_id)
    if status_filter:
        q = q.filter(ProcurementRecommendation.status == status_filter)

    rows = q.order_by(ProcurementRecommendation.stockout_risk_score.desc(), ProcurementRecommendation.estimated_cost.desc()).all()

    items = []
    for pr in rows:
        fac = facilities.get(pr.facility_id)
        med = medicines.get(pr.medicine_id)
        sup = suppliers.get(pr.supplier_id)
        items.append(
            {
                "id": pr.id,
                "facility_id": pr.facility_id,
                "facility_name": fac.name if fac else "Unknown",
                "medicine_id": pr.medicine_id,
                "medicine_name": med.name if med else "Unknown",
                "medicine_sku": med.sku if med else "",
                "supplier_id": pr.supplier_id,
                "supplier_name": sup.name if sup else "Unknown",
                "supplier_lead_time_days": sup.lead_time_days if sup else 7,
                "forecast_demand_replenishment": pr.forecast_demand_replenishment,
                "safety_stock": pr.safety_stock,
                "usable_inventory": pr.usable_inventory,
                "confirmed_incoming": pr.confirmed_incoming,
                "recommended_qty": pr.recommended_qty,
                "priority": pr.priority,
                "suggested_order_date": pr.suggested_order_date.isoformat(),
                "estimated_cost": pr.estimated_cost,
                "stockout_risk_score": pr.stockout_risk_score,
                "explanation_text": pr.explanation_text,
                "status": pr.status,
                "created_at": pr.created_at.isoformat(),
            }
        )

    return {
        "recommendations": items,
        "total": len(items),
        "total_estimated_cost": round(sum(i["estimated_cost"] for i in items), 2),
    }


@router.post("/{recommendation_id}/approve")
def approve_procurement(
    recommendation_id: int,
    request: Request,
    current_user: User = Depends(require_permission("approve_procurement")),
    db: Session = Depends(get_db),
):
    """Convert an approved procurement recommendation into a live purchase order and shipment."""
    pr = db.query(ProcurementRecommendation).filter(ProcurementRecommendation.id == recommendation_id).first()
    if not pr:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Procurement recommendation not found.")

    resolve_facility_scope(pr.facility_id, current_user)
    if pr.status != "recommended":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Procurement item already '{pr.status}'.")

    med = db.query(Medicine).filter(Medicine.id == pr.medicine_id).first()
    sup = db.query(Supplier).filter(Supplier.id == pr.supplier_id).first()
    today = date.today()
    po_number = f"PO-{today.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    lead_days = sup.lead_time_days if sup else 7

    po = PurchaseOrder(
        po_number=po_number,
        facility_id=pr.facility_id,
        medicine_id=pr.medicine_id,
        supplier_id=pr.supplier_id,
        quantity_ordered=pr.recommended_qty,
        unit_cost=med.unit_cost if med else round(pr.estimated_cost / max(1, pr.recommended_qty), 2),
        total_cost=pr.estimated_cost,
        status="confirmed",
        order_date=today,
        expected_delivery_date=today + timedelta(days=lead_days),
        created_by_user_id=current_user.id,
    )
    db.add(po)
    db.flush()

    db.add(
        IncomingShipment(
            shipment_code=f"SHP-{po_number.split('-')[-1]}",
            purchase_order_id=po.id,
            facility_id=pr.facility_id,
            medicine_id=pr.medicine_id,
            batch_number=f"BCH-PO-{po_number.split('-')[-1]}",
            quantity=pr.recommended_qty,
            expiry_date=today + timedelta(days=med.shelf_life_days if med else 365),
            expected_arrival_date=po.expected_delivery_date,
            status="scheduled",
            delay_days=0,
        )
    )

    pr.status = "ordered"
    pr.approved_by_user_id = current_user.id
    db.commit()
    invalidate_prediction_cache()

    log_audit_event(
        db,
        action="PROCUREMENT_APPROVED",
        resource_type="purchase_order",
        resource_id=po.po_number,
        user=current_user,
        facility_id=pr.facility_id,
        ip_address=get_client_ip(request),
        details={"qty": pr.recommended_qty, "cost": pr.estimated_cost},
    )
    return {
        "recommendation_id": pr.id,
        "status": "ordered",
        "po_number": po.po_number,
        "expected_delivery_date": po.expected_delivery_date.isoformat(),
    }


@router.get("/purchase-orders")
def list_purchase_orders(
    facility_id: Optional[int] = Query(default=None, gt=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List facility-scoped purchase orders with supplier and delivery status."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    facilities = {f.id: f for f in db.query(Facility).all()}
    medicines = {m.id: m for m in db.query(Medicine).all()}
    suppliers = {s.id: s for s in db.query(Supplier).all()}

    q = db.query(PurchaseOrder).order_by(PurchaseOrder.created_at.desc())
    if scoped_facility_id is not None:
        q = q.filter(PurchaseOrder.facility_id == scoped_facility_id)

    orders = q.all()
    return {
        "purchase_orders": [
            {
                "id": po.id,
                "po_number": po.po_number,
                "facility_id": po.facility_id,
                "facility_name": facilities[po.facility_id].name if po.facility_id in facilities else "Unknown",
                "medicine_name": medicines[po.medicine_id].name if po.medicine_id in medicines else "Unknown",
                "supplier_name": suppliers[po.supplier_id].name if po.supplier_id in suppliers else "Unknown",
                "quantity_ordered": po.quantity_ordered,
                "total_cost": po.total_cost,
                "status": po.status,
                "order_date": po.order_date.isoformat(),
                "expected_delivery_date": po.expected_delivery_date.isoformat(),
            }
            for po in orders
        ]
    }
