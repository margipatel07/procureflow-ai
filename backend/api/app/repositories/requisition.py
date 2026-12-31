
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.requisition import Requisition, RequisitionItem


class RequisitionRepository:
    def __init__(self, db: Session):
        self.db = db

    # Requisition Operations

    def create_requisition(
        self,
        requisition: Requisition,
    ) -> Requisition:
        self.db.add(requisition)
        self.db.commit()
        self.db.refresh(requisition)
        return requisition

    def get_requisition_by_id(
        self,
        requisition_id: UUID,
        organization_id: UUID,
    ) -> Requisition | None:
        return (
            self.db.query(Requisition)
            .filter(
                Requisition.id == requisition_id,
                Requisition.organization_id == organization_id,
            )
            .first()
        )

    def get_requisition_by_number(
        self,
        requisition_number: str,
        organization_id: UUID,
    ) -> Requisition | None:
        return (
            self.db.query(Requisition)
            .filter(
                Requisition.requisition_number == requisition_number,
                Requisition.organization_id == organization_id,
            )
            .first()
        )

    def list_requisitions_by_organization(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[Requisition]:
        return (
            self.db.query(Requisition)
            .filter(
                Requisition.organization_id == organization_id,
            )
            .order_by(Requisition.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def update_requisition(
        self,
        requisition: Requisition,
    ) -> Requisition:
        self.db.add(requisition)
        self.db.commit()
        self.db.refresh(requisition)
        return requisition

    def delete_requisition(
        self,
        requisition: Requisition,
    ) -> None:
        self.db.delete(requisition)
        self.db.commit()

    # Requisition Item Operations

    def create_item(
        self,
        item: RequisitionItem,
    ) -> RequisitionItem:
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        return item

    def get_item_by_id(
        self,
        item_id: UUID,
        requisition_id: UUID,
    ) -> RequisitionItem | None:
        return (
            self.db.query(RequisitionItem)
            .filter(
                RequisitionItem.id == item_id,
                RequisitionItem.requisition_id == requisition_id,
            )
            .first()
        )

    def list_items_by_requisition(
        self,
        requisition_id: UUID,
    ) -> list[RequisitionItem]:
        return (
            self.db.query(RequisitionItem)
            .filter(
                RequisitionItem.requisition_id == requisition_id,
            )
            .order_by(RequisitionItem.line_number.asc())
            .all()
        )

    def update_item(
        self,
        item: RequisitionItem,
    ) -> RequisitionItem:
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        return item

    def delete_item(
        self,
        item: RequisitionItem,
    ) -> None:
        self.db.delete(item)
        self.db.commit()
