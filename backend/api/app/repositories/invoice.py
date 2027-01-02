from uuid import UUID

from sqlalchemy.orm import Session

from app.models.invoice import Invoice


class InvoiceRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(
        self,
        invoice_id: UUID,
        organization_id: UUID,
    ) -> Invoice | None:
        return (
            self.db.query(Invoice)
            .filter(
                Invoice.id == invoice_id,
                Invoice.organization_id == organization_id,
            )
            .first()
        )

    def get_duplicate(
        self,
        organization_id: UUID,
        vendor_id: UUID,
        sha256_hash: str,
    ) -> Invoice | None:
        return (
            self.db.query(Invoice)
            .filter(
                Invoice.organization_id == organization_id,
                Invoice.vendor_id == vendor_id,
                Invoice.sha256_hash == sha256_hash,
            )
            .first()
        )

    def list_by_organization(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[Invoice]:
        return (
            self.db.query(Invoice)
            .filter(Invoice.organization_id == organization_id)
            .order_by(Invoice.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def count_by_organization(self, organization_id: UUID) -> int:
        return (
            self.db.query(Invoice)
            .filter(Invoice.organization_id == organization_id)
            .count()
        )
