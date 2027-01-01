from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


# Requisition Schemas


class RequisitionCreate(BaseModel):
    department_id: UUID | None = None
    title: str = Field(min_length=2, max_length=200)
    description: str | None = None
    justification: str | None = None
    needed_by: date | None = None
    currency_code: str = Field(
        default="INR",
        min_length=3,
        max_length=3,
        pattern=r"^[A-Z]{3}$",
    )


class RequisitionUpdate(BaseModel):
    department_id: UUID | None = None
    title: str | None = Field(
        default=None,
        min_length=2,
        max_length=200,
    )
    description: str | None = None
    justification: str | None = None
    needed_by: date | None = None
    currency_code: str | None = Field(
        default=None,
        min_length=3,
        max_length=3,
        pattern=r"^[A-Z]{3}$",
    )

    @model_validator(mode="after")
    def reject_null_for_required_fields(self):
        required_fields = {
            "title",
            "currency_code",
        }

        for field in required_fields:
            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(f"{field} cannot be null.")

        return self


class RequisitionResponse(BaseModel):
    id: UUID
    organization_id: UUID
    requester_id: UUID
    department_id: UUID | None
    requisition_number: str
    title: str
    description: str | None
    justification: str | None
    status: Literal[
        "draft",
        "submitted",
        "approved",
        "rejected",
        "cancelled",
    ]
    needed_by: date | None
    currency_code: str
    estimated_total: Decimal
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# Requisition Item Schemas


class RequisitionItemCreate(BaseModel):
    catalogue_item_id: UUID | None = None
    item_name: str = Field(min_length=2, max_length=200)
    description: str | None = None
    category: str | None = Field(
        default=None,
        max_length=100,
    )
    quantity: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=3,
    )
    unit_of_measure: str = Field(
        default="unit",
        min_length=1,
        max_length=30,
    )
    estimated_unit_price: Decimal = Field(
        ge=0,
        max_digits=14,
        decimal_places=2,
    )
    tax_rate: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
    )
    notes: str | None = None


class RequisitionItemUpdate(BaseModel):
    catalogue_item_id: UUID | None = None
    item_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=200,
    )
    description: str | None = None
    category: str | None = Field(
        default=None,
        max_length=100,
    )
    quantity: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=14,
        decimal_places=3,
    )
    unit_of_measure: str | None = Field(
        default=None,
        min_length=1,
        max_length=30,
    )
    estimated_unit_price: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=2,
    )
    tax_rate: Decimal | None = Field(
        default=None,
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
    )
    notes: str | None = None

    @model_validator(mode="after")
    def reject_null_for_required_fields(self):
        required_fields = {
            "item_name",
            "quantity",
            "unit_of_measure",
            "estimated_unit_price",
            "tax_rate",
        }

        for field in required_fields:
            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(f"{field} cannot be null.")

        return self


class RequisitionItemResponse(BaseModel):
    id: UUID
    requisition_id: UUID
    catalogue_item_id: UUID | None
    line_number: int
    item_name: str
    description: str | None
    category: str | None
    quantity: Decimal
    unit_of_measure: str
    estimated_unit_price: Decimal
    tax_rate: Decimal
    notes: str | None

    model_config = ConfigDict(from_attributes=True)


class RequisitionDetailResponse(RequisitionResponse):
    items: list[RequisitionItemResponse] = Field(default_factory=list)