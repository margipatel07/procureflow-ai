
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.vendor import Vendor


class VendorRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, vendor: Vendor) -> Vendor:
        self.db.add(vendor)
        self.db.commit()
        self.db.refresh(vendor)
        return vendor

    def get_by_id(
        self,
        vendor_id: UUID,
        organization_id: UUID,
    ) -> Vendor | None:
        return (
            self.db.query(Vendor)
            .filter(
                Vendor.id == vendor_id,
                Vendor.organization_id == organization_id,
            )
            .first()
        )

    def get_by_name(
        self,
        name: str,
        organization_id: UUID,
    ) -> Vendor | None:
        return (
            self.db.query(Vendor)
            .filter(
                Vendor.name == name,
                Vendor.organization_id == organization_id,
            )
            .first()
        )

    def list_by_organization(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[Vendor]:
        return (
            self.db.query(Vendor)
            .filter(Vendor.organization_id == organization_id)
            .order_by(Vendor.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def update(self, vendor: Vendor) -> Vendor:
        self.db.add(vendor)
        self.db.commit()
        self.db.refresh(vendor)
        return vendor
