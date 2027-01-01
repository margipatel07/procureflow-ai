
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Budget(Base):
    __tablename__ = "budgets"

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "department_id",
            "financial_year_start",
            "currency_code",
            name="uq_budget_org_department_fy_currency",
        ),
        CheckConstraint(
            "financial_year_end > financial_year_start",
            name="ck_budget_valid_financial_year",
        ),
        CheckConstraint(
            "total_allocated >= 0 AND total_reserved >= 0 "
            "AND total_consumed >= 0",
            name="ck_budget_non_negative_amounts",
        ),
        CheckConstraint(
            "total_reserved + total_consumed <= total_allocated",
            name="ck_budget_utilization_within_allocation",
        ),
        Index("ix_budgets_organization_department", "organization_id", "department_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    financial_year_start: Mapped[date] = mapped_column(Date, nullable=False)
    financial_year_end: Mapped[date] = mapped_column(Date, nullable=False)

    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, default="INR", server_default="INR"
    )

    total_allocated: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False
    )

    total_reserved: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0"),
        server_default="0",
    )

    total_consumed: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0"),
        server_default="0",
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class BudgetCategoryAllocation(Base):
    __tablename__ = "budget_category_allocations"

    __table_args__ = (
        UniqueConstraint(
            "budget_id",
            "category",
            name="uq_budget_category",
        ),
        CheckConstraint(
            "allocated_amount >= 0 AND reserved_amount >= 0 "
            "AND consumed_amount >= 0",
            name="ck_budget_category_non_negative_amounts",
        ),
        CheckConstraint(
            "reserved_amount + consumed_amount <= allocated_amount",
            name="ck_budget_category_within_allocation",
        ),
        Index("ix_budget_category_budget_id", "budget_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    budget_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("budgets.id", ondelete="CASCADE"),
        nullable=False,
    )

    # Store normalized category keys (trimmed, lowercase).
    category: Mapped[str] = mapped_column(String(100), nullable=False)

    allocated_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False
    )

    reserved_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0"),
        server_default="0",
    )

    consumed_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0"),
        server_default="0",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class BudgetReservation(Base):
    __tablename__ = "budget_reservations"

    __table_args__ = (
        UniqueConstraint(
            "budget_id",
            "requisition_id",
            "category",
            name="uq_budget_reservation_requisition_category",
        ),
        CheckConstraint("amount > 0", name="ck_budget_reservation_positive_amount"),
        CheckConstraint(
            "status IN ('reserved', 'released', 'consumed')",
            name="ck_budget_reservation_status",
        ),
        Index("ix_budget_reservations_requisition_id", "requisition_id"),
        Index("ix_budget_reservations_budget_status", "budget_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    budget_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("budgets.id", ondelete="RESTRICT"),
        nullable=False,
    )

    category_allocation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("budget_category_allocations.id", ondelete="RESTRICT"),
        nullable=True,
    )

    requisition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("requisitions.id", ondelete="RESTRICT"),
        nullable=False,
    )

    category: Mapped[str] = mapped_column(String(100), nullable=False)

    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="reserved", server_default="reserved"
    )

    reserved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    released_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
