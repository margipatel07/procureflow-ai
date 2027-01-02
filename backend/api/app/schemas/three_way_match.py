from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ThreeWayMatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    invoice_id: UUID
    purchase_order_id: UUID
    matched_by_id: UUID

    status: str
    matched_amount: Decimal
    variance_amount: Decimal
    match_details: dict[str, Any] | None

    created_at: datetime
    updated_at: datetime


class ThreeWayMatchListResponse(BaseModel):
    items: list[ThreeWayMatchResponse]
    total: int
    skip: int
    limit: int
