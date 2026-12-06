"""Authentication, Argon2id password hashing, JWT tokens, and RBAC helpers."""

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import get_settings

_password_hash = PasswordHash((Argon2Hasher(),))


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    return _password_hash.verify(plain_password, hashed_password)


def create_token(
    subject: str,
    token_type: str,
    expires_delta: timedelta,
    roles: list[str] | None = None,
) -> str:
    """Create a signed JWT token with explicit expiration and token type."""
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "roles": roles or [],
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(subject: str, roles: list[str]) -> str:
    """Create a short-lived JWT access token."""
    settings = get_settings()
    return create_token(
        subject=subject,
        token_type="access",  # noqa: S106
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
        roles=roles,
    )


def create_refresh_token(subject: str, roles: list[str]) -> str:
    """Create a longer-lived JWT refresh token."""
    settings = get_settings()
    return create_token(
        subject=subject,
        token_type="refresh",  # noqa: S106
        expires_delta=timedelta(days=settings.refresh_token_expire_days),
        roles=roles,
    )


def decode_token(token: str, expected_type: str = "access") -> dict[str, Any]:
    """Decode and validate a JWT token, enforcing expected token type."""
    settings = get_settings()
    payload: dict[str, Any] = jwt.decode(
        token,
        settings.secret_key,
        algorithms=[settings.jwt_algorithm],
    )
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError(f"Invalid token type: expected {expected_type}")
    return payload
