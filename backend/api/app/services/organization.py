
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.organization import Organization
from app.repositories.organization import OrganizationRepository
from app.schemas.organization import OrganizationCreate, OrganizationUpdate


class OrganizationService:
    def __init__(self, db: Session):
        self.repository = OrganizationRepository(db)

    def create_organization(
        self, payload: OrganizationCreate
    ) -> Organization:
        existing = self.repository.get_by_slug(payload.slug)

        if existing:
            raise ValueError("Organization slug already exists.")

        organization = Organization(
            name=payload.name.strip(),
            slug=payload.slug.strip().lower(),
        )

        return self.repository.create(organization)

    def get_organization(self, organization_id: UUID) -> Organization | None:
        return self.repository.get_by_id(organization_id)

    def update_organization(
        self,
        organization_id: UUID,
        payload: OrganizationUpdate,
    ) -> Organization | None:
        organization = self.repository.get_by_id(organization_id)

        if organization is None:
            return None

        updates = payload.model_dump(exclude_unset=True)

        if "name" in updates and updates["name"] is not None:
            organization.name = updates["name"].strip()

        if "slug" in updates and updates["slug"] is not None:
            new_slug = updates["slug"].strip().lower()
            existing = self.repository.get_by_slug(new_slug)

            if existing and existing.id != organization.id:
                raise ValueError("Organization slug already exists.")

            organization.slug = new_slug

        if "is_active" in updates and updates["is_active"] is not None:
            organization.is_active = updates["is_active"]

        return self.repository.update(organization)
