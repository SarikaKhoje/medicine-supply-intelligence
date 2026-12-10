from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.rate_limit import get_client_ip, rate_limiter
from app.core.security import decode_access_token, token_revocation_store
from app.db.session import get_db
from app.models.domain import RevokedToken, User

bearer_scheme = HTTPBearer(auto_error=False)


def enforce_rate_limit(request: Request) -> None:
    """Enforce per-IP sliding window rate limit across API requests."""
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(f"api:{ip}", limit=settings.RATE_LIMIT_REQUESTS_PER_MINUTE, window_seconds=60)


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate Bearer or HttpOnly cookie JWT and verify active, unrevoked user state."""
    raw_token: Optional[str] = None
    if credentials and credentials.scheme.lower() == "bearer":
        raw_token = credentials.credentials
    elif request.cookies.get("medisync_access_token"):
        raw_token = request.cookies.get("medisync_access_token")

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(raw_token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session token has expired. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    jti = str(payload.get("jti", ""))
    if token_revocation_store.is_revoked(jti) or (
        jti and db.query(RevokedToken.id).filter(RevokedToken.jti == jti).first() is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session token has been revoked. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_email = payload.get("sub")
    if not user_email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject.")

    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.facility))
        .filter(User.email == user_email, User.is_active == True)
        .first()
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account not found or inactive.")
    return user


def require_permission(permission_key: str):
    """Dependency factory enforcing RBAC role permission flags."""
    def _checker(user: User = Depends(get_current_user)) -> User:
        perms = user.role.permissions_json if user.role else {}
        if not perms.get(permission_key, False):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role.name if user.role else 'unknown'}' lacks permission: {permission_key}.",
            )
        return user

    return _checker


def resolve_facility_scope(
    requested_facility_id: Optional[int],
    user: User,
) -> Optional[int]:
    """
    Enforce facility-level isolation.
    System Administrators (cross_facility=True) can inspect all facilities or filter by one.
    Facility-scoped roles are strictly restricted to their assigned facility_id.
    """
    perms = user.role.permissions_json if user.role else {}
    if perms.get("cross_facility", False):
        return requested_facility_id

    if user.facility_id is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No facility assigned to account.")

    if requested_facility_id is not None and requested_facility_id != user.facility_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: cannot access restricted data of another healthcare facility.",
        )
    return user.facility_id
