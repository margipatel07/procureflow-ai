
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID, uuid4

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.catalogue_item import CatalogueItem
from app.models.requisition import Requisition, RequisitionItem
from app.repositories.requisition import RequisitionRepository
from app.schemas.requisition import (
    RequisitionCreate,
    RequisitionItemCreate,
    RequisitionItemUpdate,
    RequisitionUpdate,
)


CENT = Decimal("0.01")


class RequisitionService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = RequisitionRepository(db)

    # Shared Helpers

    def _commit(self) -> None:
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    @staticmethod
    def _ensure_draft(requisition: Requisition) -> None:
        if requisition.status != "draft":
            raise ValueError(
                "Only draft requisitions can be modified."
            )

    def _get_owned_requisition(
        self,
        requisition_id: UUID,
        organization_id: UUID,
        requester_id: UUID,
    ) -> Requisition | None:
        return (
            self.db.query(Requisition)
            .filter(
                Requisition.id == requisition_id,
                Requisition.organization_id == organization_id,
                Requisition.requester_id == requester_id,
            )
            .first()
        )

    def _get_catalogue_item(
        self,
        catalogue_item_id: UUID,
        organization_id: UUID,
    ) -> CatalogueItem:
        item = (
            self.db.query(CatalogueItem)
            .filter(
                CatalogueItem.id == catalogue_item_id,
                CatalogueItem.organization_id == organization_id,
                CatalogueItem.is_active.is_(True),
            )
            .first()
        )

        if item is None:
            raise LookupError(
                "Active catalogue item not found in this organization."
            )

        return item

    @staticmethod
    def _calculate_line_total(item: RequisitionItem) -> Decimal:
        subtotal = item.quantity * item.estimated_unit_price
        tax_multiplier = (
            Decimal("1") + item.tax_rate / Decimal("100")
        )

        return (subtotal * tax_multiplier).quantize(
            CENT,
            rounding=ROUND_HALF_UP,
        )

    def _recalculate_total(
        self,
        requisition: Requisition,
    ) -> None:
        items = (
            self.db.query(RequisitionItem)
            .filter(
                RequisitionItem.requisition_id == requisition.id,
            )
            .all()
        )

        requisition.estimated_total = sum(
            (self._calculate_line_total(item) for item in items),
            Decimal("0.00"),
        ).quantize(CENT, rounding=ROUND_HALF_UP)

    # Requisition Operations

    def create_requisition(
        self,
        payload: RequisitionCreate,
        organization_id: UUID,
        requester_id: UUID,
    ) -> Requisition:
        requisition = Requisition(
            organization_id=organization_id,
            requester_id=requester_id,
            requisition_number=(
                f"REQ-{datetime.now(timezone.utc):%Y%m%d}-"
                f"{uuid4().hex[:8].upper()}"
            ),
            title=payload.title.strip(),
            description=payload.description,
            justification=payload.justification,
            needed_by=payload.needed_by,
            currency_code=payload.currency_code,
            status="draft",
            estimated_total=Decimal("0.00"),
        )

        self.db.add(requisition)
        self._commit()
        self.db.refresh(requisition)

        return requisition

    def get_requisition(
        self,
        requisition_id: UUID,
        organization_id: UUID,
        requester_id: UUID,
    ) -> Requisition | None:
        return self._get_owned_requisition(
            requisition_id,
            organization_id,
            requester_id,
        )

    def list_requisitions(
        self,
        organization_id: UUID,
        requester_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[Requisition]:
        return (
            self.db.query(Requisition)
            .filter(
                Requisition.organization_id == organization_id,
                Requisition.requester_id == requester_id,
            )
            .order_by(Requisition.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def update_requisition(
        self,
        requisition_id: UUID,
        organization_id: UUID,
        requester_id: UUID,
        payload: RequisitionUpdate,
    ) -> Requisition | None:
        requisition = self._get_owned_requisition(
            requisition_id,
            organization_id,
            requester_id,
        )

        if requisition is None:
            return None

        self._ensure_draft(requisition)

        updates = payload.model_dump(exclude_unset=True)

        for field, value in updates.items():
            if field == "title" and value is not None:
                value = value.strip()

            setattr(requisition, field, value)

        self._commit()
        self.db.refresh(requisition)

        return requisition

    def delete_requisition(
        self,
        requisition_id: UUID,
        organization_id: UUID,
        requester_id: UUID,
    ) -> bool:
        requisition = self._get_owned_requisition(
            requisition_id,
            organization_id,
            requester_id,
        )

        if requisition is None:
            return False

        self._ensure_draft(requisition)

        self.db.delete(requisition)
        self._commit()

        return True

    def submit_requisition(
        self,
        requisition_id: UUID,
        organization_id: UUID,
        requester_id: UUID,
    ) -> Requisition | None:
        requisition = self._get_owned_requisition(
            requisition_id,
            organization_id,
            requester_id,
        )

        if requisition is None:
            return None

        self._ensure_draft(requisition)

        item_count = (
            self.db.query(RequisitionItem)
            .filter(
                RequisitionItem.requisition_id == requisition.id,
            )
            .count()
        )

        if item_count == 0:
            raise ValueError(
                "A requisition must contain at least one item before submission."
            )

        requisition.status = "submitted"
        requisition.submitted_at = datetime.now(timezone.utc)

        self._commit()
        self.db.refresh(requisition)

        return requisition

    # Requisition Item Operations

    def add_item(
        self,
        requisition_id: UUID,
        organization_id: UUID,
        requester_id: UUID,
        payload: RequisitionItemCreate,
    ) -> RequisitionItem | None:
        requisition = self._get_owned_requisition(
            requisition_id,
            organization_id,
            requester_id,
        )

        if requisition is None:
            return None

        self._ensure_draft(requisition)

        catalogue_item = None

        if payload.catalogue_item_id is not None:
            catalogue_item = self._get_catalogue_item(
                payload.catalogue_item_id,
                organization_id,
            )

        last_line = (
            self.db.query(func.max(RequisitionItem.line_number))
            .filter(
                RequisitionItem.requisition_id == requisition.id,
            )
            .scalar()
        )

        item = RequisitionItem(
            requisition_id=requisition.id,
            catalogue_item_id=(
                catalogue_item.id if catalogue_item else None
            ),
            line_number=(last_line or 0) + 1,
            item_name=(
                catalogue_item.name
                if catalogue_item
                else payload.item_name.strip()
            ),
            description=(
                catalogue_item.description
                if catalogue_item
                else payload.description
            ),
            quantity=payload.quantity,
            unit_of_measure=(
                catalogue_item.unit_of_measure
                if catalogue_item
                else payload.unit_of_measure.strip()
            ),
            estimated_unit_price=payload.estimated_unit_price,
            tax_rate=payload.tax_rate,
            notes=payload.notes,
        )

        try:
            self.db.add(item)
            self.db.flush()

            self._recalculate_total(requisition)

            self.db.commit()
            self.db.refresh(item)

            return item

        except Exception:
            self.db.rollback()
            raise

    def update_item(
        self,
        requisition_id: UUID,
        item_id: UUID,
        organization_id: UUID,
        requester_id: UUID,
        payload: RequisitionItemUpdate,
    ) -> RequisitionItem | None:
        requisition = self._get_owned_requisition(
            requisition_id,
            organization_id,
            requester_id,
        )

        if requisition is None:
            return None

        self._ensure_draft(requisition)

        item = self.repository.get_item_by_id(
            item_id,
            requisition.id,
        )

        if item is None:
            return None

        updates = payload.model_dump(exclude_unset=True)

        catalogue_item_id = updates.get("catalogue_item_id")

        if catalogue_item_id is not None:
            catalogue_item = self._get_catalogue_item(
                catalogue_item_id,
                organization_id,
            )

            item.catalogue_item_id = catalogue_item.id
            item.item_name = catalogue_item.name
            item.description = catalogue_item.description
            item.unit_of_measure = catalogue_item.unit_of_measure

        for field, value in updates.items():
            if field == "catalogue_item_id":
                continue

            if field in {"item_name", "unit_of_measure"} and value is not None:
                value = value.strip()

            setattr(item, field, value)

        try:
            self.db.flush()
            self._recalculate_total(requisition)
            self.db.commit()
            self.db.refresh(item)

            return item

        except Exception:
            self.db.rollback()
            raise

    def delete_item(
        self,
        requisition_id: UUID,
        item_id: UUID,
        organization_id: UUID,
        requester_id: UUID,
    ) -> bool:
        requisition = self._get_owned_requisition(
            requisition_id,
            organization_id,
            requester_id,
        )

        if requisition is None:
            return False

        self._ensure_draft(requisition)

        item = self.repository.get_item_by_id(
            item_id,
            requisition.id,
        )

        if item is None:
            return False

        try:
            self.db.delete(item)
            self.db.flush()

            self._recalculate_total(requisition)

            self.db.commit()

            return True

        except Exception:
            self.db.rollback()
            raise
