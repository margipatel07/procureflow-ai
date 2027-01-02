from uuid import UUID

from sqlalchemy.orm import Session

from app.models.finance_approval import (
    FinanceApproval,
    FinanceApprovalDecision,
)


class FinanceApprovalRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_invoice(
        self,
        invoice_id: UUID,
        organization_id: UUID,
        lock: bool = False,
    ) -> FinanceApproval | None:
        query = self.db.query(FinanceApproval).filter(
            FinanceApproval.invoice_id == invoice_id,
            FinanceApproval.organization_id == organization_id,
        )
        if lock:
            query = query.with_for_update()
        return query.first()

    def get_history(
        self,
        approval_id: UUID,
    ) -> list[FinanceApprovalDecision]:
        return (
            self.db.query(FinanceApprovalDecision)
            .filter(
                FinanceApprovalDecision.finance_approval_id == approval_id
            )
            .order_by(FinanceApprovalDecision.decided_at.asc())
            .all()
        )
