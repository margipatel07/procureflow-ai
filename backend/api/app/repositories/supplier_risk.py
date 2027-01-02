from uuid import UUID

from sqlalchemy.orm import Session

from app.models.catalogue_item import CatalogueItem
from app.models.goods_receipt import GoodsReceipt, GoodsReceiptItem
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.requisition import Requisition, RequisitionItem
from app.models.rfq import RequestForQuotation, RequestForQuotationItem
from app.models.supplier_quotation import (
    SupplierQuotation,
    SupplierQuotationItem,
)
from app.models.vendor import Vendor


class SupplierRiskRepository:
    """Organization-scoped, read-only data access for supplier risk analysis."""

    def __init__(self, db: Session):
        self.db = db

    def get_submitted_quotation_price_history(
        self,
        organization_id: UUID,
    ):
        """Return submitted quotation prices linked to identifiable catalogue items."""

        return (
            self.db.query(
                SupplierQuotation.id.label("quotation_id"),
                SupplierQuotation.vendor_id.label("vendor_id"),
                Vendor.name.label("vendor_name"),
                SupplierQuotation.quotation_number.label("quotation_number"),
                SupplierQuotation.quotation_date.label("quotation_date"),
                SupplierQuotation.currency_code.label("currency_code"),
                SupplierQuotationItem.rfq_item_id.label("rfq_item_id"),
                SupplierQuotationItem.quoted_quantity.label("quantity"),
                SupplierQuotationItem.unit_price.label("unit_price"),
                RequestForQuotationItem.unit_of_measure.label("unit_of_measure"),
                CatalogueItem.id.label("catalogue_item_id"),
                CatalogueItem.name.label("catalogue_item_name"),
            )
            .join(
                SupplierQuotationItem,
                SupplierQuotationItem.quotation_id == SupplierQuotation.id,
            )
            .join(
                Vendor,
                Vendor.id == SupplierQuotation.vendor_id,
            )
            .join(
                RequestForQuotationItem,
                RequestForQuotationItem.id == SupplierQuotationItem.rfq_item_id,
            )
            .join(
                RequestForQuotation,
                (RequestForQuotation.id == RequestForQuotationItem.rfq_id)
                & (RequestForQuotation.id == SupplierQuotation.rfq_id),
            )
            .join(
                Requisition,
                Requisition.id == RequestForQuotation.requisition_id,
            )
            .join(
                RequisitionItem,
                (RequisitionItem.id == RequestForQuotationItem.source_requisition_item_id)
                & (RequisitionItem.requisition_id == Requisition.id),
            )
            .join(
                CatalogueItem,
                CatalogueItem.id == RequisitionItem.catalogue_item_id,
            )
            .filter(
                SupplierQuotation.organization_id == organization_id,
                Vendor.organization_id == organization_id,
                RequestForQuotation.organization_id == organization_id,
                Requisition.organization_id == organization_id,
                CatalogueItem.organization_id == organization_id,
                SupplierQuotation.status == "submitted",
            )
            .order_by(SupplierQuotation.quotation_date.desc())
            .all()
        )

    def get_issued_purchase_order_price_history(
        self,
        organization_id: UUID,
    ):
        """Return agreed prices from issued POs for identifiable catalogue items."""

        return (
            self.db.query(
                PurchaseOrder.id.label("purchase_order_id"),
                PurchaseOrder.po_number.label("po_number"),
                PurchaseOrder.vendor_id.label("vendor_id"),
                Vendor.name.label("vendor_name"),
                PurchaseOrder.order_date.label("order_date"),
                PurchaseOrder.currency_code.label("currency_code"),
                PurchaseOrderItem.rfq_item_id.label("rfq_item_id"),
                PurchaseOrderItem.quantity.label("quantity"),
                PurchaseOrderItem.unit_price.label("unit_price"),
                RequestForQuotationItem.unit_of_measure.label("unit_of_measure"),
                CatalogueItem.id.label("catalogue_item_id"),
                CatalogueItem.name.label("catalogue_item_name"),
            )
            .join(
                PurchaseOrderItem,
                PurchaseOrderItem.purchase_order_id == PurchaseOrder.id,
            )
            .join(
                Vendor,
                Vendor.id == PurchaseOrder.vendor_id,
            )
            .join(
                RequestForQuotationItem,
                RequestForQuotationItem.id == PurchaseOrderItem.rfq_item_id,
            )
            .join(
                RequestForQuotation,
                (RequestForQuotation.id == RequestForQuotationItem.rfq_id)
                & (RequestForQuotation.id == PurchaseOrder.rfq_id),
            )
            .join(
                Requisition,
                Requisition.id == RequestForQuotation.requisition_id,
            )
            .join(
                RequisitionItem,
                (RequisitionItem.id == RequestForQuotationItem.source_requisition_item_id)
                & (RequisitionItem.requisition_id == Requisition.id),
            )
            .join(
                CatalogueItem,
                CatalogueItem.id == RequisitionItem.catalogue_item_id,
            )
            .filter(
                PurchaseOrder.organization_id == organization_id,
                Vendor.organization_id == organization_id,
                RequestForQuotation.organization_id == organization_id,
                Requisition.organization_id == organization_id,
                CatalogueItem.organization_id == organization_id,
                PurchaseOrder.status == "issued",
            )
            .order_by(PurchaseOrder.order_date.desc())
            .all()
        )

    def get_issued_purchase_orders_with_receipts(
        self,
        organization_id: UUID,
    ):
        """Return issued PO lines and their tenant-scoped receipt events."""

        return (
            self.db.query(
                PurchaseOrder,
                PurchaseOrderItem,
                Vendor.name.label("vendor_name"),
                GoodsReceipt,
                GoodsReceiptItem,
            )
            .join(
                Vendor,
                Vendor.id == PurchaseOrder.vendor_id,
            )
            .outerjoin(
                PurchaseOrderItem,
                PurchaseOrderItem.purchase_order_id == PurchaseOrder.id,
            )
            .outerjoin(
                GoodsReceipt,
                (GoodsReceipt.purchase_order_id == PurchaseOrder.id)
                & (GoodsReceipt.organization_id == organization_id),
            )
            .outerjoin(
                GoodsReceiptItem,
                (GoodsReceiptItem.goods_receipt_id == GoodsReceipt.id)
                & (
                    GoodsReceiptItem.purchase_order_item_id
                    == PurchaseOrderItem.id
                ),
            )
            .filter(
                PurchaseOrder.organization_id == organization_id,
                Vendor.organization_id == organization_id,
                PurchaseOrder.status == "issued",
            )
            .order_by(
                PurchaseOrder.order_date.desc(),
                GoodsReceipt.received_date.asc(),
            )
            .all()
        )
