import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import Base, get_db
from app.core.security import hash_password, decode_access_token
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


def create_user(
    db,
    *,
    email="qa@example.com",
    password="CorrectPassword123!",
    organization_slug="acme",
    organization_active=True,
    user_active=True,
    role="admin",
):
    organization = Organization(
        name=f"Organization {organization_slug}",
        slug=organization_slug,
        is_active=organization_active,
    )
    db.add(organization)
    db.flush()

    user = User(
        organization_id=organization.id,
        email=email,
        full_name="QA User",
        password_hash=hash_password(password),
        role=role,
        is_active=user_active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return user


def login(client, email, password, organization_slug="acme"):
    return client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
            "organization_slug": organization_slug,
        },
    )


def test_login_success_returns_access_token(client, db_session):
    user = create_user(db_session)

    response = login(
        client,
        user.email,
        "CorrectPassword123!",
    )

    assert response.status_code == 200

    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]

    payload = decode_access_token(body["access_token"])
    assert payload["sub"] == str(user.id)
    assert payload["org_id"] == str(user.organization_id)
    assert payload["role"] == "admin"


def test_login_rejects_wrong_password(client, db_session):
    create_user(db_session)

    response = login(
        client,
        "qa@example.com",
        "WrongPassword123!",
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_login_rejects_unknown_user(client):
    response = login(
        client,
        "unknown@example.com",
        "SomePassword123!",
    )

    assert response.status_code == 401


def test_login_rejects_inactive_user(client, db_session):
    create_user(db_session, user_active=False)

    response = login(
        client,
        "qa@example.com",
        "CorrectPassword123!",
    )

    assert response.status_code == 403


def test_login_rejects_missing_fields(client):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "qa@example.com"},
    )

    assert response.status_code == 422


def test_login_rejects_wrong_organization(client, db_session):
    create_user(db_session)

    response = login(
        client,
        "qa@example.com",
        "CorrectPassword123!",
        organization_slug="another-company",
    )

    assert response.status_code == 401


def test_login_rejects_inactive_organization(client, db_session):
    create_user(db_session, organization_active=False)

    response = login(
        client,
        "qa@example.com",
        "CorrectPassword123!",
    )

    assert response.status_code == 401


def test_duplicate_emails_are_scoped_to_organization(client, db_session):
    first_user = create_user(
        db_session,
        email="shared@example.com",
        organization_slug="company-a",
        password="FirstPassword123!",
    )

    second_user = create_user(
        db_session,
        email="shared@example.com",
        organization_slug="company-b",
        password="SecondPassword123!",
    )

    response = login(
        client,
        "shared@example.com",
        "SecondPassword123!",
        organization_slug="company-b",
    )

    assert response.status_code == 200

    payload = decode_access_token(response.json()["access_token"])
    assert payload["sub"] == str(second_user.id)
    assert payload["sub"] != str(first_user.id)
