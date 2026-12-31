
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.core.db import Base
from app.models.organization import Organization
from app.models.department import Department
from app.schemas.department import DepartmentCreate, DepartmentUpdate
from app.services.department import DepartmentService


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def organization(db_session):
    org = Organization(
        name="Acme Technologies",
        slug="acme-technologies",
        is_active=True,
    )
    db_session.add(org)
    db_session.commit()
    db_session.refresh(org)
    return org


@pytest.fixture
def second_organization(db_session):
    org = Organization(
        name="Beta Technologies",
        slug="beta-technologies",
        is_active=True,
    )
    db_session.add(org)
    db_session.commit()
    db_session.refresh(org)
    return org


@pytest.fixture
def service(db_session):
    return DepartmentService(db_session)


def create_department(service, organization):
    return service.create_department(
        DepartmentCreate(
            name="Finance",
            code="FIN",
            description="Finance and accounting department",
        ),
        organization.id,
    )


# Department Service Tests


def test_create_department(service, organization):
    department = create_department(service, organization)

    assert department.id is not None
    assert department.organization_id == organization.id
    assert department.name == "Finance"
    assert department.code == "FIN"
    assert department.description == "Finance and accounting department"
    assert department.is_active is True


def test_create_department_normalizes_name_and_code(
    service,
    organization,
):
    department = service.create_department(
        DepartmentCreate(
            name="  Human Resources  ",
            code="  hr  ",
        ),
        organization.id,
    )

    assert department.name == "Human Resources"
    assert department.code == "HR"


def test_create_department_rejects_duplicate_name(
    service,
    organization,
):
    create_department(service, organization)

    with pytest.raises(
        ValueError,
        match="Department with this name already exists",
    ):
        service.create_department(
            DepartmentCreate(
                name="Finance",
                code="FIN2",
            ),
            organization.id,
        )


def test_create_department_rejects_duplicate_code(
    service,
    organization,
):
    create_department(service, organization)

    with pytest.raises(
        ValueError,
        match="Department with this code already exists",
    ):
        service.create_department(
            DepartmentCreate(
                name="Accounting",
                code="fin",
            ),
            organization.id,
        )


def test_same_department_name_allowed_in_another_organization(
    service,
    organization,
    second_organization,
):
    create_department(service, organization)

    department = service.create_department(
        DepartmentCreate(
            name="Finance",
            code="FIN",
        ),
        second_organization.id,
    )

    assert department.organization_id == second_organization.id


def test_get_department(service, organization):
    created = create_department(service, organization)

    result = service.get_department(
        created.id,
        organization.id,
    )

    assert result is not None
    assert result.id == created.id


def test_department_not_accessible_from_another_organization(
    service,
    organization,
    second_organization,
):
    created = create_department(service, organization)

    result = service.get_department(
        created.id,
        second_organization.id,
    )

    assert result is None


def test_list_departments(service, organization):
    create_department(service, organization)

    results = service.list_departments(organization.id)

    assert len(results) == 1
    assert results[0].name == "Finance"


def test_update_department_name_and_code(service, organization):
    department = create_department(service, organization)

    updated = service.update_department(
        department.id,
        organization.id,
        DepartmentUpdate(
            name="Accounts",
            code="ACC",
        ),
    )

    assert updated is not None
    assert updated.name == "Accounts"
    assert updated.code == "ACC"


def test_update_department_normalizes_code(service, organization):
    department = create_department(service, organization)

    updated = service.update_department(
        department.id,
        organization.id,
        DepartmentUpdate(code="  hr  "),
    )

    assert updated is not None
    assert updated.code == "HR"


def test_update_department_rejects_duplicate_name(
    service,
    organization,
):
    create_department(service, organization)

    second = service.create_department(
        DepartmentCreate(
            name="Engineering",
            code="ENG",
        ),
        organization.id,
    )

    with pytest.raises(
        ValueError,
        match="Department with this name already exists",
    ):
        service.update_department(
            second.id,
            organization.id,
            DepartmentUpdate(name="Finance"),
        )


def test_update_department_rejects_duplicate_code(
    service,
    organization,
):
    create_department(service, organization)

    second = service.create_department(
        DepartmentCreate(
            name="Engineering",
            code="ENG",
        ),
        organization.id,
    )

    with pytest.raises(
        ValueError,
        match="Department with this code already exists",
    ):
        service.update_department(
            second.id,
            organization.id,
            DepartmentUpdate(code="FIN"),
        )


def test_update_department_allows_unchanged_name_and_code(
    service,
    organization,
):
    department = create_department(service, organization)

    updated = service.update_department(
        department.id,
        organization.id,
        DepartmentUpdate(
            name="Finance",
            code="FIN",
        ),
    )

    assert updated is not None
    assert updated.name == "Finance"
    assert updated.code == "FIN"


def test_update_department_supports_partial_updates(
    service,
    organization,
):
    department = create_department(service, organization)

    updated = service.update_department(
        department.id,
        organization.id,
        DepartmentUpdate(
            description="Updated finance department",
        ),
    )

    assert updated is not None
    assert updated.name == "Finance"
    assert updated.code == "FIN"
    assert updated.description == "Updated finance department"


def test_deactivate_department(service, organization):
    department = create_department(service, organization)

    updated = service.update_department(
        department.id,
        organization.id,
        DepartmentUpdate(is_active=False),
    )

    assert updated is not None
    assert updated.is_active is False


def test_update_department_from_another_organization_returns_none(
    service,
    organization,
    second_organization,
):
    department = create_department(service, organization)

    result = service.update_department(
        department.id,
        second_organization.id,
        DepartmentUpdate(name="Unauthorized"),
    )

    assert result is None


def test_get_nonexistent_department_returns_none(
    service,
    organization,
):
    import uuid

    result = service.get_department(
        uuid.uuid4(),
        organization.id,
    )

    assert result is None


def test_update_nonexistent_department_returns_none(
    service,
    organization,
):
    import uuid

    result = service.update_department(
        uuid.uuid4(),
        organization.id,
        DepartmentUpdate(name="Unknown"),
    )

    assert result is None


def test_create_department_with_description_omitted(
    service,
    organization,
):
    department = service.create_department(
        DepartmentCreate(
            name="Operations",
            code="OPS",
        ),
        organization.id,
    )

    assert department.description is None
