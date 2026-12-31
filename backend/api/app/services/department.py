
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.department import Department
from app.repositories.department import DepartmentRepository
from app.schemas.department import DepartmentCreate, DepartmentUpdate


class DepartmentService:
    def __init__(self, db: Session):
        self.repository = DepartmentRepository(db)

    def create_department(
        self,
        payload: DepartmentCreate,
        organization_id: UUID,
    ) -> Department:
        name = payload.name.strip()
        code = payload.code.strip().upper()

        if self.repository.get_by_name(name, organization_id):
            raise ValueError("Department with this name already exists.")

        if self.repository.get_by_code(code, organization_id):
            raise ValueError("Department with this code already exists.")

        department = Department(
            organization_id=organization_id,
            name=name,
            code=code,
            description=payload.description,
        )

        return self.repository.create(department)

    def get_department(
        self,
        department_id: UUID,
        organization_id: UUID,
    ) -> Department | None:
        return self.repository.get_by_id(
            department_id,
            organization_id,
        )

    def list_departments(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[Department]:
        return self.repository.list_by_organization(
            organization_id,
            skip,
            limit,
        )

    def update_department(
        self,
        department_id: UUID,
        organization_id: UUID,
        payload: DepartmentUpdate,
    ) -> Department | None:
        department = self.repository.get_by_id(
            department_id,
            organization_id,
        )

        if department is None:
            return None

        updates = payload.model_dump(exclude_unset=True)

        if "name" in updates and updates["name"] is not None:
            new_name = updates["name"].strip()

            existing = self.repository.get_by_name(
                new_name,
                organization_id,
            )

            if existing and existing.id != department.id:
                raise ValueError("Department with this name already exists.")

            department.name = new_name

        if "code" in updates and updates["code"] is not None:
            new_code = updates["code"].strip().upper()

            existing = self.repository.get_by_code(
                new_code,
                organization_id,
            )

            if existing and existing.id != department.id:
                raise ValueError("Department with this code already exists.")

            department.code = new_code

        for field in ("description", "is_active"):
            if field in updates:
                setattr(department, field, updates[field])

        return self.repository.update(department)
