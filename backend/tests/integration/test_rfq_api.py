from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4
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
from app.models.budget import Budget
from app.models.organization import Organization
from app.models.rfq import RequestForQuotation
from app.models.user import User
from app.models.vendor import Vendor
from app.models.department import Department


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


@pytest.fixture
def vendor(db_session, organization):
    vendor = Vendor(
        organization_id=organization.id,
        name="Acme Office Supplies",
        contact_email="vendor@acme.com",
        phone="9876543210",
        gst_or_tax_id="GST-ACME-001",
        is_active=True,
    )
    db_session.add(vendor)
    db_session.commit()
    db_session.refresh(vendor)
    return vendor


@pytest.fixture
def second_vendor(db_session, organization):
    vendor = Vendor(
        organization_id=organization.id,
        name="Reliable Equipment",
        contact_email="reliable@acme.com",
        phone="9876543211",
        gst_or_tax_id="GST-ACME-002",
        is_active=True,
    )
    db_session.add(vendor)
    db_session.commit()
    db_session.refresh(vendor)
    return vendor


def login_headers(client, user, organization_slug="acme"):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": user.email,
            "password": "CorrectPassword123!",
            "organization_slug": organization_slug,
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


def future_deadline():
    return datetime.now(timezone.utc) + timedelta(days=7)


def create_workflow(client, headers, department_id, approver_id):
    return client.post(
        "/api/v1/approvals/workflows",
        headers=headers,
        json={
            "name": "Department Approval Workflow",
            "description": "Approval workflow for procurement",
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


def create_approved_requisition(
    client,
    requester_headers,
    approver_headers,
    department_id,
    approver_id,
):
    workflow_response = create_workflow(
        client,
        requester_headers,
        department_id,
        approver_id,
    )
    assert workflow_response.status_code == 201

    workflow_id = workflow_response.json()["id"]

    activation_response = client.post(
        f"/api/v1/approvals/workflows/{workflow_id}/activate",
        headers=requester_headers,
    )
    assert activation_response.status_code == 200

    requisition_response = client.post(
        "/api/v1/requisitions",
        headers=requester_headers,
        json={
            "title": "Office Equipment",
            "description": "Equipment for employees",
            "justification": "New employee onboarding",
            "currency_code": "INR",
            "department_id": str(department_id),
        },
    )
    assert requisition_response.status_code == 201

    requisition_id = requisition_response.json()["id"]

    item_response = client.post(
        f"/api/v1/requisitions/{requisition_id}/items",
        headers=requester_headers,
        json={
            "item_name": "Office Chair",
            "category": "Office Supplies",
            "quantity": "2.000",
            "unit_of_measure": "unit",
            "estimated_unit_price": "100.00",
            "tax_rate": "18.00",
        },
    )
    assert item_response.status_code == 201

    submission_response = client.post(
        f"/api/v1/requisitions/{requisition_id}/submit",
        headers=requester_headers,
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
    assert decision_response.json()["status"] == "approved"

    requisition_check = client.get(
        f"/api/v1/requisitions/{requisition_id}",
        headers=requester_headers,
    )
    assert requisition_check.status_code == 200
    assert requisition_check.json()["status"] == "approved"

    return requisition_id


@pytest.fixture
def approved_requisition(
    client,
    requester_headers,
    approver_headers,
    department,
    approver,
    budget,
):
    return create_approved_requisition(
        client=client,
        requester_headers=requester_headers,
        approver_headers=approver_headers,
        department_id=department.id,
        approver_id=approver.id,
    )


def create_rfq(client, headers, requisition_id, vendor_ids):
    return client.post(
        "/api/v1/rfqs",
        headers=headers,
        json={
            "requisition_id": str(requisition_id),
            "title": "Office Equipment RFQ",
            "description": "Quotation request for office equipment",
            "response_deadline": future_deadline().isoformat(),
            "vendor_ids": [str(vendor_id) for vendor_id in vendor_ids],
        },
    )


# Authentication and authorization


def test_rfq_api_requires_authentication(client):
    response = client.get("/api/v1/rfqs")
    assert response.status_code == 401


def test_member_cannot_create_rfq(
    client,
    approver_headers,
    approved_requisition,
    vendor,
):
    response = create_rfq(
        client,
        approver_headers,
        approved_requisition,
        [vendor.id],
    )

    assert response.status_code == 403


# RFQ creation


def test_admin_can_create_rfq_from_approved_requisition(
    client,
    requester_headers,
    approved_requisition,
    vendor,
):
    response = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id],
    )

    assert response.status_code == 201

    body = response.json()

    assert body["requisition_id"] == approved_requisition
    assert body["title"] == "Office Equipment RFQ"
    assert body["status"] == "draft"
    assert len(body["items"]) == 1
    assert body["items"][0]["item_name"] == "Office Chair"
    assert len(body["invited_vendors"]) == 1
    assert body["invited_vendors"][0]["vendor_id"] == str(vendor.id)


def test_rfq_creation_rejects_nonexistent_requisition(
    client,
    requester_headers,
    vendor,
):
    response = create_rfq(
        client,
        requester_headers,
        uuid4(),
        [vendor.id],
    )

    assert response.status_code == 404


def test_rfq_creation_rejects_duplicate_vendors(
    client,
    requester_headers,
    approved_requisition,
    vendor,
):
    response = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id, vendor.id],
    )

    assert response.status_code == 409


# RFQ retrieval


def test_admin_can_list_rfqs(
    client,
    requester_headers,
    approved_requisition,
    vendor,
):
    created = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id],
    )
    assert created.status_code == 201

    response = client.get(
        "/api/v1/rfqs",
        headers=requester_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_user_can_get_rfq_details(
    client,
    requester_headers,
    approver_headers,
    approved_requisition,
    vendor,
):
    created = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id],
    )
    rfq_id = created.json()["id"]

    response = client.get(
        f"/api/v1/rfqs/{rfq_id}",
        headers=approver_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == rfq_id
    assert len(response.json()["items"]) == 1


def test_user_can_list_rfqs_by_requisition(
    client,
    requester_headers,
    approved_requisition,
    vendor,
):
    created = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id],
    )
    assert created.status_code == 201

    response = client.get(
        f"/api/v1/rfqs/by-requisition/{approved_requisition}",
        headers=requester_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_user_cannot_get_rfq_from_another_organization(
    client,
    db_session,
    requester_headers,
    approved_requisition,
    vendor,
):
    created = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id],
    )
    rfq_id = created.json()["id"]

    other_org = Organization(
        name="Other Technologies",
        slug="other",
        is_active=True,
    )
    db_session.add(other_org)
    db_session.flush()

    other_user = User(
        organization_id=other_org.id,
        email="admin@other.com",
        full_name="Other Admin",
        password_hash=hash_password("CorrectPassword123!"),
        role="admin",
        is_active=True,
    )
    db_session.add(other_user)
    db_session.commit()
    db_session.refresh(other_user)

    other_headers = login_headers(
        client,
        other_user,
        organization_slug="other",
    )

    response = client.get(
        f"/api/v1/rfqs/{rfq_id}",
        headers=other_headers,
    )

    assert response.status_code == 404


# RFQ updates and vendor invitations


def test_admin_can_update_draft_rfq(
    client,
    requester_headers,
    approved_requisition,
    vendor,
):
    created = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id],
    )
    rfq_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/rfqs/{rfq_id}",
        headers=requester_headers,
        json={"title": "Updated Office Equipment RFQ"},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Updated Office Equipment RFQ"


def test_member_cannot_update_rfq(
    client,
    requester_headers,
    approver_headers,
    approved_requisition,
    vendor,
):
    created = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id],
    )
    rfq_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/rfqs/{rfq_id}",
        headers=approver_headers,
        json={"title": "Unauthorized Update"},
    )

    assert response.status_code == 403


def test_admin_can_add_vendors_to_draft_rfq(
    client,
    requester_headers,
    approved_requisition,
    vendor,
    second_vendor,
):
    created = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id],
    )
    rfq_id = created.json()["id"]

    response = client.post(
        f"/api/v1/rfqs/{rfq_id}/vendors",
        headers=requester_headers,
        json={"vendor_ids": [str(second_vendor.id)]},
    )

    assert response.status_code == 201

    invitations = response.json()

    # The endpoint returns all invitations for this RFQ.
    assert len(invitations) == 2

    invited_vendor_ids = {
        invitation["vendor_id"] for invitation in invitations
    }

    assert invited_vendor_ids == {
        str(vendor.id),
        str(second_vendor.id),
    }


def test_user_can_list_rfq_vendor_invitations(
    client,
    requester_headers,
    approver_headers,
    approved_requisition,
    vendor,
):
    created = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id],
    )
    rfq_id = created.json()["id"]

    response = client.get(
        f"/api/v1/rfqs/{rfq_id}/vendors",
        headers=approver_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["vendor_id"] == str(vendor.id)


# RFQ publication and lifecycle


def test_admin_can_publish_rfq(
    client,
    db_session,
    requester_headers,
    approved_requisition,
    vendor,
):
    created = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id],
    )
    assert created.status_code == 201

    rfq_id = created.json()["id"]

    # Convert the API string ID to UUID for the SQLAlchemy UUID column.
    rfq = (
        db_session.query(RequestForQuotation)
        .filter(RequestForQuotation.id == UUID(rfq_id))
        .first()
    )
    assert rfq is not None

    # SQLite may discard timezone information when reloading DateTime.
    rfq.response_deadline = future_deadline()
    db_session.flush()

    response = client.post(
        f"/api/v1/rfqs/{rfq_id}/publish",
        headers=requester_headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "published"
    assert response.json()["published_at"] is not None
    assert response.json()["invited_vendors"][0]["status"] == "invited"


def test_admin_can_close_published_rfq(
    client,
    db_session,
    requester_headers,
    approved_requisition,
    vendor,
):
    created = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id],
    )
    assert created.status_code == 201

    rfq_id = created.json()["id"]

    rfq = (
        db_session.query(RequestForQuotation)
        .filter(RequestForQuotation.id == UUID(rfq_id))
        .first()
    )
    assert rfq is not None

    rfq.response_deadline = future_deadline()
    db_session.flush()

    published = client.post(
        f"/api/v1/rfqs/{rfq_id}/publish",
        headers=requester_headers,
    )
    assert published.status_code == 200

    closed = client.post(
        f"/api/v1/rfqs/{rfq_id}/close",
        headers=requester_headers,
    )

    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"
    assert closed.json()["closed_at"] is not None


def test_admin_can_cancel_draft_rfq(
    client,
    requester_headers,
    approved_requisition,
    vendor,
):
    created = create_rfq(
        client,
        requester_headers,
        approved_requisition,
        [vendor.id],
    )
    rfq_id = created.json()["id"]

    response = client.post(
        f"/api/v1/rfqs/{rfq_id}/cancel",
        headers=requester_headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert response.json()["invited_vendors"][0]["status"] == "withdrawn"