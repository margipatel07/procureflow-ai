
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class VendorCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    contact_email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=30)
    gst_or_tax_id: str | None = Field(default=None, max_length=64)


class VendorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    contact_email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=30)
    gst_or_tax_id: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None


class VendorResponse(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    contact_email: str | None
    phone: str | None
    gst_or_tax_id: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
