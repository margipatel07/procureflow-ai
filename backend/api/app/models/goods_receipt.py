from datetime import date, datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class GoodsReceipt(Base):
    __tablename__ = "goods_receipts"

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "receipt_number",
            name="uq_goods_receipts_org_number",
        ),
        Index(
            "ix_goods_receipts_org_po",
            "organization_id",
            "purchase_order_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("purchase_orders.id", ondelete="RESTRICT"),
        nullable=False,
    )
    received_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    receipt_number: Mapped[str] = mapped_column(String(50), nullable=False)
    received_date: Mapped[date] = mapped_column(Date, nullable=False)
    delivery_note_number: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    items: Mapped[list["GoodsReceiptItem"]] = relationship(
        back_populates="goods_receipt",
        cascade="all, delete-orphan",
        order_by="GoodsReceiptItem.created_at",
    )


class GoodsReceiptItem(Base):
    __tablename__ = "goods_receipt_items"

    __table_args__ = (
        UniqueConstraint(
            "goods_receipt_id",
            "purchase_order_item_id",
            name="uq_goods_receipt_items_receipt_po_item",
        ),
        CheckConstraint(
            "quantity_received > 0",
            name="ck_goods_receipt_items_quantity_positive",
        ),
        Index(
            "ix_goods_receipt_items_po_item",
            "purchase_order_item_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    goods_receipt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("goods_receipts.id", ondelete="CASCADE"),
        nullable=False,
    )
    purchase_order_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("purchase_order_items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quantity_received: Mapped[Decimal] = mapped_column(
        Numeric(14, 3), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    goods_receipt: Mapped["GoodsReceipt"] = relationship(
        back_populates="items"
    )
