from uuid import UUID

from sqlalchemy.orm import Session, selectinload

from app.models.rfq import RequestForQuotation, RequestForQuotationItem
from app.models.supplier_quotation import SupplierQuotation
from app.models.vendor import Vendor


class QuotationComparisonRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_rfq(
        self,
        rfq_id: UUID,
        organization_id: UUID,
    ) -> RequestForQuotation | None:
        return (
            self.db.query(RequestForQuotation)
            .filter(
                RequestForQuotation.id == rfq_id,
                RequestForQuotation.organization_id == organization_id,
            )
            .first()
        )

    def list_rfq_items(
        self,
        rfq_id: UUID,
    ) -> list[RequestForQuotationItem]:
        return (
            self.db.query(RequestForQuotationItem)
            .filter(RequestForQuotationItem.rfq_id == rfq_id)
            .order_by(RequestForQuotationItem.line_number.asc())
            .all()
        )

    def list_submitted_quotations(
        self,
        rfq_id: UUID,
        organization_id: UUID,
    ) -> list[tuple[SupplierQuotation, str]]:
        return (
            self.db.query(SupplierQuotation, Vendor.name)
            .join(Vendor, Vendor.id == SupplierQuotation.vendor_id)
            .options(selectinload(SupplierQuotation.items))
            .filter(
                SupplierQuotation.rfq_id == rfq_id,
                SupplierQuotation.organization_id == organization_id,
                SupplierQuotation.status == "submitted",
                Vendor.organization_id == organization_id,
            )
            .order_by(
                SupplierQuotation.total_amount.asc(),
                SupplierQuotation.quotation_number.asc(),
            )
            .all()
        )
