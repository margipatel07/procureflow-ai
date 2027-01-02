from uuid import UUID

from sqlalchemy.orm import Session, selectinload

from app.models.goods_receipt import GoodsReceipt


class GoodsReceiptRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(
        self, receipt_id: UUID, organization_id: UUID
    ) -> GoodsReceipt | None:
        return (
            self.db.query(GoodsReceipt)
            .options(selectinload(GoodsReceipt.items))
            .filter(
                GoodsReceipt.id == receipt_id,
                GoodsReceipt.organization_id == organization_id,
            )
            .first()
        )

    def list_by_organization(
        self, organization_id: UUID, skip: int = 0, limit: int = 50
    ) -> list[GoodsReceipt]:
        return (
            self.db.query(GoodsReceipt)
            .options(selectinload(GoodsReceipt.items))
            .filter(GoodsReceipt.organization_id == organization_id)
            .order_by(GoodsReceipt.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
