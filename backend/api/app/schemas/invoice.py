from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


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
