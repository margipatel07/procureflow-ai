
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import Base, get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.organization import Organization
from app.models.user import User
from app.models.vendor import Vendor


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
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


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


def create_user(db_session, organization, email):
    user = User(
        organization_id=organization.id,
        email=email,
        full_name="Test Admin",
        password_hash=hash_password("TestPassword123!"),
        role="admin",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def auth_headers(user):
    token = create_access_token(
        subject=str(user.id),
        extra_claims={
            "org_id": str(user.organization_id),
            "role": user.role,
        },
    )
    return {"Authorization": f"Bearer {token}"}


def test_user_can_create_vendor(
    client, db_session, organization
):
    user = create_user(
        db_session, organization, "admin1@example.com"
    )

    response = client.post(
        "/api/v1/vendors",
        json={
            "name": "ABC Supplies",
            "contact_email": "contact@abc.com",
            "phone": "9876543210",
            "gst_or_tax_id": "GST123456",
        },
        headers=auth_headers(user),
    )

    assert response.status_code == 201
    assert response.json()["name"] == "ABC Supplies"
    assert response.json()["organization_id"] == str(organization.id)


def test_user_can_list_vendors(
    client, db_session, organization
):
    user = create_user(
        db_session, organization, "admin2@example.com"
    )

    client.post(
        "/api/v1/vendors",
        json={"name": "ABC Supplies"},
        headers=auth_headers(user),
    )

    response = client.get(
        "/api/v1/vendors",
        headers=auth_headers(user),
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["name"] == "ABC Supplies"


def test_user_can_get_vendor_details(
    client, db_session, organization
):
    user = create_user(
        db_session, organization, "admin3@example.com"
    )

    create_response = client.post(
        "/api/v1/vendors",
        json={"name": "XYZ Traders"},
        headers=auth_headers(user),
    )

    vendor_id = create_response.json()["id"]

    response = client.get(
        f"/api/v1/vendors/{vendor_id}",
        headers=auth_headers(user),
    )

    assert response.status_code == 200
    assert response.json()["name"] == "XYZ Traders"


def test_user_can_update_vendor(
    client, db_session, organization
):
    user = create_user(
        db_session, organization, "admin4@example.com"
    )

    create_response = client.post(
        "/api/v1/vendors",
        json={"name": "Old Supplier"},
        headers=auth_headers(user),
    )

    vendor_id = create_response.json()["id"]

    response = client.patch(
        f"/api/v1/vendors/{vendor_id}",
        json={"name": "Updated Supplier"},
        headers=auth_headers(user),
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Supplier"


def test_duplicate_vendor_returns_conflict(
    client, db_session, organization
):
    user = create_user(
        db_session, organization, "admin5@example.com"
    )

    headers = auth_headers(user)
    payload = {"name": "Duplicate Supplier"}

    first_response = client.post(
        "/api/v1/vendors",
        json=payload,
        headers=headers,
    )

    second_response = client.post(
        "/api/v1/vendors",
        json=payload,
        headers=headers,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409


def test_user_cannot_access_another_organizations_vendor(
    client, db_session, organization, second_organization
):
    first_user = create_user(
        db_session, organization, "first@example.com"
    )
    second_user = create_user(
        db_session, second_organization, "second@example.com"
    )

    create_response = client.post(
        "/api/v1/vendors",
        json={"name": "Private Supplier"},
        headers=auth_headers(first_user),
    )

    vendor_id = create_response.json()["id"]

    response = client.get(
        f"/api/v1/vendors/{vendor_id}",
        headers=auth_headers(second_user),
    )

    assert response.status_code == 404


def test_vendor_list_only_shows_own_organization(
    client, db_session, organization, second_organization
):
    first_user = create_user(
        db_session, organization, "first2@example.com"
    )
    second_user = create_user(
        db_session, second_organization, "second2@example.com"
    )

    client.post(
        "/api/v1/vendors",
        json={"name": "First Organization Supplier"},
        headers=auth_headers(first_user),
    )

    client.post(
        "/api/v1/vendors",
        json={"name": "Second Organization Supplier"},
        headers=auth_headers(second_user),
    )

    response = client.get(
        "/api/v1/vendors",
        headers=auth_headers(first_user),
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["name"] == "First Organization Supplier"
