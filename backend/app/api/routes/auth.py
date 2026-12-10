from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session, joinedload

from app.api.deps import bearer_scheme, get_current_user
from app.core.config import get_settings
from app.core.rate_limit import get_client_ip, rate_limiter
from app.core.security import create_access_token, decode_access_token, hash_password, token_revocation_store, verify_password
from app.db.session import get_db
from app.models.domain import RevokedToken, User
from app.schemas.schemas import LoginRequest, TokenResponse, UserProfile
from app.services.audit import log_audit_event

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
_DUMMY_ARGON2_HASH = hash_password("DummyTimingProtection#2026")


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
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(f"auth:{ip}", limit=settings.AUTH_RATE_LIMIT_PER_MINUTE, window_seconds=60)

    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.facility))
        .filter(User.email == payload.email.lower().strip())
        .first()
    )
    password_ok = verify_password(payload.password, user.hashed_password) if user else verify_password(payload.password, _DUMMY_ARGON2_HASH) and False
    if not user or not user.is_active or not password_ok:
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
    is_prod = settings.ENVIRONMENT.lower() == "production"
    response.set_cookie(
        key="medisync_access_token",
        value=token,
        httponly=True,
        samesite="none" if is_prod else "lax",
        secure=is_prod,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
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
    response: Response,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_token = credentials.credentials if credentials and credentials.credentials else request.cookies.get("medisync_access_token")
    if raw_token:
        try:
            payload = decode_access_token(raw_token)
            jti = str(payload.get("jti", ""))
            exp_ts = int(payload.get("exp", 0))
            token_revocation_store.revoke(jti, exp_ts)
            if jti and not db.query(RevokedToken.id).filter(RevokedToken.jti == jti).first():
                now_ts = int(datetime.now(timezone.utc).timestamp())
                db.query(RevokedToken).filter(RevokedToken.expires_at <= now_ts).delete(synchronize_session=False)
                db.add(RevokedToken(jti=jti, expires_at=exp_ts))
                db.commit()
        except Exception:
            pass
    response.delete_cookie(key="medisync_access_token", path="/")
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
