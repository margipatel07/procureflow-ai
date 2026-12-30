
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.core.config import settings


# Password hashing
password_hasher = PasswordHash.recommended()


# JWT configuration
JWT_SECRET_KEY: str = settings.secret_key
JWT_ALGORITHM: str = settings.algorithm
ACCESS_TOKEN_EXPIRE_MINUTES: int = settings.access_token_expire_minutes

# These claims are controlled exclusively by this module.
RESERVED_TOKEN_CLAIMS = frozenset({"sub", "iat", "exp"})


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password before storing it."""
    if not plain_password:
        raise ValueError("Password cannot be empty.")

    return password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against its stored hash."""
    if not plain_password or not hashed_password:
        return False

    return password_hasher.verify(plain_password, hashed_password)


def create_access_token(
    subject: str | int,
    extra_claims: dict[str, Any] | None = None,
    expires_minutes: int | None = None,
) -> str:
    """Create a signed JWT access token."""

    subject_value = str(subject).strip()

    if not subject_value:
        raise ValueError("Token subject cannot be empty.")

    expiry_minutes = (
        expires_minutes
        if expires_minutes is not None
        else ACCESS_TOKEN_EXPIRE_MINUTES
    )

    if expiry_minutes <= 0:
        raise ValueError("Token expiry must be greater than zero.")

    additional_claims = extra_claims or {}

    if not isinstance(additional_claims, dict):
        raise TypeError("Extra claims must be a dictionary.")

    conflicting_claims = RESERVED_TOKEN_CLAIMS.intersection(
        additional_claims
    )

    if conflicting_claims:
        raise ValueError(
            "Extra claims cannot override reserved JWT claims: "
            + ", ".join(sorted(conflicting_claims))
        )

    now = datetime.now(timezone.utc)

    payload: dict[str, Any] = {
        "sub": subject_value,
        "iat": now,
        "exp": now + timedelta(minutes=expiry_minutes),
        **additional_claims,
    }

    return jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a signed JWT access token."""

    if not token or not token.strip():
        raise jwt.InvalidTokenError("Token cannot be empty.")

    payload = jwt.decode(
        token,
        JWT_SECRET_KEY,
        algorithms=[JWT_ALGORITHM],
        options={
            "require": ["sub", "iat", "exp"],
        },
    )

    if not isinstance(payload.get("sub"), str) or not payload["sub"].strip():
        raise jwt.InvalidTokenError("Token contains an invalid subject.")

    return payload
