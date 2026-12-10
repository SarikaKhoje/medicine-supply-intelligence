from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session, joinedload

from app.api.deps import bearer_scheme, get_current_user
from app.core.config import get_settings
from app.core.rate_limit import get_client_ip, rate_limiter
from app.core.security import create_access_token, decode_access_token, token_revocation_store, verify_password
from app.db.session import get_db
from app.models.domain import User
from app.schemas.schemas import LoginRequest, TokenResponse, UserProfile
from app.services.audit import log_audit_event

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _to_user_profile(user: User) -> UserProfile:
    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name if user.role else "Authorized Staff",
        facility_id=user.facility_id,
        facility_name=user.facility.name if user.facility else None,
        permissions=user.role.permissions_json if user.role else {},
        is_active=user.is_active,
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(f"auth:{ip}", limit=settings.AUTH_RATE_LIMIT_PER_MINUTE, window_seconds=60)

    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.facility))
        .filter(User.email == payload.email.lower().strip())
        .first()
    )
    if not user or not user.is_active or not verify_password(payload.password, user.hashed_password):
        log_audit_event(
            db,
            action="AUTH_LOGIN_FAILED",
            resource_type="user",
            resource_id=payload.email,
            ip_address=ip,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    token = create_access_token(
        subject=user.email,
        role=user.role.name if user.role else "Authorized Staff",
        facility_id=user.facility_id,
    )
    log_audit_event(
        db,
        action="AUTH_LOGIN_SUCCESS",
        resource_type="user",
        resource_id=str(user.id),
        user=user,
        facility_id=user.facility_id,
        ip_address=ip,
    )
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_to_user_profile(user),
    )


@router.get("/me", response_model=UserProfile)
def get_me(current_user: User = Depends(get_current_user)):
    return _to_user_profile(current_user)


@router.post("/logout")
def logout(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if credentials and credentials.credentials:
        try:
            payload = decode_access_token(credentials.credentials)
            token_revocation_store.revoke(str(payload.get("jti", "")), int(payload.get("exp", 0)))
        except Exception:
            pass
    log_audit_event(
        db,
        action="AUTH_LOGOUT",
        resource_type="user",
        resource_id=str(current_user.id),
        user=current_user,
        facility_id=current_user.facility_id,
        ip_address=get_client_ip(request),
    )
    return {"message": "Logged out successfully."}
