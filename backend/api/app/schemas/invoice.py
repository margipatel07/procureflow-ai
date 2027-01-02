
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class InvoiceItemInput(BaseModel):
    purchase_order_item_id: UUID
    item_description: str | None = Field(default=None, max_length=2000)
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit_price: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    tax_rate: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)


class InvoiceItemsReplace(BaseModel):
    items: list[InvoiceItemInput] = Field(min_length=1, max_length=500)


class InvoiceItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    invoice_id: UUID
    purchase_order_item_id: UUID
    item_description: str | None
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    line_subtotal: Decimal
    tax_amount: Decimal
    line_total: Decimal
    verified: bool
    created_at: datetime
    updated_at: datetime


class InvoiceItemsResponse(BaseModel):
    invoice_id: UUID
    items: list[InvoiceItemResponse]
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal


class InvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    vendor_id: UUID
    purchase_order_id: UUID | None
    uploaded_by_id: UUID

    invoice_number: str | None
    invoice_date: date | None
    due_date: date | None
    currency_code: str | None

    subtotal: Decimal | None
    tax_amount: Decimal | None
    total_amount: Decimal | None

    original_filename: str
    content_type: str
    file_size_bytes: int
    sha256_hash: str

    ocr_status: str
    ocr_text: str | None
    ocr_data: dict[str, Any] | None
    ocr_error: str | None

    created_at: datetime
    updated_at: datetime


class InvoiceListResponse(BaseModel):
    items: list[InvoiceResponse]
    total: int
    skip: int
    limit: int
