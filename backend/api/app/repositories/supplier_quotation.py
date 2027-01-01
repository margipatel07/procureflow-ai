from uuid import UUID

from sqlalchemy.orm import Session, selectinload

from app.models.supplier_quotation import (
    SupplierQuotation,
    SupplierQuotationItem,
)


class SupplierQuotationRepository:
    def __init__(self, db: Session):
        self.db = db

    # Supplier Quotation Operations

    def create(
        self,
        quotation: SupplierQuotation,
    ) -> SupplierQuotation:
        self.db.add(quotation)
        self.db.flush()
        self.db.refresh(quotation)
        return quotation

    def get_by_id(
        self,
        quotation_id: UUID,
        organization_id: UUID,
    ) -> SupplierQuotation | None:
        return (
            self.db.query(SupplierQuotation)
            .options(
                selectinload(SupplierQuotation.items),
            )
            .filter(
                SupplierQuotation.id == quotation_id,
                SupplierQuotation.organization_id == organization_id,
            )
            .first()
        )

    def get_by_rfq_vendor(
        self,
        rfq_vendor_id: UUID,
        organization_id: UUID,
    ) -> SupplierQuotation | None:
        return (
            self.db.query(SupplierQuotation)
            .options(
                selectinload(SupplierQuotation.items),
            )
            .filter(
                SupplierQuotation.rfq_vendor_id == rfq_vendor_id,
                SupplierQuotation.organization_id == organization_id,
            )
            .first()
        )

    def get_by_number(
        self,
        quotation_number: str,
        organization_id: UUID,
    ) -> SupplierQuotation | None:
        return (
            self.db.query(SupplierQuotation)
            .filter(
                SupplierQuotation.quotation_number == quotation_number,
                SupplierQuotation.organization_id == organization_id,
            )
            .first()
        )

    def list_by_organization(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[SupplierQuotation]:
        return (
            self.db.query(SupplierQuotation)
            .options(
                selectinload(SupplierQuotation.items),
            )
            .filter(
                SupplierQuotation.organization_id == organization_id,
            )
            .order_by(SupplierQuotation.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def list_by_rfq(
        self,
        rfq_id: UUID,
        organization_id: UUID,
    ) -> list[SupplierQuotation]:
        return (
            self.db.query(SupplierQuotation)
            .options(
                selectinload(SupplierQuotation.items),
            )
            .filter(
                SupplierQuotation.rfq_id == rfq_id,
                SupplierQuotation.organization_id == organization_id,
            )
            .order_by(SupplierQuotation.created_at.desc())
            .all()
        )

    def update(
        self,
        quotation: SupplierQuotation,
    ) -> SupplierQuotation:
        self.db.add(quotation)
        self.db.flush()
        self.db.refresh(quotation)
        return quotation

    # Supplier Quotation Item Operations

    def add_item(
        self,
        item: SupplierQuotationItem,
    ) -> SupplierQuotationItem:
        self.db.add(item)
        self.db.flush()
        self.db.refresh(item)
        return item

    def get_item_by_id(
        self,
        item_id: UUID,
        quotation_id: UUID,
    ) -> SupplierQuotationItem | None:
        return (
            self.db.query(SupplierQuotationItem)
            .filter(
                SupplierQuotationItem.id == item_id,
                SupplierQuotationItem.quotation_id == quotation_id,
            )
            .first()
        )

    def list_items(
        self,
        quotation_id: UUID,
    ) -> list[SupplierQuotationItem]:
        return (
            self.db.query(SupplierQuotationItem)
            .filter(
                SupplierQuotationItem.quotation_id == quotation_id,
            )
            .order_by(SupplierQuotationItem.line_number.asc())
            .all()
        )
