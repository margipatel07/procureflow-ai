from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.finance_approval import FinanceApproval
from app.models.goods_receipt import GoodsReceipt, GoodsReceiptItem
from app.models.invoice import Invoice
from app.models.invoice_item import InvoiceItem
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.three_way_match import ThreeWayMatch


CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


class ThreeWayMatchingService:
    def __init__(self, db: Session):
        self.db = db

    def _get_invoice(
        self,
        invoice_id: UUID,
        organization_id: UUID,
        lock: bool = False,
    ) -> Invoice:
        query = self.db.query(Invoice).filter(
            Invoice.id == invoice_id,
            Invoice.organization_id == organization_id,
        )
        if lock:
            query = query.with_for_update()

        invoice = query.first()
        if invoice is None:
            raise LookupError("Invoice not found.")
        return invoice

    def _ensure_not_finance_decided(self, invoice_id: UUID) -> None:
        finance_approval = (
            self.db.query(FinanceApproval.id)
            .filter(FinanceApproval.invoice_id == invoice_id)
            .first()
        )
        if finance_approval is not None:
            raise ValueError(
                "Invoice cannot be modified or matched after a finance decision."
            )

    def replace_invoice_items(
        self,
        invoice_id: UUID,
        organization_id: UUID,
        items: list,
    ) -> Invoice:
        invoice = self._get_invoice(invoice_id, organization_id, lock=True)

        self._ensure_not_finance_decided(invoice.id)

        if invoice.purchase_order_id is None:
            raise ValueError("Invoice must be linked to a purchase order.")

        existing_match = (
            self.db.query(ThreeWayMatch)
            .filter(ThreeWayMatch.invoice_id == invoice.id)
            .first()
        )
        if existing_match is not None:
            if existing_match.status in {"matched", "partially_matched"}:
                raise ValueError(
                    "Invoice items cannot be changed after a successful match."
                )
            self.db.delete(existing_match)

        purchase_order = (
            self.db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.id == invoice.purchase_order_id,
                PurchaseOrder.organization_id == organization_id,
                PurchaseOrder.vendor_id == invoice.vendor_id,
            )
            .with_for_update()
            .first()
        )
        if purchase_order is None:
            raise LookupError("Linked purchase order was not found.")
        if purchase_order.status != "issued":
            raise ValueError("Invoice items require an issued purchase order.")

        submitted_ids = [item.purchase_order_item_id for item in items]
        if len(submitted_ids) != len(set(submitted_ids)):
            raise ValueError("Duplicate purchase order items are not allowed.")

        po_items = (
            self.db.query(PurchaseOrderItem)
            .filter(
                PurchaseOrderItem.purchase_order_id == purchase_order.id,
                PurchaseOrderItem.id.in_(submitted_ids),
            )
            .all()
        )
        po_items_by_id = {item.id: item for item in po_items}

        if len(po_items_by_id) != len(submitted_ids):
            raise ValueError(
                "Every invoice line must reference an item from its linked PO."
            )

        try:
            self.db.query(InvoiceItem).filter(
                InvoiceItem.invoice_id == invoice.id
            ).delete(synchronize_session=False)

            subtotal = ZERO
            tax_total = ZERO
            invoice_items = []

            for submitted in items:
                line_subtotal = money(
                    submitted.quantity * submitted.unit_price
                )
                tax_amount = money(
                    line_subtotal * submitted.tax_rate / Decimal("100")
                )
                line_total = money(line_subtotal + tax_amount)

                invoice_item = InvoiceItem(
                    invoice_id=invoice.id,
                    purchase_order_item_id=submitted.purchase_order_item_id,
                    item_description=submitted.item_description,
                    quantity=submitted.quantity,
                    unit_price=submitted.unit_price,
                    tax_rate=submitted.tax_rate,
                    line_subtotal=line_subtotal,
                    tax_amount=tax_amount,
                    line_total=line_total,
                    verified=True,
                )
                invoice_items.append(invoice_item)
                subtotal += line_subtotal
                tax_total += tax_amount

            self.db.add_all(invoice_items)

            invoice.subtotal = money(subtotal)
            invoice.tax_amount = money(tax_total)
            invoice.total_amount = money(subtotal + tax_total)

            self.db.commit()
            self.db.refresh(invoice)
            return invoice

        except Exception:
            self.db.rollback()
            raise

    def run_match(
        self,
        invoice_id: UUID,
        organization_id: UUID,
        matched_by_id: UUID,
    ) -> ThreeWayMatch:
        invoice = self._get_invoice(invoice_id, organization_id, lock=True)

        self._ensure_not_finance_decided(invoice.id)

        if invoice.purchase_order_id is None:
            raise ValueError("Invoice is not linked to a purchase order.")

        purchase_order = (
            self.db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.id == invoice.purchase_order_id,
                PurchaseOrder.organization_id == organization_id,
                PurchaseOrder.vendor_id == invoice.vendor_id,
            )
            .with_for_update()
            .first()
        )
        if purchase_order is None:
            raise LookupError("Linked purchase order was not found.")
        if purchase_order.status != "issued":
            raise ValueError("Only invoices linked to issued POs can be matched.")

        invoice_items = (
            self.db.query(InvoiceItem)
            .filter(InvoiceItem.invoice_id == invoice.id)
            .order_by(InvoiceItem.created_at.asc())
            .all()
        )
        if not invoice_items:
            raise ValueError("Add invoice line items before matching.")

        if any(not item.verified for item in invoice_items):
            return self._save_match(
                invoice=invoice,
                organization_id=organization_id,
                matched_by_id=matched_by_id,
                status="pending_review",
                matched_amount=ZERO,
                variance_amount=ZERO,
                details={"reason": "One or more invoice lines are unverified."},
            )

        po_items = (
            self.db.query(PurchaseOrderItem)
            .filter(PurchaseOrderItem.purchase_order_id == purchase_order.id)
            .all()
        )
        po_items_by_id = {item.id: item for item in po_items}

        received_rows = (
            self.db.query(
                GoodsReceiptItem.purchase_order_item_id,
                func.sum(GoodsReceiptItem.quantity_received),
            )
            .join(
                GoodsReceipt,
                GoodsReceipt.id == GoodsReceiptItem.goods_receipt_id,
            )
            .filter(
                GoodsReceipt.organization_id == organization_id,
                GoodsReceipt.purchase_order_id == purchase_order.id,
            )
            .group_by(GoodsReceiptItem.purchase_order_item_id)
            .all()
        )
        received_by_item = {
            item_id: quantity or Decimal("0")
            for item_id, quantity in received_rows
        }

        billed_rows = (
            self.db.query(
                InvoiceItem.purchase_order_item_id,
                func.sum(InvoiceItem.quantity),
            )
            .join(Invoice, Invoice.id == InvoiceItem.invoice_id)
            .filter(
                Invoice.organization_id == organization_id,
                Invoice.purchase_order_id == purchase_order.id,
                Invoice.id != invoice.id,
                InvoiceItem.verified.is_(True),
            )
            .group_by(InvoiceItem.purchase_order_item_id)
            .all()
        )
        previously_billed = {
            item_id: quantity or Decimal("0")
            for item_id, quantity in billed_rows
        }

        current_quantities = {}
        details = []
        exceptions = []
        variance_total = ZERO
        matched_amount = ZERO

        for invoice_item in invoice_items:
            po_item = po_items_by_id.get(invoice_item.purchase_order_item_id)
            if po_item is None:
                exceptions.append(
                    f"Invoice line {invoice_item.id} references an invalid PO item."
                )
                continue

            received = received_by_item.get(po_item.id, Decimal("0"))
            already_billed = previously_billed.get(po_item.id, Decimal("0"))
            available = max(received - already_billed, Decimal("0"))

            current_quantities[po_item.id] = (
                current_quantities.get(po_item.id, Decimal("0"))
                + invoice_item.quantity
            )

            expected_subtotal = money(
                invoice_item.quantity * po_item.unit_price
            )
            expected_tax = money(
                expected_subtotal * po_item.tax_rate / Decimal("100")
            )
            expected_total = money(expected_subtotal + expected_tax)

            line_variance = money(invoice_item.line_total - expected_total)
            variance_total += line_variance
            matched_amount += invoice_item.line_total

            line_issues = []
            if invoice_item.quantity > available:
                line_issues.append(
                    "Billed quantity exceeds unbilled received quantity."
                )

            if invoice_item.unit_price != po_item.unit_price:
                line_issues.append("Invoice unit price differs from PO unit price.")

            if invoice_item.tax_rate != po_item.tax_rate:
                line_issues.append("Invoice tax rate differs from PO tax rate.")

            if line_issues:
                exceptions.extend(line_issues)

            details.append(
                {
                    "purchase_order_item_id": str(po_item.id),
                    "invoice_item_id": str(invoice_item.id),
                    "ordered_quantity": str(po_item.quantity),
                    "received_quantity": str(received),
                    "previously_billed_quantity": str(already_billed),
                    "available_received_quantity": str(available),
                    "invoice_quantity": str(invoice_item.quantity),
                    "po_unit_price": str(po_item.unit_price),
                    "invoice_unit_price": str(invoice_item.unit_price),
                    "po_tax_rate": str(po_item.tax_rate),
                    "invoice_tax_rate": str(invoice_item.tax_rate),
                    "invoice_line_total": str(invoice_item.line_total),
                    "expected_line_total": str(expected_total),
                    "variance": str(line_variance),
                    "issues": line_issues,
                }
            )

        if exceptions:
            match_status = "exception"
        else:
            incomplete_lines = [
                item
                for item in po_items
                if (
                    previously_billed.get(item.id, Decimal("0"))
                    + current_quantities.get(item.id, Decimal("0"))
                ) < item.quantity
            ]
            match_status = (
                "partially_matched" if incomplete_lines else "matched"
            )

        return self._save_match(
            invoice=invoice,
            organization_id=organization_id,
            matched_by_id=matched_by_id,
            status=match_status,
            matched_amount=money(matched_amount),
            variance_amount=money(variance_total),
            details={
                "purchase_order_id": str(purchase_order.id),
                "invoice_id": str(invoice.id),
                "lines": details,
                "exceptions": exceptions,
            },
        )

    def _save_match(
        self,
        invoice: Invoice,
        organization_id: UUID,
        matched_by_id: UUID,
        status: str,
        matched_amount: Decimal,
        variance_amount: Decimal,
        details: dict,
    ) -> ThreeWayMatch:
        try:
            match = (
                self.db.query(ThreeWayMatch)
                .filter(ThreeWayMatch.invoice_id == invoice.id)
                .first()
            )

            if match is None:
                match = ThreeWayMatch(
                    organization_id=organization_id,
                    invoice_id=invoice.id,
                    purchase_order_id=invoice.purchase_order_id,
                    matched_by_id=matched_by_id,
                )
                self.db.add(match)

            match.status = status
            match.matched_amount = matched_amount
            match.variance_amount = variance_amount
            match.match_details = details
            match.matched_by_id = matched_by_id

            self.db.commit()
            self.db.refresh(match)
            return match

        except Exception:
            self.db.rollback()
            raise
