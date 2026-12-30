
from collections.abc import Callable
from typing import Any
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWTError
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import decode_access_token as _decode_access_token
from app.models.user import User


bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode a JWT and require a valid subject."""
    try:
        payload = _decode_access_token(token)
    except PyJWTError as exc:
        raise _unauthorized(
            "Invalid or expired authentication token"
        ) from exc

    subject = payload.get("sub")

    if not isinstance(subject, str) or not subject.strip():
        raise _unauthorized("Token missing or invalid subject")

    return payload


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate the user and enforce organization membership."""

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Missing bearer token")

    payload = decode_access_token(credentials.credentials)

    try:
        user_id = UUID(payload["sub"])
    except (ValueError, TypeError, AttributeError) as exc:
        raise _unauthorized("Invalid user identifier in token") from exc

    token_org_id = payload.get("org_id")

    if not isinstance(token_org_id, str) or not token_org_id.strip():
        raise _unauthorized("Token missing organization identifier")

    try:
        organization_id = UUID(token_org_id)
    except (ValueError, TypeError, AttributeError) as exc:
        raise _unauthorized("Invalid organization identifier in token") from exc

    user = db.query(User).filter(User.id == user_id).first()

    if user is None:
        raise _unauthorized("User not found")

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )

    if user.organization_id != organization_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization mismatch",
        )

    return user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    """Create a dependency that checks the authenticated user's database role."""

    if not allowed_roles or any(
        not isinstance(role, str) or not role.strip()
        for role in allowed_roles
    ):
        raise ValueError("At least one valid role must be provided.")

    normalized_roles = {role.strip().lower() for role in allowed_roles}

    def _checker(
        current_user: User = Depends(get_current_user),
    ) -> User:
        user_role = (current_user.role or "").strip().lower()

        if user_role not in normalized_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )

        return current_user

    return _checker
