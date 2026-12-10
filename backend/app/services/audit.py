from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.domain import AuditLog, User


def log_audit_event(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    user: Optional[User] = None,
    facility_id: Optional[int] = None,
    ip_address: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    """Persist an immutable compliance audit log entry."""
    entry = AuditLog(
        user_id=user.id if user else None,
        user_email=user.email if user else None,
        role_name=user.role.name if user and user.role else None,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        facility_id=facility_id,
        ip_address=ip_address,
        details_json=details or {},
    )
    db.add(entry)
    db.commit()
