from uuid import UUID

from sqlalchemy.orm import Session

from app.models.finance_approval import (
    FinanceApproval,
    FinanceApprovalDecision,
)
from app.models.invoice import Invoice
from app.models.invoice_item import InvoiceItem
from app.models.three_way_match import ThreeWayMatch
from app.models.vendor import Vendor
from app.repositories.finance_approval import FinanceApprovalRepository


ELIGIBLE_MATCH_STATUSES = {"matched", "partially_matched"}


class FinanceApprovalService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = FinanceApprovalRepository(db)

    def list_queue(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict], int]:
        query = (
            self.db.query(Invoice, ThreeWayMatch, Vendor)
            .join(
                ThreeWayMatch,
                ThreeWayMatch.invoice_id == Invoice.id,
            )
            .join(Vendor, Vendor.id == Invoice.vendor_id)
            .outerjoin(
                FinanceApproval,
                FinanceApproval.invoice_id == Invoice.id,
            )
            .filter(
                Invoice.organization_id == organization_id,
                ThreeWayMatch.organization_id == organization_id,
                ThreeWayMatch.status.in_(ELIGIBLE_MATCH_STATUSES),
                FinanceApproval.id.is_(None),
            )
        )

        total = query.count()
        rows = (
            query.order_by(Invoice.created_at.asc())
            .offset(skip)
            .limit(limit)
            .all()
        )

        items = [
            {
                "invoice_id": invoice.id,
                "vendor_id": invoice.vendor_id,
                "purchase_order_id": invoice.purchase_order_id,
                "invoice_number": invoice.invoice_number,
                "invoice_date": invoice.invoice_date,
                "currency_code": invoice.currency_code,
                "total_amount": invoice.total_amount,
                "original_filename": invoice.original_filename,
                "vendor_name": vendor.name,
                "match_status": match.status,
                "matched_amount": match.matched_amount,
                "variance_amount": match.variance_amount,
            }
            for invoice, match, vendor in rows
        ]
        return items, total

    def decide(
        self,
        invoice_id: UUID,
        organization_id: UUID,
        reviewer_id: UUID,
        action: str,
        remarks: str | None = None,
    ) -> FinanceApproval:
        if action not in {"approved", "rejected"}:
            raise ValueError("Finance decision must be approved or rejected.")

        clean_remarks = remarks.strip() if remarks else None
        if action == "rejected" and not clean_remarks:
            raise ValueError("Remarks are required when rejecting an invoice.")

        if clean_remarks and len(clean_remarks) > 2000:
            raise ValueError("Remarks cannot exceed 2000 characters.")

        invoice = (
            self.db.query(Invoice)
            .filter(
                Invoice.id == invoice_id,
                Invoice.organization_id == organization_id,
            )
            .with_for_update()
            .first()
        )
        if invoice is None:
            raise LookupError("Invoice not found.")

        if invoice.uploaded_by_id == reviewer_id:
            raise ValueError("Users cannot approve or reject their own invoices.")

        existing = self.repository.get_by_invoice(
            invoice_id,
            organization_id,
            lock=True,
        )
        if existing is not None:
            raise ValueError("A finance decision already exists for this invoice.")

        match = (
            self.db.query(ThreeWayMatch)
            .filter(
                ThreeWayMatch.invoice_id == invoice.id,
                ThreeWayMatch.organization_id == organization_id,
            )
            .with_for_update()
            .first()
        )
        if match is None or match.status not in ELIGIBLE_MATCH_STATUSES:
            raise ValueError(
                "Invoice requires a successful three-way match before finance review."
            )

        invoice_items = (
            self.db.query(InvoiceItem)
            .filter(InvoiceItem.invoice_id == invoice.id)
            .all()
        )
        if not invoice_items or any(not item.verified for item in invoice_items):
            raise ValueError("All invoice lines must be present and verified.")

        if invoice.total_amount is None or invoice.total_amount <= 0:
            raise ValueError("A verified positive invoice total is required.")

        try:
            approval = FinanceApproval(
                organization_id=organization_id,
                invoice_id=invoice.id,
                decided_by_id=reviewer_id,
                status=action,
                payment_status="ready" if action == "approved" else "on_hold",
                remarks=clean_remarks,
            )
            self.db.add(approval)
            self.db.flush()

            decision = FinanceApprovalDecision(
                finance_approval_id=approval.id,
                reviewer_id=reviewer_id,
                action=action,
                remarks=clean_remarks,
            )
            self.db.add(decision)
            self.db.commit()
            self.db.refresh(approval)
            return approval
        except Exception:
            self.db.rollback()
            raise

    def get_history(
        self,
        invoice_id: UUID,
        organization_id: UUID,
    ) -> dict:
        approval = self.repository.get_by_invoice(
            invoice_id,
            organization_id,
        )
        if approval is None:
            raise LookupError("No finance decision exists for this invoice.")

        return {
            "invoice_id": invoice_id,
            "approval": approval,
            "decisions": self.repository.get_history(approval.id),
        }
