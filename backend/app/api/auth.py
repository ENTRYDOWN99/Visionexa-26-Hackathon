"""Server-stage Argon2id password hashing, JWT access/refresh tokens, and default-deny RBAC."""

from __future__ import annotations

import secrets
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import VALID_USER_ROLES, User, utc_now_iso

_hasher = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)
_ALGORITHM = "HS256"


@dataclass(frozen=True)
class AuthPrincipal:
    """Verified identity extracted from a JWT access token."""

    sub: str
    role: str
    email: str | None = None


class ApiRateLimiter:
    """Per-IP sliding 60-second request rate limiter."""

    def __init__(self, window_s: float = 60.0) -> None:
        self._window = window_s
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, client_ip: str, limit: int) -> bool:
        now = time.monotonic()
        cutoff = now - self._window
        key = client_ip or "unknown"
        with self._lock:
            dq = self._buckets.setdefault(key, deque())
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= limit:
                return False
            dq.append(now)
            return True


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False


def create_user(
    *,
    email: str,
    password: str,
    role: str,
    session: Session,
) -> User:
    """Create a user row with an Argon2id hash and validated role."""
    if role not in VALID_USER_ROLES:
        raise ValueError(f"Invalid role {role!r}. Allowed: {VALID_USER_ROLES}.")
    norm_email = email.strip().lower()
    user = User(
        user_id=uuid.uuid4().hex[:16],
        email=norm_email,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
        created_at=utc_now_iso(),
    )
    session.add(user)
    session.commit()
    return user


def authenticate_user(email: str, password: str, *, session: Session) -> User | None:
    """Look up active user by email and verify Argon2id password hash."""
    norm_email = email.strip().lower()
    user = session.execute(
        select(User).where(User.email == norm_email, User.is_active.is_(True))
    ).scalars().first()
    if user is None:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def resolve_jwt_secret(settings: Settings) -> str:
    """Return configured JWT_SECRET or generate a process-local random secret (never hard-coded)."""
    if settings.jwt_secret and settings.jwt_secret.strip():
        return settings.jwt_secret.strip()
    # Safe ephemeral fallback for local dev/testing; tokens invalidate on restart.
    return secrets.token_urlsafe(32)


def create_token(
    *,
    subject: str,
    role: str,
    token_type: str,
    secret: str,
    expires_delta: timedelta,
    email: str | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "role": role,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    if email:
        payload["email"] = email
    return jwt.encode(payload, secret, algorithm=_ALGORITHM)


def decode_token(token: str, *, secret: str, expected_type: str) -> AuthPrincipal:
    try:
        payload = jwt.decode(token, secret, algorithms=[_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired.",
        ) from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc

    if payload.get("type") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Expected {expected_type} token.",
        )
    sub = payload.get("sub")
    role = payload.get("role")
    if not sub or role not in VALID_USER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing valid subject or role.",
        )
    return AuthPrincipal(sub=str(sub), role=str(role), email=payload.get("email"))


def get_current_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AuthPrincipal:
    """Default-deny authentication dependency requiring a valid Bearer access token."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    secret: str = request.app.state.jwt_secret
    return decode_token(credentials.credentials, secret=secret, expected_type="access")


def get_optional_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AuthPrincipal | None:
    """Optional identity for anonymous-friendly endpoints (e.g., ticket creation)."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    secret: str = request.app.state.jwt_secret
    return decode_token(credentials.credentials, secret=secret, expected_type="access")


def require_roles(*allowed_roles: str) -> Callable[..., AuthPrincipal]:
    """Return a default-deny RBAC dependency enforcing ``principal.role in allowed_roles``."""
    allowed = frozenset(allowed_roles)

    def _checker(principal: AuthPrincipal = Depends(get_current_principal)) -> AuthPrincipal:
        if principal.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this route.",
            )
        return principal

    return _checker
