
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


def create_user(db_session, organization, role="admin"):
    user = User(
        organization_id=organization.id,
        email=f"{role}@example.com",
        full_name=f"Test {role.title()}",
        password_hash=hash_password("TestPassword123!"),
        role=role,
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


def test_admin_can_create_organization(client, db_session, organization):
    admin = create_user(db_session, organization)

    response = client.post(
        "/api/v1/organizations",
        json={
            "name": "New Company",
            "slug": "new-company",
        },
        headers=auth_headers(admin),
    )

    assert response.status_code == 201
    assert response.json()["name"] == "New Company"
    assert response.json()["slug"] == "new-company"


def test_duplicate_organization_slug_returns_conflict(
    client, db_session, organization
):
    admin = create_user(db_session, organization)

    response = client.post(
        "/api/v1/organizations",
        json={
            "name": "Duplicate Company",
            "slug": "acme-technologies",
        },
        headers=auth_headers(admin),
    )

    assert response.status_code == 409


def test_user_can_view_own_organization(client, db_session, organization):
    user = create_user(db_session, organization)

    response = client.get(
        "/api/v1/organizations/me",
        headers=auth_headers(user),
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(organization.id)
    assert response.json()["name"] == organization.name


def test_user_can_update_own_organization(client, db_session, organization):
    user = create_user(db_session, organization)

    response = client.patch(
        "/api/v1/organizations/me",
        json={"name": "Updated Company"},
        headers=auth_headers(user),
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Company"


def test_member_cannot_create_organization(client, db_session, organization):
    member = create_user(db_session, organization, role="member")

    response = client.post(
        "/api/v1/organizations",
        json={
            "name": "Restricted Company",
            "slug": "restricted-company",
        },
        headers=auth_headers(member),
    )

    assert response.status_code == 403
