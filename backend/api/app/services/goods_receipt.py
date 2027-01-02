from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.goods_receipt import GoodsReceipt, GoodsReceiptItem
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.repositories.goods_receipt import GoodsReceiptRepository
from app.schemas.goods_receipt import GoodsReceiptCreate


class GoodsReceiptService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = GoodsReceiptRepository(db)

    def create_receipt(
        self,
        payload: GoodsReceiptCreate,
        organization_id: UUID,
        received_by_id: UUID,
    ) -> GoodsReceipt:
        try:
            # Parent PO lock serializes receipt creation for this PO.
            purchase_order = (
                self.db.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.id == payload.purchase_order_id,
                    PurchaseOrder.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if purchase_order is None:
                raise LookupError("Purchase order not found.")

            if purchase_order.status != "issued":
                raise ValueError(
                    "Goods can only be received against an issued purchase order."
                )

            submitted_ids = [
                item.purchase_order_item_id for item in payload.items
            ]
            if len(submitted_ids) != len(set(submitted_ids)):
                raise ValueError(
                    "A purchase order item can only appear once per receipt."
                )

            po_items = (
                self.db.query(PurchaseOrderItem)
                .filter(
                    PurchaseOrderItem.purchase_order_id == purchase_order.id
                )
                .all()
            )
            po_items_by_id = {item.id: item for item in po_items}

            if not po_items:
                raise ValueError("The purchase order has no line items.")

            receipt_id = uuid4()
            receipt_number = (
                f"GR-{datetime.now(timezone.utc):%Y%m%d}-"
                f"{uuid4().hex[:8].upper()}"
            )

            receipt = GoodsReceipt(
                id=receipt_id,
                organization_id=organization_id,
                purchase_order_id=purchase_order.id,
                received_by_id=received_by_id,
                receipt_number=receipt_number,
                received_date=payload.received_date,
                delivery_note_number=payload.delivery_note_number,
                notes=payload.notes,
            )

            receipt_items = []
            for submitted in payload.items:
                po_item = po_items_by_id.get(
                    submitted.purchase_order_item_id
                )
                if po_item is None:
                    raise ValueError(
                        "A receipt item does not belong to this purchase order."
                    )

                previous_received = (
                    self.db.query(
                        func.coalesce(
                            func.sum(GoodsReceiptItem.quantity_received), 0
                        )
                    )
                    .join(
                        GoodsReceipt,
                        GoodsReceipt.id == GoodsReceiptItem.goods_receipt_id,
                    )
                    .filter(
                        GoodsReceipt.purchase_order_id == purchase_order.id,
                        GoodsReceipt.organization_id == organization_id,
                        GoodsReceiptItem.purchase_order_item_id == po_item.id,
                    )
                    .scalar()
                )
                cumulative = (
                    Decimal(str(previous_received))
                    + submitted.quantity_received
                )

                if cumulative > po_item.quantity:
                    raise ValueError(
                        f"Received quantity for PO line {po_item.line_number} "
                        f"would exceed ordered quantity ({po_item.quantity})."
                    )

                receipt_items.append(
                    GoodsReceiptItem(
                        purchase_order_item_id=po_item.id,
                        quantity_received=submitted.quantity_received,
                    )
                )

            receipt.items = receipt_items
            self.db.add(receipt)
            self.db.flush()
            self.db.commit()

            return self.repository.get_by_id(receipt.id, organization_id)

        except Exception:
            self.db.rollback()
            raise

    def get_receipt(
        self, receipt_id: UUID, organization_id: UUID
    ) -> GoodsReceipt | None:
        return self.repository.get_by_id(receipt_id, organization_id)

    def list_receipts(
        self, organization_id: UUID, skip: int = 0, limit: int = 50
    ) -> list[GoodsReceipt]:
        return self.repository.list_by_organization(
            organization_id, skip, limit
        )

    def get_purchase_order_summary(
        self, purchase_order_id: UUID, organization_id: UUID
    ) -> dict | None:
        purchase_order = (
            self.db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.id == purchase_order_id,
                PurchaseOrder.organization_id == organization_id,
            )
            .first()
        )
        if purchase_order is None:
            return None

        po_items = (
            self.db.query(PurchaseOrderItem)
            .filter(
                PurchaseOrderItem.purchase_order_id == purchase_order.id
            )
            .order_by(PurchaseOrderItem.line_number)
            .all()
        )

        summary_items = []
        all_fully_received = bool(po_items)
        any_received = False

        for item in po_items:
            received = (
                self.db.query(
                    func.coalesce(
                        func.sum(GoodsReceiptItem.quantity_received), 0
                    )
                )
                .join(
                    GoodsReceipt,
                    GoodsReceipt.id == GoodsReceiptItem.goods_receipt_id,
                )
                .filter(
                    GoodsReceipt.purchase_order_id == purchase_order.id,
                    GoodsReceipt.organization_id == organization_id,
                    GoodsReceiptItem.purchase_order_item_id == item.id,
                )
                .scalar()
            )
            received = Decimal(str(received))
            outstanding = item.quantity - received

            if received > 0:
                any_received = True
            if outstanding > 0:
                all_fully_received = False

            line_status = (
                "fully_received"
                if outstanding == 0
                else "partially_received"
                if received > 0
                else "not_received"
            )

            summary_items.append(
                {
                    "purchase_order_item_id": item.id,
                    "line_number": item.line_number,
                    "item_description": item.item_description,
                    "ordered_quantity": item.quantity,
                    "received_quantity": received,
                    "outstanding_quantity": outstanding,
                    "status": line_status,
                }
            )

        overall_status = (
            "fully_received"
            if all_fully_received
            else "partially_received"
            if any_received
            else "not_received"
        )

        return {
            "purchase_order_id": purchase_order.id,
            "po_number": purchase_order.po_number,
            "purchase_order_status": purchase_order.status,
            "overall_status": overall_status,
            "items": summary_items,
        }
