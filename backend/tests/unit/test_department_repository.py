
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.core.db import Base
from app.models.organization import Organization
from app.models.department import Department
from app.repositories.department import DepartmentRepository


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


def create_department(db_session, organization):
    department = Department(
        organization_id=organization.id,
        name="Finance",
        code="FIN",
        description="Finance and accounting department",
    )

    repository = DepartmentRepository(db_session)
    return repository.create(department)


# Department Repository Tests


def test_create_and_get_department(db_session, organization):
    repository = DepartmentRepository(db_session)

    created = create_department(db_session, organization)

    result = repository.get_by_id(
        created.id,
        organization.id,
    )

    assert result is not None
    assert result.name == "Finance"
    assert result.code == "FIN"


def test_get_department_by_name(db_session, organization):
    repository = DepartmentRepository(db_session)

    create_department(db_session, organization)

    result = repository.get_by_name(
        "Finance",
        organization.id,
    )

    assert result is not None
    assert result.code == "FIN"


def test_get_department_by_code(db_session, organization):
    repository = DepartmentRepository(db_session)

    create_department(db_session, organization)

    result = repository.get_by_code(
        "FIN",
        organization.id,
    )

    assert result is not None
    assert result.name == "Finance"


def test_department_cannot_be_accessed_by_another_organization(
    db_session,
    organization,
    second_organization,
):
    repository = DepartmentRepository(db_session)

    created = create_department(db_session, organization)

    result = repository.get_by_id(
        created.id,
        second_organization.id,
    )

    assert result is None


def test_department_name_lookup_is_organization_scoped(
    db_session,
    organization,
    second_organization,
):
    repository = DepartmentRepository(db_session)

    create_department(db_session, organization)

    result = repository.get_by_name(
        "Finance",
        second_organization.id,
    )

    assert result is None


def test_department_code_lookup_is_organization_scoped(
    db_session,
    organization,
    second_organization,
):
    repository = DepartmentRepository(db_session)

    create_department(db_session, organization)

    result = repository.get_by_code(
        "FIN",
        second_organization.id,
    )

    assert result is None


def test_list_departments_by_organization(db_session, organization):
    repository = DepartmentRepository(db_session)

    create_department(db_session, organization)

    results = repository.list_by_organization(organization.id)

    assert len(results) == 1
    assert results[0].name == "Finance"


def test_list_departments_excludes_other_organizations(
    db_session,
    organization,
    second_organization,
):
    repository = DepartmentRepository(db_session)

    create_department(db_session, organization)

    other_department = Department(
        organization_id=second_organization.id,
        name="Finance",
        code="FIN",
    )
    repository.create(other_department)

    results = repository.list_by_organization(organization.id)

    assert len(results) == 1
    assert results[0].organization_id == organization.id


def test_list_departments_supports_pagination(db_session, organization):
    repository = DepartmentRepository(db_session)

    create_department(db_session, organization)

    second = Department(
        organization_id=organization.id,
        name="Engineering",
        code="ENG",
    )
    repository.create(second)

    all_results = repository.list_by_organization(
        organization.id,
        limit=2,
    )

    paginated_results = repository.list_by_organization(
        organization.id,
        skip=1,
        limit=1,
    )

    assert len(all_results) == 2
    assert len(paginated_results) == 1
    assert paginated_results[0].id == all_results[1].id


def test_update_department(db_session, organization):
    repository = DepartmentRepository(db_session)

    created = create_department(db_session, organization)

    created.name = "Accounts"
    created.code = "ACC"

    updated = repository.update(created)

    assert updated.name == "Accounts"
    assert updated.code == "ACC"
