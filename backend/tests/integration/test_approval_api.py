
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
        financial_year_start = today.replace(month=4, day=1)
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
        financial_year_end = today.replace(month=3, day=31)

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
def approver(db_session, organization):
    user = User(
        organization_id=organization.id,
        email="approver@acme.com",
        full_name="Test Approver",
        password_hash=hash_password("CorrectPassword123!"),
        role="member",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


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


@pytest.fixture
def requester_headers(client, requester):
    return login_headers(client, requester)


@pytest.fixture
def approver_headers(client, approver):
    return login_headers(client, approver)


def create_workflow(
    client,
    headers,
    department_id,
    approver_id,
):
    return client.post(
        "/api/v1/approvals/workflows",
        headers=headers,
        json={
            "name": "Department Approval Workflow",
            "description": "Approval workflow for department requisitions",
            "department_id": str(department_id),
            "stages": [
                {
                    "name": "Manager Approval",
                    "sequence_order": 1,
                    "approval_mode": "all",
                    "approvers": [
                        {"approver_id": str(approver_id)}
                    ],
                }
            ],
        },
    )


def activate_workflow(client, headers, workflow_id):
    return client.post(
        f"/api/v1/approvals/workflows/{workflow_id}/activate",
        headers=headers,
    )


def create_requisition(client, headers, department_id):
    return client.post(
        "/api/v1/requisitions",
        headers=headers,
        json={
            "title": "Office Equipment",
            "description": "Equipment for employees",
            "justification": "New employee onboarding",
            "currency_code": "INR",
            "department_id": str(department_id),
        },
    )


def create_requisition_item(client, headers, requisition_id):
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


def submit_requisition(client, headers, requisition_id):
    return client.post(
        f"/api/v1/requisitions/{requisition_id}/submit",
        headers=headers,
    )


# Authentication Tests


def test_approval_api_requires_authentication(client):
    response = client.get("/api/v1/approvals/workflows")

    assert response.status_code == 401


# Workflow Configuration Tests


def test_admin_can_create_approval_workflow(
    client,
    requester_headers,
    department,
    approver,
):
    response = create_workflow(
        client,
        requester_headers,
        department.id,
        approver.id,
    )

    assert response.status_code == 201

    body = response.json()

    assert body["name"] == "Department Approval Workflow"
    assert body["is_active"] is False
    assert len(body["stages"]) == 1
    assert body["stages"][0]["approval_mode"] == "all"
    assert body["stages"][0]["approvers"][0]["approver_id"] == str(
        approver.id
    )


def test_admin_can_list_approval_workflows(
    client,
    requester_headers,
    department,
    approver,
):
    created = create_workflow(
        client,
        requester_headers,
        department.id,
        approver.id,
    )
    assert created.status_code == 201

    response = client.get(
        "/api/v1/approvals/workflows",
        headers=requester_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_admin_can_get_approval_workflow(
    client,
    requester_headers,
    department,
    approver,
):
    created = create_workflow(
        client,
        requester_headers,
        department.id,
        approver.id,
    )
    workflow_id = created.json()["id"]

    response = client.get(
        f"/api/v1/approvals/workflows/{workflow_id}",
        headers=requester_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == workflow_id


def test_admin_can_activate_approval_workflow(
    client,
    requester_headers,
    department,
    approver,
):
    created = create_workflow(
        client,
        requester_headers,
        department.id,
        approver.id,
    )
    workflow_id = created.json()["id"]

    response = activate_workflow(
        client,
        requester_headers,
        workflow_id,
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is True


def test_member_cannot_create_approval_workflow(
    client,
    approver_headers,
    department,
    approver,
):
    response = create_workflow(
        client,
        approver_headers,
        department.id,
        approver.id,
    )

    assert response.status_code == 403


# Approval Execution Tests


def test_approver_can_view_pending_approval(
    client,
    db_session,
    requester_headers,
    approver_headers,
    department,
    approver,
    budget,
):
    workflow_response = create_workflow(
        client,
        requester_headers,
        department.id,
        approver.id,
    )
    assert workflow_response.status_code == 201

    workflow_id = workflow_response.json()["id"]

    activation_response = activate_workflow(
        client,
        requester_headers,
        workflow_id,
    )
    assert activation_response.status_code == 200

    requisition_response = create_requisition(
        client,
        requester_headers,
        department.id,
    )
    assert requisition_response.status_code == 201

    requisition_id = requisition_response.json()["id"]

    item_response = create_requisition_item(
        client,
        requester_headers,
        requisition_id,
    )
    assert item_response.status_code == 201

    submission_response = submit_requisition(
        client,
        requester_headers,
        requisition_id,
    )
    assert submission_response.status_code == 200
    assert submission_response.json()["status"] == "submitted"

    pending_response = client.get(
        "/api/v1/approvals/pending",
        headers=approver_headers,
    )

    assert pending_response.status_code == 200
    assert len(pending_response.json()) == 1

    pending_item = pending_response.json()[0]

    assert pending_item["requisition_id"] == requisition_id
    assert pending_item["current_stage"] == "Manager Approval"


def test_approver_can_view_assigned_approval_instance(
    client,
    requester_headers,
    approver_headers,
    department,
    approver,
    budget,
):
    workflow_response = create_workflow(
        client,
        requester_headers,
        department.id,
        approver.id,
    )
    workflow_id = workflow_response.json()["id"]

    activation_response = activate_workflow(
        client,
        requester_headers,
        workflow_id,
    )
    assert activation_response.status_code == 200

    requisition_response = create_requisition(
        client,
        requester_headers,
        department.id,
    )
    requisition_id = requisition_response.json()["id"]

    item_response = create_requisition_item(
        client,
        requester_headers,
        requisition_id,
    )
    assert item_response.status_code == 201

    submission_response = submit_requisition(
        client,
        requester_headers,
        requisition_id,
    )
    assert submission_response.status_code == 200

    pending_response = client.get(
        "/api/v1/approvals/pending",
        headers=approver_headers,
    )
    approval_instance_id = pending_response.json()[0][
        "approval_instance_id"
    ]

    response = client.get(
        f"/api/v1/approvals/instances/{approval_instance_id}",
        headers=approver_headers,
    )

    assert response.status_code == 200
    assert response.json()["requisition_id"] == requisition_id
    assert response.json()["status"] == "pending"


def test_approver_can_approve_requisition(
    client,
    requester_headers,
    approver_headers,
    department,
    approver,
    budget,
):
    workflow_response = create_workflow(
        client,
        requester_headers,
        department.id,
        approver.id,
    )
    workflow_id = workflow_response.json()["id"]

    activation_response = activate_workflow(
        client,
        requester_headers,
        workflow_id,
    )
    assert activation_response.status_code == 200

    requisition_response = create_requisition(
        client,
        requester_headers,
        department.id,
    )
    requisition_id = requisition_response.json()["id"]

    item_response = create_requisition_item(
        client,
        requester_headers,
        requisition_id,
    )
    assert item_response.status_code == 201

    submission_response = submit_requisition(
        client,
        requester_headers,
        requisition_id,
    )
    assert submission_response.status_code == 200

    pending_response = client.get(
        "/api/v1/approvals/pending",
        headers=approver_headers,
    )
    assert pending_response.status_code == 200
    assert len(pending_response.json()) == 1

    approval_instance_id = pending_response.json()[0][
        "approval_instance_id"
    ]

    decision_response = client.post(
        f"/api/v1/approvals/instances/{approval_instance_id}/decision",
        headers=approver_headers,
        json={
            "action": "approved",
            "comment": "Approved for procurement.",
        },
    )

    assert decision_response.status_code == 200

    decision_body = decision_response.json()

    assert decision_body["status"] == "approved"

    requisition_check = client.get(
        f"/api/v1/requisitions/{requisition_id}",
        headers=requester_headers,
    )

    assert requisition_check.status_code == 200
    assert requisition_check.json()["status"] == "approved"
