from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission, resolve_facility_scope
from app.core.rate_limit import get_client_ip
from app.db.session import get_db
from app.ml.pipeline import invalidate_prediction_cache
from app.models.domain import (
    Facility,
    Inventory,
    Medicine,
    MedicineBatch,
    StockMovement,
    Supplier,
    User,
)
from app.schemas.schemas import InventoryAdjustCreate
from app.services.audit import log_audit_event

router = APIRouter(prefix="/api", tags=["Inventory & Medicines"])


@router.get("/medicines")
def list_medicines(
    search: Optional[str] = Query(default=None, max_length=100),
    category: Optional[str] = Query(default=None, max_length=80),
    critical_only: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Search and filter the medicine catalogue with primary supplier metadata."""
    q = db.query(Medicine, Supplier).join(Supplier, Supplier.id == Medicine.primary_supplier_id)
    if search:
        pattern = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Medicine.name.ilike(pattern),
                Medicine.generic_name.ilike(pattern),
                Medicine.sku.ilike(pattern),
            )
        )
    if category:
        q = q.filter(Medicine.category == category)
    if critical_only:
        q = q.filter(Medicine.is_critical == True)

    rows = q.order_by(Medicine.sku.asc()).all()
    return {
        "medicines": [
            {
                "id": m.id,
                "sku": m.sku,
                "name": m.name,
                "generic_name": m.generic_name,
                "category": m.category,
                "dosage_form": m.dosage_form,
                "strength": m.strength,
                "unit_of_measure": m.unit_of_measure,
                "unit_cost": m.unit_cost,
                "storage_temp": m.storage_temp,
                "is_critical": m.is_critical,
                "min_order_qty": m.min_order_qty,
                "shelf_life_days": m.shelf_life_days,
                "supplier_name": s.name,
                "supplier_lead_time_days": s.lead_time_days,
            }
            for m, s in rows
        ],
        "total": len(rows),
    }


@router.get("/suppliers")
def list_suppliers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List registered pharmaceutical suppliers."""
    suppliers = db.query(Supplier).order_by(Supplier.id.asc()).all()
    return {"suppliers": suppliers}


@router.get("/inventory")
def list_inventory(
    facility_id: Optional[int] = Query(default=None, gt=0),
    category: Optional[str] = Query(default=None, max_length=80),
    search: Optional[str] = Query(default=None, max_length=100),
    expiring_within_days: Optional[int] = Query(default=None, ge=1, le=365),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=5, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return paginated, facility-scoped batch inventory ordered by FEFO expiry."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    today = date.today()

    q = (
        db.query(Inventory, Medicine, MedicineBatch, Facility, Supplier)
        .join(Medicine, Medicine.id == Inventory.medicine_id)
        .join(MedicineBatch, MedicineBatch.id == Inventory.batch_id)
        .join(Facility, Facility.id == Inventory.facility_id)
        .join(Supplier, Supplier.id == MedicineBatch.supplier_id)
    )
    if scoped_facility_id is not None:
        q = q.filter(Inventory.facility_id == scoped_facility_id)
    if category:
        q = q.filter(Medicine.category == category)
    if search:
        pattern = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Medicine.name.ilike(pattern),
                Medicine.sku.ilike(pattern),
                MedicineBatch.batch_number.ilike(pattern),
                Facility.name.ilike(pattern),
            )
        )
    if expiring_within_days is not None:
        q = q.filter(MedicineBatch.expiry_date <= today + timedelta(days=expiring_within_days))

    total = q.count()
    rows = (
        q.order_by(MedicineBatch.expiry_date.asc(), Inventory.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = []
    for inv, med, batch, fac, sup in rows:
        rem_days = (batch.expiry_date - today).days
        items.append(
            {
                "id": inv.id,
                "facility_id": fac.id,
                "facility_name": fac.name,
                "facility_code": fac.code,
                "medicine_id": med.id,
                "medicine_name": med.name,
                "medicine_sku": med.sku,
                "category": med.category,
                "is_critical": med.is_critical,
                "unit_of_measure": med.unit_of_measure,
                "unit_cost": med.unit_cost,
                "batch_id": batch.id,
                "batch_number": batch.batch_number,
                "expiry_date": batch.expiry_date.isoformat(),
                "remaining_days": rem_days,
                "quality_status": batch.quality_status,
                "supplier_name": sup.name,
                "quantity_on_hand": inv.quantity_on_hand,
                "reserved_quantity": inv.reserved_quantity,
                "safety_stock": inv.safety_stock,
                "reorder_point": inv.reorder_point,
                "last_updated_at": inv.last_updated_at.isoformat(),
            }
        )

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    }


@router.post("/inventory", status_code=status.HTTP_201_CREATED)
def adjust_or_receive_inventory(
    payload: InventoryAdjustCreate,
    request: Request,
    current_user: User = Depends(require_permission("manage_inventory")),
    db: Session = Depends(get_db),
):
    """Record a batch stock receipt, consumption, or adjustment preventing negative balance."""
    scoped_facility_id = resolve_facility_scope(payload.facility_id, current_user)
    fac_id = scoped_facility_id or payload.facility_id

    fac = db.query(Facility).filter(Facility.id == fac_id).first()
    med = db.query(Medicine).filter(Medicine.id == payload.medicine_id).first()
    if not fac or not med:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility or Medicine not found.")

    batch = db.query(MedicineBatch).filter(MedicineBatch.batch_number == payload.batch_number.strip()).first()
    if not batch:
        if payload.quantity_delta <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deduct from a non-existent batch.")
        batch = MedicineBatch(
            batch_number=payload.batch_number.strip(),
            medicine_id=med.id,
            supplier_id=med.primary_supplier_id,
            manufactured_date=payload.expiry_date - timedelta(days=med.shelf_life_days),
            expiry_date=payload.expiry_date,
            unit_cost=med.unit_cost,
            quality_status="approved" if payload.expiry_date > date.today() else "expired",
        )
        db.add(batch)
        db.flush()

    inv = (
        db.query(Inventory)
        .filter(
            Inventory.facility_id == fac.id,
            Inventory.medicine_id == med.id,
            Inventory.batch_id == batch.id,
        )
        .first()
    )

    if not inv:
        if payload.quantity_delta < 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Inventory batch not found at facility.")
        safety = payload.safety_stock if payload.safety_stock is not None else max(15, int(med.min_order_qty * 0.4))
        inv = Inventory(
            facility_id=fac.id,
            medicine_id=med.id,
            batch_id=batch.id,
            quantity_on_hand=payload.quantity_delta,
            reserved_quantity=0,
            safety_stock=safety,
            reorder_point=int(safety * 1.8),
        )
        db.add(inv)
    else:
        new_qty = inv.quantity_on_hand + payload.quantity_delta
        if new_qty < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Negative inventory prevented: available {inv.quantity_on_hand}, requested delta {payload.quantity_delta}.",
            )
        inv.quantity_on_hand = new_qty
        if payload.safety_stock is not None:
            inv.safety_stock = payload.safety_stock

    db.add(
        StockMovement(
            facility_id=fac.id,
            medicine_id=med.id,
            batch_id=batch.id,
            movement_type=payload.movement_type,
            quantity_delta=payload.quantity_delta,
            reference_id=f"MANUAL-{batch.batch_number}",
            notes=payload.notes or "Manual inventory update",
            performed_by_user_id=current_user.id,
        )
    )
    db.commit()
    db.refresh(inv)
    invalidate_prediction_cache()

    log_audit_event(
        db,
        action="INVENTORY_UPDATED",
        resource_type="inventory",
        resource_id=str(inv.id),
        user=current_user,
        facility_id=fac.id,
        ip_address=get_client_ip(request),
        details={"batch": batch.batch_number, "delta": payload.quantity_delta, "new_qty": inv.quantity_on_hand},
    )
    return {
        "inventory_id": inv.id,
        "facility_id": inv.facility_id,
        "medicine_id": inv.medicine_id,
        "batch_number": batch.batch_number,
        "quantity_on_hand": inv.quantity_on_hand,
    }


@router.get("/inventory/movements")
def list_stock_movements(
    facility_id: Optional[int] = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return facility-scoped stock movement ledger history."""
    scoped_facility_id = resolve_facility_scope(facility_id, current_user)
    q = (
        db.query(StockMovement, Facility, Medicine)
        .join(Facility, Facility.id == StockMovement.facility_id)
        .join(Medicine, Medicine.id == StockMovement.medicine_id)
    )
    if scoped_facility_id is not None:
        q = q.filter(StockMovement.facility_id == scoped_facility_id)

    rows = q.order_by(StockMovement.created_at.desc(), StockMovement.id.desc()).limit(limit).all()
    return {
        "movements": [
            {
                "id": sm.id,
                "facility_id": fac.id,
                "facility_name": fac.name,
                "medicine_name": med.name,
                "movement_type": sm.movement_type,
                "quantity_delta": sm.quantity_delta,
                "reference_id": sm.reference_id,
                "notes": sm.notes,
                "created_at": sm.created_at.isoformat(),
            }
            for sm, fac, med in rows
        ]
    }
