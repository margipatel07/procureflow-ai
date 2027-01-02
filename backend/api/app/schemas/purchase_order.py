from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


PurchaseOrderStatus = Literal["draft", "issued", "cancelled"]


class PurchaseOrderCreate(BaseModel):
    quotation_id: UUID
    order_date: date
    expected_delivery_date: date | None = None
    payment_terms: str | None = None
    delivery_terms: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def validate_delivery_date(self):
        if (
            self.expected_delivery_date is not None
            and self.expected_delivery_date < self.order_date
        ):
            raise ValueError(
                "Expected delivery date cannot be before order date."
            )
        return self


class PurchaseOrderStatusUpdate(BaseModel):
    status: Literal["issued", "cancelled"]


class PurchaseOrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    rfq_item_id: UUID
    line_number: int
    item_description: str | None
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    line_subtotal: Decimal
    tax_amount: Decimal
    line_total: Decimal


class PurchaseOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    requisition_id: UUID
    rfq_id: UUID
    quotation_id: UUID
    vendor_id: UUID
    created_by_id: UUID
    po_number: str
    currency_code: str
    status: PurchaseOrderStatus
    order_date: date
    expected_delivery_date: date | None
    payment_terms: str | None
    delivery_terms: str | None
    notes: str | None
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    issued_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PurchaseOrderDetailResponse(PurchaseOrderResponse):
    items: list[PurchaseOrderItemResponse]
