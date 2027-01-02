from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class SupplierDeliveryAssessmentResponse(BaseModel):
    total_issued_orders: int
    completed_with_expected_date: int
    on_time_orders: int
    delayed_orders: int
    partially_received_orders: int
    pending_orders: int
    overdue_orders: int
    completed_without_expected_date: int
    on_time_delivery_rate: Decimal | None


class SupplierPriceAssessmentResponse(BaseModel):
    source: Literal["submitted_quotation", "issued_purchase_order"]
    catalogue_item_id: UUID
    catalogue_item_name: str
    currency_code: str
    unit_of_measure: str
    comparison_quantity: Decimal
    current_unit_price: Decimal
    historical_median_unit_price: Decimal | None
    deviation_percentage: Decimal | None
    direction: Literal["higher", "lower"] | None
    historical_observation_count: int
    assessment_status: Literal[
        "insufficient_history",
        "not_comparable",
        "normal",
        "anomaly",
    ]
    threshold_percentage: Decimal
    current_document_id: UUID
    current_document_number: str
    observed_at: date


class SupplierRiskSupplierResponse(BaseModel):
    supplier_id: UUID
    supplier_name: str
    delivery: SupplierDeliveryAssessmentResponse
    price_assessments: list[SupplierPriceAssessmentResponse]


class SupplierRiskReportResponse(BaseModel):
    as_of_date: date
    supplier_count: int
    price_anomaly_threshold_percentage: Decimal
    minimum_historical_observations: int
    suppliers: list[SupplierRiskSupplierResponse]
