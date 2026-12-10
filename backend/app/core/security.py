from datetime import datetime, timedelta, timezone
import threading
from typing import Any, Dict, Optional
import uuid

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHash, VerificationError

from app.core.config import get_settings

_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=2,
)


def hash_password(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return _password_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, InvalidHash, VerificationError):
        return False


def create_access_token(
    subject: str,
    role: str,
    facility_id: Optional[int] = None,
    expires_delta: Optional[timedelta] = None,
) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: Dict[str, Any] = {
        "sub": subject,
        "role": role,
        "facility_id": facility_id,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    return jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )


class TokenRevocationStore:
    """Thread-safe in-memory JWT revocation list keyed by jti until token expiry."""

    def __init__(self) -> None:
        self._revoked: Dict[str, int] = {}
        self._lock = threading.Lock()

    def revoke(self, jti: str, exp_ts: int) -> None:
        if not jti:
            return
        now_ts = int(datetime.now(timezone.utc).timestamp())
        with self._lock:
            self._prune_locked(now_ts)
            self._revoked[jti] = exp_ts

    def is_revoked(self, jti: str) -> bool:
        if not jti:
            return False
        now_ts = int(datetime.now(timezone.utc).timestamp())
        with self._lock:
            self._prune_locked(now_ts)
            return jti in self._revoked

    def _prune_locked(self, now_ts: int) -> None:
        expired = [k for k, exp in self._revoked.items() if exp <= now_ts]
        for k in expired:
            del self._revoked[k]

    def reset(self) -> None:
        with self._lock:
            self._revoked.clear()


token_revocation_store = TokenRevocationStore()
