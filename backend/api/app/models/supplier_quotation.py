from datetime import date, datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class SupplierQuotation(Base):
    __tablename__ = "supplier_quotations"

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "quotation_number",
            name="uq_supplier_quotations_org_number",
        ),
        UniqueConstraint(
            "rfq_vendor_id",
            name="uq_supplier_quotations_rfq_vendor",
        ),
        CheckConstraint(
            "status IN ('draft', 'submitted')",
            name="ck_supplier_quotations_status",
        ),
        CheckConstraint(
            "subtotal >= 0",
            name="ck_supplier_quotations_subtotal_nonnegative",
        ),
        CheckConstraint(
            "tax_amount >= 0",
            name="ck_supplier_quotations_tax_nonnegative",
        ),
        CheckConstraint(
            "total_amount >= 0",
            name="ck_supplier_quotations_total_nonnegative",
        ),
        Index(
            "ix_supplier_quotations_org_status",
            "organization_id",
            "status",
        ),
        Index("ix_supplier_quotations_rfq_id", "rfq_id"),
        Index("ix_supplier_quotations_vendor_id", "vendor_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    rfq_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rfqs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    rfq_vendor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rfq_vendors.id", ondelete="RESTRICT"),
        nullable=False,
    )
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("vendors.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quotation_number: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    currency_code: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        default="draft",
        nullable=False,
    )
    quotation_date: Mapped[date] = mapped_column(Date, nullable=False)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    delivery_lead_time_days: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    payment_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        default=Decimal("0.00"),
        nullable=False,
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        default=Decimal("0.00"),
        nullable=False,
    )
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        default=Decimal("0.00"),
        nullable=False,
    )

    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    items: Mapped[list["SupplierQuotationItem"]] = relationship(
        back_populates="quotation",
        cascade="all, delete-orphan",
        order_by="SupplierQuotationItem.line_number",
    )


class SupplierQuotationItem(Base):
    __tablename__ = "supplier_quotation_items"

    __table_args__ = (
        UniqueConstraint(
            "quotation_id",
            "rfq_item_id",
            name="uq_supplier_quotation_items_quotation_rfq_item",
        ),
        UniqueConstraint(
            "quotation_id",
            "line_number",
            name="uq_supplier_quotation_items_quotation_line",
        ),
        CheckConstraint(
            "quoted_quantity > 0",
            name="ck_supplier_quotation_items_quantity_positive",
        ),
        CheckConstraint(
            "unit_price >= 0",
            name="ck_supplier_quotation_items_unit_price_nonnegative",
        ),
        CheckConstraint(
            "tax_rate >= 0 AND tax_rate <= 100",
            name="ck_supplier_quotation_items_tax_rate_range",
        ),
        CheckConstraint(
            "line_subtotal >= 0",
            name="ck_supplier_quotation_items_subtotal_nonnegative",
        ),
        CheckConstraint(
            "tax_amount >= 0",
            name="ck_supplier_quotation_items_tax_nonnegative",
        ),
        CheckConstraint(
            "line_total >= 0",
            name="ck_supplier_quotation_items_total_nonnegative",
        ),
        Index(
            "ix_supplier_quotation_items_rfq_item_id",
            "rfq_item_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    quotation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("supplier_quotations.id", ondelete="CASCADE"),
        nullable=False,
    )
    rfq_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rfq_items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    item_description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    quoted_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 3),
        nullable=False,
    )
    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    tax_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        default=Decimal("0.00"),
        nullable=False,
    )
    line_subtotal: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    line_total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    quotation: Mapped["SupplierQuotation"] = relationship(
        back_populates="items",
    )
