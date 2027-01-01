
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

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
from app.models.department import Department
from app.models.budget import Budget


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
def department(db_session, organization):
    department = Department(
        organization_id=organization.id,
        name="Administration",
        code="ADMIN",
        description="Administration department",
        is_active=True,
    )
    db_session.add(department)
    db_session.commit()
    db_session.refresh(department)
    return department


@pytest.fixture
def budget(db_session, organization, department):
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()

    if today.month >= 4:
        financial_year_start = today.replace(
            month=4,
            day=1,
        )
        financial_year_end = today.replace(
            year=today.year + 1,
            month=3,
            day=31,
        )
    else:
        financial_year_start = today.replace(
            year=today.year - 1,
            month=4,
            day=1,
        )
        financial_year_end = today.replace(
            month=3,
            day=31,
        )

    budget = Budget(
        organization_id=organization.id,
        department_id=department.id,
        financial_year_start=financial_year_start,
        financial_year_end=financial_year_end,
        currency_code="INR",
        total_allocated=Decimal("100000.00"),
        total_reserved=Decimal("0.00"),
        total_consumed=Decimal("0.00"),
        is_active=True,
    )

    db_session.add(budget)
    db_session.commit()
    db_session.refresh(budget)

    return budget


@pytest.fixture
def requester(db_session, organization):
    user = User(
        organization_id=organization.id,
        email="requester@acme.com",
        full_name="Test Requester",
        password_hash=hash_password("CorrectPassword123!"),
        role="admin",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def another_requester(db_session, organization):
    user = User(
        organization_id=organization.id,
        email="another@acme.com",
        full_name="Another Requester",
        password_hash=hash_password("CorrectPassword123!"),
        role="member",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def auth_headers(client, requester):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": requester.email,
            "password": "CorrectPassword123!",
            "organization_slug": "acme",
        },
    )

    assert response.status_code == 200

    token = response.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


def login_headers(client, user):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": user.email,
            "password": "CorrectPassword123!",
            "organization_slug": "acme",
        },
    )

    assert response.status_code == 200

    return {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }


def create_requisition(
    client,
    headers,
    department_id=None,
):
    payload = {
        "title": "Office Equipment",
        "description": "Equipment for employees",
        "justification": "New employee onboarding",
        "currency_code": "INR",
    }

    if department_id is not None:
        payload["department_id"] = str(department_id)

    return client.post(
        "/api/v1/requisitions",
        headers=headers,
        json=payload,
    )


def create_item(client, headers, requisition_id):
    return client.post(
        f"/api/v1/requisitions/{requisition_id}/items",
        headers=headers,
        json={
            "item_name": "Office Chair",
            "category": "Office Supplies",
            "quantity": "2.000",
            "unit_of_measure": "unit",
            "estimated_unit_price": "100.00",
            "tax_rate": "18.00",
        },
    )


# Authentication Tests


def test_requisition_api_requires_authentication(client):
    response = client.get("/api/v1/requisitions")

    assert response.status_code == 401


# Requisition API Tests


def test_create_requisition(client, auth_headers):
    response = create_requisition(client, auth_headers)

    assert response.status_code == 201

    body = response.json()

    assert body["title"] == "Office Equipment"
    assert body["status"] == "draft"
    assert body["currency_code"] == "INR"
    assert body["requisition_number"].startswith("REQ-")


def test_list_requisitions(client, auth_headers):
    create_requisition(client, auth_headers)

    response = client.get(
        "/api/v1/requisitions",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["title"] == "Office Equipment"


def test_get_requisition_with_items(client, auth_headers):
    created = create_requisition(client, auth_headers)
    requisition_id = created.json()["id"]

    create_item(client, auth_headers, requisition_id)

    response = client.get(
        f"/api/v1/requisitions/{requisition_id}",
        headers=auth_headers,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["title"] == "Office Equipment"
    assert len(body["items"]) == 1
    assert body["items"][0]["item_name"] == "Office Chair"


def test_requester_cannot_access_another_requesters_requisition(
    client,
    auth_headers,
    another_requester,
):
    created = create_requisition(client, auth_headers)
    requisition_id = created.json()["id"]

    another_headers = login_headers(client, another_requester)

    response = client.get(
        f"/api/v1/requisitions/{requisition_id}",
        headers=another_headers,
    )

    assert response.status_code == 404


def test_update_draft_requisition(client, auth_headers):
    created = create_requisition(client, auth_headers)
    requisition_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/requisitions/{requisition_id}",
        headers=auth_headers,
        json={"title": "Updated Equipment Request"},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Updated Equipment Request"


def test_delete_draft_requisition(client, auth_headers):
    created = create_requisition(client, auth_headers)
    requisition_id = created.json()["id"]

    response = client.delete(
        f"/api/v1/requisitions/{requisition_id}",
        headers=auth_headers,
    )

    assert response.status_code == 204

    get_response = client.get(
        f"/api/v1/requisitions/{requisition_id}",
        headers=auth_headers,
    )

    assert get_response.status_code == 404


# Requisition Item API Tests


def test_add_item_and_calculate_total(client, auth_headers):
    created = create_requisition(client, auth_headers)
    requisition_id = created.json()["id"]

    item_response = create_item(
        client,
        auth_headers,
        requisition_id,
    )

    assert item_response.status_code == 201
    assert item_response.json()["item_name"] == "Office Chair"

    response = client.get(
        f"/api/v1/requisitions/{requisition_id}",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["estimated_total"] == "236.00"


def test_update_requisition_item(client, auth_headers):
    created = create_requisition(client, auth_headers)
    requisition_id = created.json()["id"]

    item_response = create_item(
        client,
        auth_headers,
        requisition_id,
    )

    item_id = item_response.json()["id"]

    response = client.patch(
        f"/api/v1/requisitions/{requisition_id}/items/{item_id}",
        headers=auth_headers,
        json={"quantity": "3.000"},
    )

    assert response.status_code == 200
    assert response.json()["quantity"] == "3.000"


def test_delete_requisition_item(client, auth_headers):
    created = create_requisition(client, auth_headers)
    requisition_id = created.json()["id"]

    item_response = create_item(
        client,
        auth_headers,
        requisition_id,
    )

    item_id = item_response.json()["id"]

    response = client.delete(
        f"/api/v1/requisitions/{requisition_id}/items/{item_id}",
        headers=auth_headers,
    )

    assert response.status_code == 204


# Submission Tests


def test_cannot_submit_empty_requisition(
    client,
    auth_headers,
    department,
    budget,
):
    created = create_requisition(
        client,
        auth_headers,
        department_id=department.id,
    )
    requisition_id = created.json()["id"]

    response = client.post(
        f"/api/v1/requisitions/{requisition_id}/submit",
        headers=auth_headers,
    )

    assert response.status_code == 409


def test_submit_requisition_with_items(
    client,
    auth_headers,
    department,
    budget,
):
    created = create_requisition(
        client,
        auth_headers,
        department_id=department.id,
    )
    requisition_id = created.json()["id"]

    item_response = create_item(
        client,
        auth_headers,
        requisition_id,
    )
    assert item_response.status_code == 201

    response = client.post(
        f"/api/v1/requisitions/{requisition_id}/submit",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "submitted"
    assert response.json()["submitted_at"] is not None


def test_submitted_requisition_cannot_be_modified(
    client,
    auth_headers,
    department,
    budget,
):
    created = create_requisition(
        client,
        auth_headers,
        department_id=department.id,
    )
    requisition_id = created.json()["id"]

    item_response = create_item(
        client,
        auth_headers,
        requisition_id,
    )
    assert item_response.status_code == 201

    submit_response = client.post(
        f"/api/v1/requisitions/{requisition_id}/submit",
        headers=auth_headers,
    )

    assert submit_response.status_code == 200

    update_response = client.patch(
        f"/api/v1/requisitions/{requisition_id}",
        headers=auth_headers,
        json={"title": "Changed After Submission"},
    )

    assert update_response.status_code == 409
