
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


# RFQ Schemas

RFQStatus = Literal[
    "draft",
    "published",
    "closed",
    "cancelled",
]

RFQVendorStatus = Literal[
    "pending",
    "invited",
    "viewed",
    "responded",
    "declined",
    "withdrawn",
]


class RFQCreate(BaseModel):
    requisition_id: UUID
    title: str = Field(min_length=2, max_length=200)
    description: str | None = None
    response_deadline: datetime
    vendor_ids: list[UUID] = Field(min_length=1)


class RFQUpdate(BaseModel):
    title: str | None = Field(
        default=None,
        min_length=2,
        max_length=200,
    )
    description: str | None = None
    response_deadline: datetime | None = None

    @model_validator(mode="after")
    def reject_null_for_required_fields(self):
        required_fields = {
            "title",
            "response_deadline",
        }

        for field in required_fields:
            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(f"{field} cannot be null.")

        return self


class RFQResponse(BaseModel):
    id: UUID
    organization_id: UUID
    requisition_id: UUID
    created_by_id: UUID
    rfq_number: str
    title: str
    description: str | None
    currency_code: str
    status: RFQStatus
    response_deadline: datetime
    published_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# RFQ Item Schemas


class RFQItemCreate(BaseModel):
    source_requisition_item_id: UUID | None = None
    item_name: str = Field(min_length=2, max_length=200)
    category: str | None = Field(
        default=None,
        max_length=100,
    )
    description: str | None = None
    specifications: str | None = None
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


class RFQItemResponse(BaseModel):
    id: UUID
    rfq_id: UUID
    source_requisition_item_id: UUID | None
    line_number: int
    item_name: str
    category: str | None
    description: str | None
    specifications: str | None
    quantity: Decimal
    unit_of_measure: str
    estimated_unit_price: Decimal
    tax_rate: Decimal
    notes: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# RFQ Vendor Invitation Schemas


class RFQVendorCreate(BaseModel):
    vendor_ids: list[UUID] = Field(min_length=1)


class RFQVendorStatusUpdate(BaseModel):
    status: Literal[
        "viewed",
        "declined",
    ]
    decline_reason: str | None = Field(
        default=None,
        max_length=1000,
    )

    @model_validator(mode="after")
    def validate_decline_reason(self):
        if self.status == "declined":
            if not self.decline_reason or not self.decline_reason.strip():
                raise ValueError(
                    "A decline reason is required when declining an RFQ."
                )

        if self.status == "viewed" and self.decline_reason is not None:
            raise ValueError(
                "A decline reason is only allowed when declining an RFQ."
            )

        return self


class RFQVendorResponse(BaseModel):
    id: UUID
    rfq_id: UUID
    vendor_id: UUID
    status: RFQVendorStatus
    invited_at: datetime | None
    viewed_at: datetime | None
    responded_at: datetime | None
    decline_reason: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# RFQ Detail Schema


class RFQDetailResponse(RFQResponse):
    items: list[RFQItemResponse] = Field(default_factory=list)
    invited_vendors: list[RFQVendorResponse] = Field(
        default_factory=list,
    )
