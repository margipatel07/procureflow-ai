from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.models.approval import ApprovalInstance
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.requisition import Requisition
from app.models.rfq import RequestForQuotation
from app.models.supplier_quotation import SupplierQuotation
from app.repositories.purchase_order import PurchaseOrderRepository
from app.schemas.purchase_order import (
    PurchaseOrderCreate,
    PurchaseOrderStatusUpdate,
)


class PurchaseOrderService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = PurchaseOrderRepository(db)

    def create_purchase_order(
        self,
        payload: PurchaseOrderCreate,
        organization_id: UUID,
        created_by_id: UUID,
    ) -> PurchaseOrder:
        try:
            quotation = (
                self.db.query(SupplierQuotation)
                .filter(
                    SupplierQuotation.id == payload.quotation_id,
                    SupplierQuotation.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if quotation is None:
                raise LookupError(
                    "Supplier quotation not found in this organization."
                )

            if quotation.status != "submitted":
                raise ValueError(
                    "A purchase order can only be created from a submitted quotation."
                )

            if self.repository.get_by_quotation(
                quotation.id,
                organization_id,
            ) is not None:
                raise ValueError(
                    "A purchase order already exists for this quotation."
                )

            rfq = (
                self.db.query(RequestForQuotation)
                .filter(
                    RequestForQuotation.id == quotation.rfq_id,
                    RequestForQuotation.organization_id == organization_id,
                )
                .first()
            )

            if rfq is None:
                raise LookupError(
                    "The quotation's RFQ was not found in this organization."
                )

            if rfq.status not in {"published", "closed"}:
                raise ValueError(
                    "A purchase order cannot be created from this RFQ status."
                )

            requisition = (
                self.db.query(Requisition)
                .filter(
                    Requisition.id == rfq.requisition_id,
                    Requisition.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if requisition is None:
                raise LookupError(
                    "The RFQ's requisition was not found in this organization."
                )

            if requisition.status != "approved":
                raise ValueError(
                    "The linked requisition must be approved before PO creation."
                )

            approval = (
                self.db.query(ApprovalInstance)
                .filter(
                    ApprovalInstance.requisition_id == requisition.id,
                    ApprovalInstance.organization_id == organization_id,
                )
                .first()
            )

            if approval is None or approval.status != "approved":
                raise ValueError(
                    "The requisition approval workflow must be fully approved before PO creation."
                )

            if not quotation.items:
                raise ValueError(
                    "The submitted quotation does not contain any items."
                )

            order_date = payload.order_date
            expected_delivery_date = payload.expected_delivery_date

            if (
                expected_delivery_date is None
                and quotation.delivery_lead_time_days is not None
            ):
                expected_delivery_date = order_date + timedelta(
                    days=quotation.delivery_lead_time_days
                )

            purchase_order_id = uuid4()
            po_number = (
                f"PO-{datetime.now(timezone.utc):%Y%m%d}-"
                f"{uuid4().hex[:8].upper()}"
            )

            purchase_order = PurchaseOrder(
                id=purchase_order_id,
                organization_id=organization_id,
                requisition_id=requisition.id,
                rfq_id=rfq.id,
                quotation_id=quotation.id,
                vendor_id=quotation.vendor_id,
                created_by_id=created_by_id,
                po_number=po_number,
                currency_code=quotation.currency_code,
                status="draft",
                order_date=order_date,
                expected_delivery_date=expected_delivery_date,
                payment_terms=(
                    payload.payment_terms
                    if payload.payment_terms is not None
                    else quotation.payment_terms
                ),
                delivery_terms=(
                    payload.delivery_terms
                    if payload.delivery_terms is not None
                    else quotation.delivery_terms
                ),
                notes=payload.notes,
                subtotal=quotation.subtotal,
                tax_amount=quotation.tax_amount,
                total_amount=quotation.total_amount,
            )

            purchase_order.items = [
                PurchaseOrderItem(
                    rfq_item_id=item.rfq_item_id,
                    line_number=item.line_number,
                    item_description=item.item_description,
                    quantity=item.quoted_quantity,
                    unit_price=item.unit_price,
                    tax_rate=item.tax_rate,
                    line_subtotal=item.line_subtotal,
                    tax_amount=item.tax_amount,
                    line_total=item.line_total,
                )
                for item in quotation.items
            ]

            self.db.add(purchase_order)
            self.db.flush()
            self.db.commit()

            return self.repository.get_by_id(
                purchase_order.id,
                organization_id,
            )

        except Exception:
            self.db.rollback()
            raise

    def get_purchase_order(
        self,
        purchase_order_id: UUID,
        organization_id: UUID,
    ) -> PurchaseOrder | None:
        return self.repository.get_by_id(
            purchase_order_id,
            organization_id,
        )

    def list_purchase_orders(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[PurchaseOrder]:
        return self.repository.list_by_organization(
            organization_id,
            skip,
            limit,
        )

    def update_status(
        self,
        purchase_order_id: UUID,
        organization_id: UUID,
        payload: PurchaseOrderStatusUpdate,
    ) -> PurchaseOrder | None:
        try:
            purchase_order = (
                self.db.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.id == purchase_order_id,
                    PurchaseOrder.organization_id == organization_id,
                )
                .with_for_update()
                .first()
            )

            if purchase_order is None:
                return None

            if purchase_order.status != "draft":
                raise ValueError(
                    "Only draft purchase orders can change status."
                )

            if payload.status not in {"issued", "cancelled"}:
                raise ValueError("Invalid purchase order status transition.")

            purchase_order.status = payload.status

            if payload.status == "issued":
                purchase_order.issued_at = datetime.now(timezone.utc)

            self.db.flush()
            self.db.commit()

            return self.repository.get_by_id(
                purchase_order.id,
                organization_id,
            )

        except Exception:
            self.db.rollback()
            raise
