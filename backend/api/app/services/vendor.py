
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.vendor import Vendor
from app.repositories.vendor import VendorRepository
from app.schemas.vendor import VendorCreate, VendorUpdate


class VendorService:
    def __init__(self, db: Session):
        self.repository = VendorRepository(db)

    def create_vendor(
        self,
        payload: VendorCreate,
        organization_id: UUID,
    ) -> Vendor:
        name = payload.name.strip()

        if self.repository.get_by_name(name, organization_id):
            raise ValueError("Supplier with this name already exists.")

        vendor = Vendor(
            organization_id=organization_id,
            name=name,
            contact_email=payload.contact_email,
            phone=payload.phone,
            gst_or_tax_id=payload.gst_or_tax_id,
        )

        return self.repository.create(vendor)

    def get_vendor(
        self,
        vendor_id: UUID,
        organization_id: UUID,
    ) -> Vendor | None:
        return self.repository.get_by_id(vendor_id, organization_id)

    def list_vendors(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[Vendor]:
        return self.repository.list_by_organization(
            organization_id,
            skip,
            limit,
        )

    def update_vendor(
        self,
        vendor_id: UUID,
        organization_id: UUID,
        payload: VendorUpdate,
    ) -> Vendor | None:
        vendor = self.repository.get_by_id(
            vendor_id,
            organization_id,
        )

        if vendor is None:
            return None

        updates = payload.model_dump(exclude_unset=True)

        if "name" in updates and updates["name"] is not None:
            new_name = updates["name"].strip()

            existing = self.repository.get_by_name(
                new_name,
                organization_id,
            )

            if existing and existing.id != vendor.id:
                raise ValueError("Supplier with this name already exists.")

            vendor.name = new_name

        for field in (
            "contact_email",
            "phone",
            "gst_or_tax_id",
            "is_active",
        ):
            if field in updates:
                setattr(vendor, field, updates[field])

        return self.repository.update(vendor)
