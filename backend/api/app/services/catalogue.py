
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.catalogue_item import CatalogueItem, VendorCatalogueItem
from app.repositories.catalogue import CatalogueRepository
from app.repositories.vendor import VendorRepository
from app.schemas.catalogue import (
    CatalogueItemCreate,
    CatalogueItemUpdate,
    VendorCatalogueItemCreate,
    VendorCatalogueItemUpdate,
)


class CatalogueService:
    def __init__(self, db: Session):
        self.repository = CatalogueRepository(db)
        self.vendor_repository = VendorRepository(db)

    # Catalogue Item Operations

    def create_item(
        self,
        payload: CatalogueItemCreate,
        organization_id: UUID,
    ) -> CatalogueItem:
        name = payload.name.strip()
        sku = payload.sku.strip() if payload.sku else None

        if sku and self.repository.get_item_by_sku(sku, organization_id):
            raise ValueError("Catalogue item with this SKU already exists.")

        item = CatalogueItem(
            organization_id=organization_id,
            name=name,
            sku=sku,
            description=payload.description,
            item_type=payload.item_type,
            category=payload.category,
            unit_of_measure=payload.unit_of_measure.strip(),
            tax_rate=payload.tax_rate,
        )

        return self.repository.create_item(item)

    def get_item(
        self,
        item_id: UUID,
        organization_id: UUID,
    ) -> CatalogueItem | None:
        return self.repository.get_item_by_id(item_id, organization_id)

    def list_items(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[CatalogueItem]:
        return self.repository.list_items_by_organization(
            organization_id,
            skip,
            limit,
        )

    def update_item(
        self,
        item_id: UUID,
        organization_id: UUID,
        payload: CatalogueItemUpdate,
    ) -> CatalogueItem | None:
        item = self.repository.get_item_by_id(
            item_id,
            organization_id,
        )

        if item is None:
            return None

        updates = payload.model_dump(exclude_unset=True)

        if "name" in updates and updates["name"] is not None:
            item.name = updates["name"].strip()

        if "sku" in updates:
            new_sku = updates["sku"].strip() if updates["sku"] else None

            if new_sku:
                existing = self.repository.get_item_by_sku(
                    new_sku,
                    organization_id,
                )

                if existing and existing.id != item.id:
                    raise ValueError(
                        "Catalogue item with this SKU already exists."
                    )

            item.sku = new_sku

        for field in (
            "description",
            "item_type",
            "category",
            "tax_rate",
            "is_active",
        ):
            if field in updates:
                setattr(item, field, updates[field])

        if "unit_of_measure" in updates:
            if updates["unit_of_measure"] is not None:
                item.unit_of_measure = updates["unit_of_measure"].strip()

        return self.repository.update_item(item)

    # Vendor Catalogue Offering Operations

    def create_offering(
        self,
        catalogue_item_id: UUID,
        organization_id: UUID,
        payload: VendorCatalogueItemCreate,
    ) -> VendorCatalogueItem:
        item = self.repository.get_item_by_id(
            catalogue_item_id,
            organization_id,
        )

        if item is None:
            raise LookupError("Catalogue item not found.")

        vendor = self.vendor_repository.get_by_id(
            payload.vendor_id,
            organization_id,
        )

        if vendor is None:
            raise LookupError("Supplier not found.")

        existing = self.repository.get_offering_by_vendor_and_item(
            payload.vendor_id,
            catalogue_item_id,
            organization_id,
        )

        if existing:
            raise ValueError(
                "This supplier already has an offering for this item."
            )

        offering = VendorCatalogueItem(
            organization_id=organization_id,
            vendor_id=payload.vendor_id,
            catalogue_item_id=catalogue_item_id,
            supplier_sku=payload.supplier_sku,
            unit_price=payload.unit_price,
            currency_code=payload.currency_code,
            minimum_order_quantity=payload.minimum_order_quantity,
            lead_time_days=payload.lead_time_days,
            is_preferred=payload.is_preferred,
        )

        return self.repository.create_offering(offering)

    def get_offering(
        self,
        offering_id: UUID,
        organization_id: UUID,
    ) -> VendorCatalogueItem | None:
        return self.repository.get_offering_by_id(
            offering_id,
            organization_id,
        )

    def list_offerings(
        self,
        catalogue_item_id: UUID,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[VendorCatalogueItem] | None:
        item = self.repository.get_item_by_id(
            catalogue_item_id,
            organization_id,
        )

        if item is None:
            return None

        return self.repository.list_offerings_by_item(
            catalogue_item_id,
            organization_id,
            skip,
            limit,
        )

    def update_offering(
        self,
        offering_id: UUID,
        organization_id: UUID,
        payload: VendorCatalogueItemUpdate,
    ) -> VendorCatalogueItem | None:
        offering = self.repository.get_offering_by_id(
            offering_id,
            organization_id,
        )

        if offering is None:
            return None

        updates = payload.model_dump(exclude_unset=True)

        for field, value in updates.items():
            setattr(offering, field, value)

        return self.repository.update_offering(offering)
