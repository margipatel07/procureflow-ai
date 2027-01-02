from uuid import UUID

from sqlalchemy.orm import Session, selectinload

from app.models.purchase_order import PurchaseOrder


class PurchaseOrderRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, purchase_order: PurchaseOrder) -> PurchaseOrder:
        self.db.add(purchase_order)
        self.db.flush()
        self.db.refresh(purchase_order)
        return purchase_order

    def get_by_id(
        self,
        purchase_order_id: UUID,
        organization_id: UUID,
    ) -> PurchaseOrder | None:
        return (
            self.db.query(PurchaseOrder)
            .options(selectinload(PurchaseOrder.items))
            .filter(
                PurchaseOrder.id == purchase_order_id,
                PurchaseOrder.organization_id == organization_id,
            )
            .first()
        )

    def get_by_quotation(
        self,
        quotation_id: UUID,
        organization_id: UUID,
    ) -> PurchaseOrder | None:
        return (
            self.db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.quotation_id == quotation_id,
                PurchaseOrder.organization_id == organization_id,
            )
            .first()
        )

    def get_by_number(
        self,
        po_number: str,
        organization_id: UUID,
    ) -> PurchaseOrder | None:
        return (
            self.db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.po_number == po_number,
                PurchaseOrder.organization_id == organization_id,
            )
            .first()
        )

    def list_by_organization(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[PurchaseOrder]:
        return (
            self.db.query(PurchaseOrder)
            .options(selectinload(PurchaseOrder.items))
            .filter(PurchaseOrder.organization_id == organization_id)
            .order_by(PurchaseOrder.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def update(self, purchase_order: PurchaseOrder) -> PurchaseOrder:
        self.db.add(purchase_order)
        self.db.flush()
        self.db.refresh(purchase_order)
        return purchase_order
