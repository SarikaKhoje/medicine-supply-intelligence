from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
import jwt
from sqlalchemy.orm import Session, joinedload

from app.api.deps import bearer_scheme, get_current_user
from app.core.config import Settings, get_settings
from app.core.logging_config import logger
from app.core.rate_limit import get_client_ip, rate_limiter
from app.core.security import create_access_token, decode_access_token, hash_password, token_revocation_store, verify_password
from app.db.session import get_db
from app.models.domain import Facility, RevokedToken, Role, User
from app.schemas.schemas import LoginRequest, RegisterRequest, TokenResponse, UserProfile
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


def _issue_session_response(user: User, response: Response, settings: Settings) -> TokenResponse:
    """Create a JWT, attach HttpOnly session cookie, and build the TokenResponse payload."""
    token = create_access_token(
        subject=user.email,
        role=user.role.name if user.role else "Authorized Staff",
        facility_id=user.facility_id,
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


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Authenticate credentials with Argon2id, issue JWT cookie + token, and audit the attempt."""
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

    log_audit_event(
        db,
        action="AUTH_LOGIN_SUCCESS",
        resource_type="user",
        resource_id=str(user.id),
        user=user,
        facility_id=user.facility_id,
        ip_address=ip,
    )
    return _issue_session_response(user, response, settings)


@router.get("/registration-options")
def get_registration_options(db: Session = Depends(get_db)):
    """Public list of active hospital facilities for account registration selection."""
    facilities = (
        db.query(Facility.id, Facility.code, Facility.name, Facility.city)
        .filter(Facility.is_active == True)
        .order_by(Facility.id.asc())
        .all()
    )
    return {
        "facilities": [
            {"id": fid, "code": code, "name": name, "city": city}
            for fid, code, name, city in facilities
        ]
    }


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Register a new facility staff account into the database (strictly scoped, least-privilege default role)."""
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(f"auth:{ip}", limit=settings.AUTH_RATE_LIMIT_PER_MINUTE, window_seconds=60)

    normalized_email = payload.email.lower().strip()
    if db.query(User.id).filter(User.email == normalized_email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    fac = db.query(Facility).filter(Facility.id == payload.facility_id, Facility.is_active == True).first()
    if not fac:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected facility not found.")

    staff_role = db.query(Role).filter(Role.name == "Authorized Staff").first()
    if not staff_role:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Default staff role not initialized.")

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role_id=staff_role.id,
        facility_id=fac.id,
        is_active=True,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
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
        action="AUTH_USER_REGISTERED",
        resource_type="user",
        resource_id=str(user.id),
        user=user,
        facility_id=user.facility_id,
        ip_address=ip,
        details={"role": "Authorized Staff", "facility_id": fac.id},
    )
    return _issue_session_response(user, response, settings)


@router.get("/me", response_model=UserProfile)
def get_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile, role, and permission flags."""
    return _to_user_profile(current_user)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Revoke the current JWT both in-memory and in persistent storage, clearing cookies."""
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
        except (jwt.PyJWTError, ValueError) as exc:
            logger.warning("Skipping token revocation during logout: %s", exc)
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
