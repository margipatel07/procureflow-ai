from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class ComparisonQuotationLineResponse(BaseModel):
    quotation_id: UUID
    vendor_id: UUID
    vendor_name: str
    quoted_quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    line_subtotal: Decimal
    tax_amount: Decimal
    line_total: Decimal
    is_lowest_unit_price: bool
    is_lowest_line_total: bool


class ComparisonItemResponse(BaseModel):
    rfq_item_id: UUID
    line_number: int
    item_name: str
    category: str | None
    description: str | None
    specifications: str | None
    quantity: Decimal
    unit_of_measure: str
    quotations: list[ComparisonQuotationLineResponse]


class ComparisonQuotationResponse(BaseModel):
    quotation_id: UUID
    vendor_id: UUID
    vendor_name: str
    quotation_number: str
    currency_code: str
    quotation_date: date
    valid_until: date | None
    delivery_lead_time_days: int | None
    payment_terms: str | None
    delivery_terms: str | None
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    submitted_at: datetime | None
    is_lowest_total: bool


class QuotationComparisonResponse(BaseModel):
    rfq_id: UUID
    rfq_number: str
    rfq_title: str
    currency_code: str
    quotation_count: int
    lowest_total_quotation_id: UUID | None
    quotations: list[ComparisonQuotationResponse]
    items: list[ComparisonItemResponse]
