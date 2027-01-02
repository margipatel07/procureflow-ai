from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class FinanceDecisionInput(BaseModel):
    remarks: str | None = Field(default=None, max_length=2000)


class FinanceApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    invoice_id: UUID
    status: str
    payment_status: str
    decided_by_id: UUID
    remarks: str | None
    decided_at: datetime
    created_at: datetime


class FinanceApprovalDecisionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    finance_approval_id: UUID
    reviewer_id: UUID
    action: str
    remarks: str | None
    decided_at: datetime


class FinanceApprovalQueueItem(BaseModel):
    invoice_id: UUID
    vendor_id: UUID
    purchase_order_id: UUID
    invoice_number: str | None
    invoice_date: date | None
    currency_code: str | None
    total_amount: Decimal | None
    original_filename: str
    vendor_name: str
    match_status: str
    matched_amount: Decimal
    variance_amount: Decimal


class FinanceApprovalQueueResponse(BaseModel):
    items: list[FinanceApprovalQueueItem]
    total: int


class FinanceApprovalDecisionResult(BaseModel):
    approval: FinanceApprovalResponse
    decision: FinanceApprovalDecisionResponse


class FinanceApprovalHistoryResponse(BaseModel):
    approval: FinanceApprovalResponse
    decisions: list[FinanceApprovalDecisionResponse]
