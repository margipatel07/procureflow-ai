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


SupplierQuotationStatus = Literal[
    "draft",
    "submitted",
]


class SupplierQuotationItemCreate(BaseModel):
    rfq_item_id: UUID
    quoted_quantity: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=3,
    )
    unit_price: Decimal = Field(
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
    item_description: str | None = None


class SupplierQuotationCreate(BaseModel):
    rfq_vendor_id: UUID
    quotation_date: date
    valid_until: date | None = None
    delivery_lead_time_days: int | None = Field(
        default=None,
        ge=0,
    )
    payment_terms: str | None = None
    delivery_terms: str | None = None
    notes: str | None = None
    items: list[SupplierQuotationItemCreate] = Field(
        min_length=1,
    )

    @model_validator(mode="after")
    def validate_quotation(self):
        if (
            self.valid_until is not None
            and self.valid_until < self.quotation_date
        ):
            raise ValueError(
                "Quotation validity date cannot be before quotation date."
            )

        rfq_item_ids = [
            item.rfq_item_id
            for item in self.items
        ]

        if len(rfq_item_ids) != len(set(rfq_item_ids)):
            raise ValueError(
                "Duplicate RFQ items are not allowed in a quotation."
            )

        return self


class SupplierQuotationUpdate(BaseModel):
    quotation_date: date | None = None
    valid_until: date | None = None
    delivery_lead_time_days: int | None = Field(
        default=None,
        ge=0,
    )
    payment_terms: str | None = None
    delivery_terms: str | None = None
    notes: str | None = None
    items: list[SupplierQuotationItemCreate] | None = Field(
        default=None,
        min_length=1,
    )

    @model_validator(mode="after")
    def validate_quotation(self):
        if (
            self.quotation_date is not None
            and self.valid_until is not None
            and self.valid_until < self.quotation_date
        ):
            raise ValueError(
                "Quotation validity date cannot be before quotation date."
            )

        if self.items is not None:
            rfq_item_ids = [
                item.rfq_item_id
                for item in self.items
            ]

            if len(rfq_item_ids) != len(set(rfq_item_ids)):
                raise ValueError(
                    "Duplicate RFQ items are not allowed in a quotation."
                )

        return self


class SupplierQuotationItemResponse(BaseModel):
    id: UUID
    quotation_id: UUID
    rfq_item_id: UUID
    line_number: int
    item_description: str | None
    quoted_quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    line_subtotal: Decimal
    tax_amount: Decimal
    line_total: Decimal
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SupplierQuotationResponse(BaseModel):
    id: UUID
    organization_id: UUID
    rfq_id: UUID
    rfq_vendor_id: UUID
    vendor_id: UUID
    created_by_id: UUID
    quotation_number: str
    currency_code: str
    status: SupplierQuotationStatus
    quotation_date: date
    valid_until: date | None
    delivery_lead_time_days: int | None
    payment_terms: str | None
    delivery_terms: str | None
    notes: str | None
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SupplierQuotationDetailResponse(SupplierQuotationResponse):
    items: list[SupplierQuotationItemResponse] = Field(
        default_factory=list,
    )
