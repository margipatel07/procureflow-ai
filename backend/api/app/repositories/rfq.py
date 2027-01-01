
from uuid import UUID

from sqlalchemy.orm import Session, selectinload

from app.models.rfq import (
    RequestForQuotation,
    RequestForQuotationItem,
    RequestForQuotationVendor,
)


class RFQRepository:
    def __init__(self, db: Session):
        self.db = db

    # RFQ Operations

    def create(self, rfq: RequestForQuotation) -> RequestForQuotation:
        self.db.add(rfq)
        self.db.flush()
        self.db.refresh(rfq)
        return rfq

    def get_by_id(
        self,
        rfq_id: UUID,
        organization_id: UUID,
    ) -> RequestForQuotation | None:
        return (
            self.db.query(RequestForQuotation)
            .options(
                selectinload(RequestForQuotation.items),
                selectinload(
                    RequestForQuotation.invited_vendors
                ).selectinload(RequestForQuotationVendor.vendor),
            )
            .filter(
                RequestForQuotation.id == rfq_id,
                RequestForQuotation.organization_id == organization_id,
            )
            .first()
        )

    def get_by_number(
        self,
        rfq_number: str,
        organization_id: UUID,
    ) -> RequestForQuotation | None:
        return (
            self.db.query(RequestForQuotation)
            .filter(
                RequestForQuotation.rfq_number == rfq_number,
                RequestForQuotation.organization_id == organization_id,
            )
            .first()
        )

    def list_by_organization(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[RequestForQuotation]:
        return (
            self.db.query(RequestForQuotation)
            .filter(
                RequestForQuotation.organization_id == organization_id
            )
            .order_by(RequestForQuotation.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def list_by_requisition(
        self,
        requisition_id: UUID,
        organization_id: UUID,
    ) -> list[RequestForQuotation]:
        return (
            self.db.query(RequestForQuotation)
            .filter(
                RequestForQuotation.requisition_id == requisition_id,
                RequestForQuotation.organization_id == organization_id,
            )
            .order_by(RequestForQuotation.created_at.desc())
            .all()
        )

    def update(self, rfq: RequestForQuotation) -> RequestForQuotation:
        self.db.add(rfq)
        self.db.flush()
        self.db.refresh(rfq)
        return rfq

    # RFQ Item Operations

    def add_item(
        self,
        item: RequestForQuotationItem,
    ) -> RequestForQuotationItem:
        self.db.add(item)
        self.db.flush()
        self.db.refresh(item)
        return item

    def get_item_by_id(
        self,
        item_id: UUID,
        rfq_id: UUID,
    ) -> RequestForQuotationItem | None:
        return (
            self.db.query(RequestForQuotationItem)
            .filter(
                RequestForQuotationItem.id == item_id,
                RequestForQuotationItem.rfq_id == rfq_id,
            )
            .first()
        )

    def list_items(
        self,
        rfq_id: UUID,
    ) -> list[RequestForQuotationItem]:
        return (
            self.db.query(RequestForQuotationItem)
            .filter(RequestForQuotationItem.rfq_id == rfq_id)
            .order_by(RequestForQuotationItem.line_number.asc())
            .all()
        )

    # RFQ Vendor Invitation Operations

    def add_vendor_invitation(
        self,
        invitation: RequestForQuotationVendor,
    ) -> RequestForQuotationVendor:
        self.db.add(invitation)
        self.db.flush()
        self.db.refresh(invitation)
        return invitation

    def get_vendor_invitation(
        self,
        invitation_id: UUID,
        rfq_id: UUID,
    ) -> RequestForQuotationVendor | None:
        return (
            self.db.query(RequestForQuotationVendor)
            .options(
                selectinload(RequestForQuotationVendor.vendor)
            )
            .filter(
                RequestForQuotationVendor.id == invitation_id,
                RequestForQuotationVendor.rfq_id == rfq_id,
            )
            .first()
        )

    def get_vendor_invitation_by_vendor(
        self,
        rfq_id: UUID,
        vendor_id: UUID,
    ) -> RequestForQuotationVendor | None:
        return (
            self.db.query(RequestForQuotationVendor)
            .filter(
                RequestForQuotationVendor.rfq_id == rfq_id,
                RequestForQuotationVendor.vendor_id == vendor_id,
            )
            .first()
        )

    def list_vendor_invitations(
        self,
        rfq_id: UUID,
    ) -> list[RequestForQuotationVendor]:
        return (
            self.db.query(RequestForQuotationVendor)
            .options(
                selectinload(RequestForQuotationVendor.vendor)
            )
            .filter(RequestForQuotationVendor.rfq_id == rfq_id)
            .order_by(RequestForQuotationVendor.created_at.asc())
            .all()
        )
