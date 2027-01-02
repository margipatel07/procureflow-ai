from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class GoodsReceiptItemCreate(BaseModel):
    purchase_order_item_id: UUID
    quantity_received: Decimal = Field(gt=0, max_digits=14, decimal_places=3)


class GoodsReceiptCreate(BaseModel):
    purchase_order_id: UUID
    received_date: date
    delivery_note_number: str | None = Field(default=None, max_length=100)
    notes: str | None = None
    items: list[GoodsReceiptItemCreate] = Field(min_length=1)


class GoodsReceiptItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    purchase_order_item_id: UUID
    quantity_received: Decimal


class GoodsReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    purchase_order_id: UUID
    received_by_id: UUID
    receipt_number: str
    received_date: date
    delivery_note_number: str | None
    notes: str | None
    created_at: datetime


class GoodsReceiptDetailResponse(GoodsReceiptResponse):
    items: list[GoodsReceiptItemResponse]


class GoodsReceiptProgressItem(BaseModel):
    purchase_order_item_id: UUID
    line_number: int
    item_description: str | None
    ordered_quantity: Decimal
    received_quantity: Decimal
    outstanding_quantity: Decimal
    status: str


class GoodsReceiptSummaryResponse(BaseModel):
    purchase_order_id: UUID
    po_number: str
    purchase_order_status: str
    overall_status: str
    items: list[GoodsReceiptProgressItem]
