from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import create_access_token, verify_password
from app.models.organization import Organization
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    organization_slug: str = Field(min_length=1, max_length=150)

    @field_validator("organization_slug")
    @classmethod
    def normalize_organization_slug(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Organization slug cannot be empty.")
        return value


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = (
        db.query(User)
        .join(Organization, User.organization_id == Organization.id)
        .filter(
            User.email == payload.email,
            Organization.slug == payload.organization_slug,
            Organization.is_active.is_(True),
        )
        .first()
    )

    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )

    token = create_access_token(
        subject=str(user.id),
        extra_claims={
            "org_id": str(user.organization_id),
            "role": user.role,
        },
    )

    return TokenResponse(access_token=token)
