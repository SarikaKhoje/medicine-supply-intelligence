from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission, resolve_facility_scope
from app.core.rate_limit import get_client_ip
from app.db.session import get_db
from app.ml.pipeline import compute_live_predictions, invalidate_prediction_cache
from app.models.domain import Facility, Inventory, Medicine, MedicineBatch, User
from app.schemas.schemas import FacilityCreate, FacilityUpdate
from app.services.audit import log_audit_event

router = APIRouter(prefix="/api/facilities", tags=["Facilities"])


@router.get("")
def list_facilities(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List authorized facilities with total stock, batch count, and live risk summaries."""
    perms = current_user.role.permissions_json if current_user.role else {}
    q = db.query(Facility)
    if not perms.get("cross_facility", False):
        q = q.filter(Facility.id == current_user.facility_id)
    facilities = q.order_by(Facility.id.asc()).all()

    today = date.today()
    stock_agg = (
        db.query(
            Inventory.facility_id,
            func.coalesce(func.sum(Inventory.quantity_on_hand), 0),
            func.count(Inventory.id),
        )
        .group_by(Inventory.facility_id)
        .all()
    )
    stock_map = {fid: (int(qty), int(cnt)) for fid, qty, cnt in stock_agg}

    live = compute_live_predictions(
        db,
        facility_id=None if perms.get("cross_facility", False) else current_user.facility_id,
    )
    risk_counts: dict[int, dict[str, int]] = {}
    for p in live["stockout_predictions"]:
        fid = p["facility_id"]
        bucket = risk_counts.setdefault(fid, {"Critical": 0, "High": 0, "Medium": 0, "Low": 0})
        bucket[p["risk_category"]] = bucket.get(p["risk_category"], 0) + 1

    items = []
    for f in facilities:
        total_units, batch_count = stock_map.get(f.id, (0, 0))
        rc = risk_counts.get(f.id, {"Critical": 0, "High": 0, "Medium": 0, "Low": 0})
        items.append(
            {
                "id": f.id,
                "code": f.code,
                "name": f.name,
                "facility_type": f.facility_type,
                "city": f.city,
                "state": f.state,
                "latitude": f.latitude,
                "longitude": f.longitude,
                "bed_capacity": f.bed_capacity,
                "storage_capacity_units": f.storage_capacity_units,
                "is_active": f.is_active,
                "total_stock_units": total_units,
                "active_batches": batch_count,
                "risk_summary": rc,
                "as_of": today.isoformat(),
            }
        )
    return {"facilities": items, "total": len(items)}


@router.get("/network-directory")
def list_network_directory(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Non-sensitive facility directory (names/cities/codes) for transfer routing display."""
    facilities = db.query(Facility).filter(Facility.is_active == True).order_by(Facility.id.asc()).all()
    return {
        "facilities": [
            {
                "id": f.id,
                "code": f.code,
                "name": f.name,
                "city": f.city,
                "facility_type": f.facility_type,
            }
            for f in facilities
        ]
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_facility(
    payload: FacilityCreate,
    request: Request,
    current_user: User = Depends(require_permission("manage_facilities")),
    db: Session = Depends(get_db),
):
    """Register a new healthcare facility (System Administrators only)."""
    perms = current_user.role.permissions_json if current_user.role else {}
    if not perms.get("cross_facility", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only System Administrators can register new network facilities.",
        )
    if db.query(Facility).filter(Facility.code == payload.code.strip()).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Facility code already exists.")

    fac = Facility(**payload.model_dump())
    db.add(fac)
    db.commit()
    db.refresh(fac)
    invalidate_prediction_cache()

    log_audit_event(
        db,
        action="FACILITY_CREATED",
        resource_type="facility",
        resource_id=str(fac.id),
        user=current_user,
        facility_id=fac.id,
        ip_address=get_client_ip(request),
        details={"code": fac.code, "name": fac.name},
    )
    return fac


@router.get("/{facility_id}")
def get_facility(
    facility_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return facility metadata, batch inventory, and live stockout risk profile."""
    scoped_id = resolve_facility_scope(facility_id, current_user)
    fac = db.query(Facility).filter(Facility.id == (scoped_id or facility_id)).first()
    if not fac:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found.")

    inv_rows = (
        db.query(Inventory, Medicine, MedicineBatch)
        .join(Medicine, Medicine.id == Inventory.medicine_id)
        .join(MedicineBatch, MedicineBatch.id == Inventory.batch_id)
        .filter(Inventory.facility_id == fac.id)
        .order_by(MedicineBatch.expiry_date.asc())
        .all()
    )

    live = compute_live_predictions(db, facility_id=fac.id)
    return {
        "facility": {
            "id": fac.id,
            "code": fac.code,
            "name": fac.name,
            "facility_type": fac.facility_type,
            "city": fac.city,
            "state": fac.state,
            "latitude": fac.latitude,
            "longitude": fac.longitude,
            "bed_capacity": fac.bed_capacity,
            "storage_capacity_units": fac.storage_capacity_units,
            "is_active": fac.is_active,
        },
        "inventory": [
            {
                "inventory_id": inv.id,
                "medicine_id": med.id,
                "medicine_name": med.name,
                "sku": med.sku,
                "category": med.category,
                "batch_number": batch.batch_number,
                "expiry_date": batch.expiry_date.isoformat(),
                "quantity_on_hand": inv.quantity_on_hand,
                "safety_stock": inv.safety_stock,
            }
            for inv, med, batch in inv_rows
        ],
        "stockout_risks": live["stockout_predictions"],
    }


@router.patch("/{facility_id}")
def update_facility(
    facility_id: int,
    payload: FacilityUpdate,
    request: Request,
    current_user: User = Depends(require_permission("manage_facilities")),
    db: Session = Depends(get_db),
):
    """Update editable facility metadata and log the change."""
    scoped_id = resolve_facility_scope(facility_id, current_user)
    fac = db.query(Facility).filter(Facility.id == (scoped_id or facility_id)).first()
    if not fac:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found.")

    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(fac, field, val)
    db.commit()
    db.refresh(fac)

    log_audit_event(
        db,
        action="FACILITY_UPDATED",
        resource_type="facility",
        resource_id=str(fac.id),
        user=current_user,
        facility_id=fac.id,
        ip_address=get_client_ip(request),
        details=payload.model_dump(exclude_unset=True),
    )
    return fac
