
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


# Catalogue Item Schemas


class CatalogueItemCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    sku: str | None = Field(default=None, max_length=100)
    description: str | None = None
    item_type: Literal["product", "service"]
    category: str | None = Field(default=None, max_length=100)
    unit_of_measure: str = Field(default="unit", min_length=1, max_length=30)
    tax_rate: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
    )


class CatalogueItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    sku: str | None = Field(default=None, max_length=100)
    description: str | None = None
    item_type: Literal["product", "service"] | None = None
    category: str | None = Field(default=None, max_length=100)
    unit_of_measure: str | None = Field(default=None, min_length=1, max_length=30)
    tax_rate: Decimal | None = Field(
        default=None,
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
    )
    is_active: bool | None = None

    @model_validator(mode="after")
    def reject_null_for_required_fields(self):
        required_fields = {
            "name",
            "item_type",
            "unit_of_measure",
            "tax_rate",
            "is_active",
        }

        for field in required_fields:
            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(f"{field} cannot be null.")

        return self


class CatalogueItemResponse(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    sku: str | None
    description: str | None
    item_type: str
    category: str | None
    unit_of_measure: str
    tax_rate: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# Vendor Catalogue Offering Schemas


class VendorCatalogueItemCreate(BaseModel):
    vendor_id: UUID
    supplier_sku: str | None = Field(default=None, max_length=100)
    unit_price: Decimal = Field(
        ge=0,
        max_digits=14,
        decimal_places=2,
    )
    currency_code: str = Field(
        default="INR",
        min_length=3,
        max_length=3,
        pattern=r"^[A-Z]{3}$",
    )
    minimum_order_quantity: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=14,
        decimal_places=3,
    )
    lead_time_days: int | None = Field(default=None, ge=0)
    is_preferred: bool = False


class VendorCatalogueItemUpdate(BaseModel):
    supplier_sku: str | None = Field(default=None, max_length=100)
    unit_price: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=2,
    )
    currency_code: str | None = Field(
        default=None,
        min_length=3,
        max_length=3,
        pattern=r"^[A-Z]{3}$",
    )
    minimum_order_quantity: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=14,
        decimal_places=3,
    )
    lead_time_days: int | None = Field(default=None, ge=0)
    is_preferred: bool | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def reject_null_for_required_fields(self):
        required_fields = {
            "unit_price",
            "currency_code",
            "is_preferred",
            "is_active",
        }

        for field in required_fields:
            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(f"{field} cannot be null.")

        return self


class VendorCatalogueItemResponse(BaseModel):
    id: UUID
    organization_id: UUID
    vendor_id: UUID
    catalogue_item_id: UUID
    supplier_sku: str | None
    unit_price: Decimal
    currency_code: str
    minimum_order_quantity: Decimal | None
    lead_time_days: int | None
    is_preferred: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
