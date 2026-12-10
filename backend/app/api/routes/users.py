from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_permission
from app.core.rate_limit import get_client_ip
from app.core.security import hash_password
from app.db.session import get_db
from app.models.domain import Facility, Role, User
from app.schemas.schemas import AdminUserCreate, AdminUserUpdate
from app.services.audit import log_audit_event

router = APIRouter(prefix="/api/users", tags=["User Management"])


def _serialize_user(u: User) -> dict:
    return {
        "id": u.id,
        "email": u.email,
        "full_name": u.full_name,
        "role": u.role.name if u.role else "Authorized Staff",
        "facility_id": u.facility_id,
        "facility_name": u.facility.name if u.facility else None,
        "is_active": u.is_active,
        "created_at": u.created_at.isoformat(),
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
    }


@router.get("")
def list_users(
    current_user: User = Depends(require_permission("cross_facility")),
    db: Session = Depends(get_db),
):
    """List all user accounts with assigned roles and facility scopes."""
    users = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.facility))
        .order_by(User.id.asc())
        .all()
    )
    return {"users": [_serialize_user(u) for u in users], "total": len(users)}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminUserCreate,
    request: Request,
    current_user: User = Depends(require_permission("cross_facility")),
    db: Session = Depends(get_db),
):
    """Provision a new role-scoped user account and record an audit log entry."""
    normalized_email = payload.email.lower().strip()
    if db.query(User.id).filter(User.email == normalized_email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered.")

    role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not role:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role specified.")

    if payload.role_name != "System Administrator":
        if payload.facility_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Facility assignment is required for this role.")
        fac = db.query(Facility).filter(Facility.id == payload.facility_id).first()
        if not fac:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assigned facility not found.")
    fac_id = None if payload.role_name == "System Administrator" else payload.facility_id

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role_id=role.id,
        facility_id=fac_id,
        is_active=True,
    )
    db.add(user)
    db.commit()

    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.facility))
        .filter(User.id == user.id)
        .first()
    )
    log_audit_event(
        db,
        action="ADMIN_USER_CREATED",
        resource_type="user",
        resource_id=str(user.id),
        user=current_user,
        facility_id=user.facility_id,
        ip_address=get_client_ip(request),
        details={"email": user.email, "role": payload.role_name},
    )
    return _serialize_user(user)


@router.patch("/{user_id}")
def update_user(
    user_id: int,
    payload: AdminUserUpdate,
    request: Request,
    current_user: User = Depends(require_permission("cross_facility")),
    db: Session = Depends(get_db),
):
    """Update a user's active status, role assignment, or facility scope."""
    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.facility))
        .filter(User.id == user_id)
        .first()
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if user.id == current_user.id and payload.is_active is False:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate your own admin account.")

    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.role_name is not None:
        role = db.query(Role).filter(Role.name == payload.role_name).first()
        if role:
            user.role_id = role.id
    if payload.facility_id is not None:
        fac = db.query(Facility).filter(Facility.id == payload.facility_id).first()
        if not fac:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found.")
        user.facility_id = fac.id

    db.commit()
    db.refresh(user)
    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.facility))
        .filter(User.id == user.id)
        .first()
    )
    log_audit_event(
        db,
        action="ADMIN_USER_UPDATED",
        resource_type="user",
        resource_id=str(user.id),
        user=current_user,
        facility_id=user.facility_id,
        ip_address=get_client_ip(request),
        details=payload.model_dump(exclude_unset=True),
    )
    return _serialize_user(user)
