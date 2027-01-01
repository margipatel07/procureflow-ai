
from datetime import datetime, timezone, date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.budget import (
    Budget,
    BudgetCategoryAllocation,
    BudgetReservation,
)
from app.models.catalogue_item import CatalogueItem
from app.models.requisition import Requisition, RequisitionItem
from app.repositories.requisition import RequisitionRepository
from app.schemas.requisition import (
    RequisitionCreate,
    RequisitionItemCreate,
    RequisitionItemUpdate,
    RequisitionUpdate,
)
from app.services.approval_instance import create_approval_instance


CENT = Decimal("0.01")
INDIA_TZ = ZoneInfo("Asia/Kolkata")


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

    @staticmethod
    def _normalize_category(category: str | None) -> str | None:
        if category is None:
            return None

        normalized = category.strip().lower()
        return normalized or None

    @staticmethod
    def _get_financial_year(
        current_date: date,
    ) -> tuple[date, date]:
        if current_date.month >= 4:
            start_year = current_date.year
        else:
            start_year = current_date.year - 1

        return (
            date(start_year, 4, 1),
            date(start_year + 1, 3, 31),
        )

    @staticmethod
    def _amount(value: Decimal | None) -> Decimal:
        return value if value is not None else Decimal("0.00")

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
            department_id=payload.department_id,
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

        try:
            requisition = (
                self.db.query(Requisition)
                .filter(
                    Requisition.id == requisition_id,
                    Requisition.organization_id == organization_id,
                    Requisition.requester_id == requester_id,
                )
                .with_for_update()
                .first()
            )

            if requisition is None:
                return None

            self._ensure_draft(requisition)

            if requisition.department_id is None:
                raise ValueError(
                    "A department must be assigned before submission."
                )

            items = (
                self.db.query(RequisitionItem)
                .filter(
                    RequisitionItem.requisition_id == requisition.id,
                )
                .order_by(RequisitionItem.line_number)
                .all()
            )

            if not items:
                raise ValueError(
                    "A requisition must contain at least one item before submission."
                )

            # Validate categories and calculate category-wise totals.

            category_totals: dict[str, Decimal] = {}

            for item in items:
                category = self._normalize_category(item.category)

                if category is None:
                    raise ValueError(
                        f"Category is required for item: {item.item_name}"
                    )

                item.category = category

                line_total = self._calculate_line_total(item)

                category_totals[category] = (
                    category_totals.get(category, Decimal("0.00"))
                    + line_total
                )

            total_amount = sum(
                category_totals.values(),
                Decimal("0.00"),
            ).quantize(CENT, rounding=ROUND_HALF_UP)

            if total_amount <= Decimal("0.00"):
                raise ValueError(
                    "Requisition total must be greater than zero."
                )

            # Determine the Indian financial year.

            today = datetime.now(INDIA_TZ).date()
            financial_year_start, financial_year_end = (
                self._get_financial_year(today)
            )

            # Lock the matching department budget.

            budget = (
                self.db.query(Budget)
                .filter(
                    Budget.organization_id == organization_id,
                    Budget.department_id == requisition.department_id,
                    Budget.financial_year_start == financial_year_start,
                    Budget.financial_year_end == financial_year_end,
                    Budget.currency_code == requisition.currency_code,
                    Budget.is_active.is_(True),
                )
                .with_for_update()
                .first()
            )

            if budget is None:
                raise ValueError(
                    "No active budget found for this department, financial year and currency."
                )

            total_allocated = self._amount(budget.total_allocated)
            total_reserved = self._amount(budget.total_reserved)
            total_consumed = self._amount(budget.total_consumed)

            department_available = (
                total_allocated - total_reserved - total_consumed
            )

            if total_amount > department_available:
                raise ValueError(
                    "Insufficient department budget. "
                    f"Available: {department_available}, "
                    f"Required: {total_amount}."
                )

            # Lock category allocations in deterministic order.

            allocations = (
                self.db.query(BudgetCategoryAllocation)
                .filter(
                    BudgetCategoryAllocation.budget_id == budget.id,
                )
                .order_by(BudgetCategoryAllocation.category)
                .with_for_update()
                .all()
            )

            allocation_map = {
                self._normalize_category(allocation.category): allocation
                for allocation in allocations
            }

            # Validate category-level availability.

            if allocations:
                for category, amount in category_totals.items():
                    allocation = allocation_map.get(category)

                    if allocation is None:
                        raise ValueError(
                            f"No budget allocation exists for category: {category}"
                        )

                    allocated = self._amount(
                        allocation.allocated_amount
                    )
                    reserved = self._amount(
                        allocation.reserved_amount
                    )
                    consumed = self._amount(
                        allocation.consumed_amount
                    )

                    available = allocated - reserved - consumed

                    if amount > available:
                        raise ValueError(
                            f"Insufficient budget for category '{category}'. "
                            f"Available: {available}, Required: {amount}."
                        )

            # Reserve the department budget.

            budget.total_reserved = total_reserved + total_amount

            # Reserve category allocations and create ledger entries.

            for category, amount in category_totals.items():
                allocation = allocation_map.get(category)

                if allocation is not None:
                    allocation.reserved_amount = (
                        self._amount(allocation.reserved_amount) + amount
                    )

                reservation = BudgetReservation(
                    budget_id=budget.id,
                    category_allocation_id=(
                        allocation.id if allocation is not None else None
                    ),
                    requisition_id=requisition.id,
                    category=category,
                    amount=amount,
                    status="reserved",
                )

                self.db.add(reservation)

            # Update requisition submission fields.

            requisition.estimated_total = total_amount
            requisition.status = "submitted"
            requisition.submitted_at = datetime.now(timezone.utc)

            # Create approval instance and snapshot all stages/approvers.
            # This function does not commit. It participates in the
            # same transaction as budget reservation and submission.

            create_approval_instance(
                db=self.db,
                organization_id=organization_id,
                requisition_id=requisition.id,
                requester_id=requester_id,
                department_id=requisition.department_id,
            )

            # Commit everything together.

            self.db.commit()
            self.db.refresh(requisition)

            return requisition

        except Exception:
            self.db.rollback()
            raise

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

        category = self._normalize_category(
            catalogue_item.category
            if catalogue_item and catalogue_item.category
            else payload.category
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
            category=category,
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
        catalogue_item = None

        if catalogue_item_id is not None:
            catalogue_item = self._get_catalogue_item(
                catalogue_item_id,
                organization_id,
            )

            item.catalogue_item_id = catalogue_item.id
            item.item_name = catalogue_item.name
            item.description = catalogue_item.description
            item.unit_of_measure = catalogue_item.unit_of_measure

        if catalogue_item is not None:
            item.category = self._normalize_category(
                catalogue_item.category
            )
        elif "category" in updates:
            item.category = self._normalize_category(
                updates["category"]
            )

        for field, value in updates.items():
            if field in {"catalogue_item_id", "category"}:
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
