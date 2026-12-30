
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.catalogue_item import CatalogueItem, VendorCatalogueItem


class CatalogueRepository:
    def __init__(self, db: Session):
        self.db = db

    # Catalogue Item Operations

    def create_item(self, item: CatalogueItem) -> CatalogueItem:
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        return item

    def get_item_by_id(
        self,
        item_id: UUID,
        organization_id: UUID,
    ) -> CatalogueItem | None:
        return (
            self.db.query(CatalogueItem)
            .filter(
                CatalogueItem.id == item_id,
                CatalogueItem.organization_id == organization_id,
            )
            .first()
        )

    def get_item_by_sku(
        self,
        sku: str,
        organization_id: UUID,
    ) -> CatalogueItem | None:
        return (
            self.db.query(CatalogueItem)
            .filter(
                CatalogueItem.sku == sku,
                CatalogueItem.organization_id == organization_id,
            )
            .first()
        )

    def list_items_by_organization(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[CatalogueItem]:
        return (
            self.db.query(CatalogueItem)
            .filter(CatalogueItem.organization_id == organization_id)
            .order_by(CatalogueItem.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def update_item(self, item: CatalogueItem) -> CatalogueItem:
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        return item

    # Vendor Catalogue Offering Operations

    def create_offering(
        self,
        offering: VendorCatalogueItem,
    ) -> VendorCatalogueItem:
        self.db.add(offering)
        self.db.commit()
        self.db.refresh(offering)
        return offering

    def get_offering_by_id(
        self,
        offering_id: UUID,
        organization_id: UUID,
    ) -> VendorCatalogueItem | None:
        return (
            self.db.query(VendorCatalogueItem)
            .filter(
                VendorCatalogueItem.id == offering_id,
                VendorCatalogueItem.organization_id == organization_id,
            )
            .first()
        )

    def get_offering_by_vendor_and_item(
        self,
        vendor_id: UUID,
        catalogue_item_id: UUID,
        organization_id: UUID,
    ) -> VendorCatalogueItem | None:
        return (
            self.db.query(VendorCatalogueItem)
            .filter(
                VendorCatalogueItem.vendor_id == vendor_id,
                VendorCatalogueItem.catalogue_item_id == catalogue_item_id,
                VendorCatalogueItem.organization_id == organization_id,
            )
            .first()
        )

    def list_offerings_by_item(
        self,
        catalogue_item_id: UUID,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[VendorCatalogueItem]:
        return (
            self.db.query(VendorCatalogueItem)
            .filter(
                VendorCatalogueItem.catalogue_item_id == catalogue_item_id,
                VendorCatalogueItem.organization_id == organization_id,
            )
            .order_by(VendorCatalogueItem.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def update_offering(
        self,
        offering: VendorCatalogueItem,
    ) -> VendorCatalogueItem:
        self.db.add(offering)
        self.db.commit()
        self.db.refresh(offering)
        return offering
