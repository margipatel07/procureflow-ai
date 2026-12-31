
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.department import Department


class DepartmentRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, department: Department) -> Department:
        self.db.add(department)
        self.db.commit()
        self.db.refresh(department)
        return department

    def get_by_id(
        self,
        department_id: UUID,
        organization_id: UUID,
    ) -> Department | None:
        return (
            self.db.query(Department)
            .filter(
                Department.id == department_id,
                Department.organization_id == organization_id,
            )
            .first()
        )

    def get_by_name(
        self,
        name: str,
        organization_id: UUID,
    ) -> Department | None:
        return (
            self.db.query(Department)
            .filter(
                Department.name == name,
                Department.organization_id == organization_id,
            )
            .first()
        )

    def get_by_code(
        self,
        code: str,
        organization_id: UUID,
    ) -> Department | None:
        return (
            self.db.query(Department)
            .filter(
                Department.code == code,
                Department.organization_id == organization_id,
            )
            .first()
        )

    def list_by_organization(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[Department]:
        return (
            self.db.query(Department)
            .filter(Department.organization_id == organization_id)
            .order_by(
                Department.created_at.desc(),
                Department.id.desc(),
            )
            .offset(skip)
            .limit(limit)
            .all()
        )

    def update(self, department: Department) -> Department:
        self.db.add(department)
        self.db.commit()
        self.db.refresh(department)
        return department
