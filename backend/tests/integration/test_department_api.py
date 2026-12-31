
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.core.db import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models.organization import Organization
from app.models.user import User


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(db_session):
    def override_database():
        yield db_session

    app.dependency_overrides[get_db] = override_database

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def organization(db_session):
    org = Organization(
        name="Acme Technologies",
        slug="acme",
        is_active=True,
    )
    db_session.add(org)
    db_session.commit()
    db_session.refresh(org)
    return org


@pytest.fixture
def another_organization(db_session):
    org = Organization(
        name="Globex Corporation",
        slug="globex",
        is_active=True,
    )
    db_session.add(org)
    db_session.commit()
    db_session.refresh(org)
    return org


@pytest.fixture
def admin(db_session, organization):
    user = User(
        organization_id=organization.id,
        email="admin@acme.com",
        full_name="Acme Admin",
        password_hash=hash_password("CorrectPassword123!"),
        role="admin",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def member(db_session, organization):
    user = User(
        organization_id=organization.id,
        email="member@acme.com",
        full_name="Acme Member",
        password_hash=hash_password("CorrectPassword123!"),
        role="member",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def another_org_admin(db_session, another_organization):
    user = User(
        organization_id=another_organization.id,
        email="admin@globex.com",
        full_name="Globex Admin",
        password_hash=hash_password("CorrectPassword123!"),
        role="admin",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def login_headers(client, user, organization_slug):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": user.email,
            "password": "CorrectPassword123!",
            "organization_slug": organization_slug,
        },
    )

    assert response.status_code == 200

    token = response.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(client, admin):
    return login_headers(client, admin, "acme")


@pytest.fixture
def member_headers(client, member):
    return login_headers(client, member, "acme")


@pytest.fixture
def another_org_headers(client, another_org_admin):
    return login_headers(client, another_org_admin, "globex")


def create_department(
    client,
    headers,
    name="Engineering",
    code="ENG",
):
    return client.post(
        "/api/v1/departments",
        headers=headers,
        json={
            "name": name,
            "code": code,
            "description": "Department for testing",
        },
    )


# Authentication and authorization


def test_department_list_requires_authentication(client):
    response = client.get("/api/v1/departments")

    assert response.status_code == 401


def test_admin_can_create_department(client, admin_headers):
    response = create_department(client, admin_headers)

    assert response.status_code == 201

    body = response.json()

    assert body["name"] == "Engineering"
    assert body["code"] == "ENG"
    assert body["is_active"] is True
    assert body["organization_id"] is not None


def test_member_cannot_create_department(client, member_headers):
    response = create_department(client, member_headers)

    assert response.status_code == 403


def test_member_can_list_departments(
    client,
    admin_headers,
    member_headers,
):
    create_department(client, admin_headers)

    response = client.get(
        "/api/v1/departments",
        headers=member_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_member_cannot_update_department(
    client,
    admin_headers,
    member_headers,
):
    created = create_department(client, admin_headers)
    department_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/departments/{department_id}",
        headers=member_headers,
        json={"name": "Updated Engineering"},
    )

    assert response.status_code == 403


# Department CRUD


def test_admin_can_get_department(client, admin_headers):
    created = create_department(client, admin_headers)
    department_id = created.json()["id"]

    response = client.get(
        f"/api/v1/departments/{department_id}",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == department_id


def test_admin_can_update_department(client, admin_headers):
    created = create_department(client, admin_headers)
    department_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/departments/{department_id}",
        headers=admin_headers,
        json={
            "name": "Product Engineering",
            "description": "Product development team",
        },
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Product Engineering"
    assert response.json()["description"] == "Product development team"


def test_admin_can_deactivate_department(client, admin_headers):
    created = create_department(client, admin_headers)
    department_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/departments/{department_id}",
        headers=admin_headers,
        json={"is_active": False},
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False


def test_department_list_supports_pagination(
    client,
    admin_headers,
):
    create_department(client, admin_headers, "Engineering", "ENG")
    create_department(client, admin_headers, "Finance", "FIN")
    create_department(client, admin_headers, "Operations", "OPS")

    all_response = client.get(
        "/api/v1/departments?skip=0&limit=50",
        headers=admin_headers,
    )

    page_response = client.get(
        "/api/v1/departments?skip=1&limit=1",
        headers=admin_headers,
    )

    assert all_response.status_code == 200
    assert page_response.status_code == 200
    assert len(all_response.json()) == 3
    assert page_response.json() == all_response.json()[1:2]


# Validation and tenant isolation


def test_duplicate_department_name_returns_conflict(
    client,
    admin_headers,
):
    create_department(client, admin_headers)

    response = create_department(
        client,
        admin_headers,
        name="Engineering",
        code="ENG2",
    )

    assert response.status_code == 409


def test_duplicate_department_code_returns_conflict(
    client,
    admin_headers,
):
    create_department(client, admin_headers)

    response = create_department(
        client,
        admin_headers,
        name="Engineering Two",
        code="ENG",
    )

    assert response.status_code == 409


def test_department_isolation_between_organizations(
    client,
    admin_headers,
    another_org_headers,
):
    created = create_department(client, admin_headers)
    department_id = created.json()["id"]

    list_response = client.get(
        "/api/v1/departments",
        headers=another_org_headers,
    )

    get_response = client.get(
        f"/api/v1/departments/{department_id}",
        headers=another_org_headers,
    )

    assert list_response.status_code == 200
    assert list_response.json() == []
    assert get_response.status_code == 404


def test_same_department_code_allowed_in_different_organizations(
    client,
    admin_headers,
    another_org_headers,
):
    first = create_department(
        client,
        admin_headers,
        name="Engineering",
        code="ENG",
    )

    second = create_department(
        client,
        another_org_headers,
        name="Engineering",
        code="ENG",
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert (
        first.json()["organization_id"]
        != second.json()["organization_id"]
    )


def test_nonexistent_department_returns_404(
    client,
    admin_headers,
):
    from uuid import uuid4

    response = client.get(
        f"/api/v1/departments/{uuid4()}",
        headers=admin_headers,
    )

    assert response.status_code == 404


def test_invalid_pagination_returns_422(client, admin_headers):
    response = client.get(
        "/api/v1/departments?skip=-1",
        headers=admin_headers,
    )

    assert response.status_code == 422
