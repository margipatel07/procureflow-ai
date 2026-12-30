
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


@pytest.fixture
def admin_user(db_session, organization):
    return create_user(
        db_session,
        organization,
        "admin@acme.com",
    )


@pytest.fixture
def second_admin(db_session, second_organization):
    return create_user(
        db_session,
        second_organization,
        "admin@beta.com",
    )


@pytest.fixture
def vendor(db_session, organization):
    supplier = Vendor(
        organization_id=organization.id,
        name="Global Supplies",
        contact_email="supplier@example.com",
        phone="9876543210",
        gst_or_tax_id="GST123456",
        is_active=True,
    )

    db_session.add(supplier)
    db_session.commit()
    db_session.refresh(supplier)

    return supplier


@pytest.fixture
def second_vendor(db_session, second_organization):
    supplier = Vendor(
        organization_id=second_organization.id,
        name="Beta Supplies",
        contact_email="beta@example.com",
        phone="9876543211",
        gst_or_tax_id="GST654321",
        is_active=True,
    )

    db_session.add(supplier)
    db_session.commit()
    db_session.refresh(supplier)

    return supplier


def create_catalogue_item(client, headers, name="Office Laptop", sku="LAP-001"):
    return client.post(
        "/api/v1/catalogue",
        headers=headers,
        json={
            "name": name,
            "sku": sku,
            "item_type": "product",
            "description": "Business laptop",
            "category": "Electronics",
            "unit_of_measure": "unit",
            "tax_rate": "18.00",
        },
    )


# Catalogue Item API Tests


def test_create_catalogue_item(client, admin_user):
    response = create_catalogue_item(
        client,
        auth_headers(admin_user),
    )

    assert response.status_code == 201

    data = response.json()

    assert data["name"] == "Office Laptop"
    assert data["sku"] == "LAP-001"
    assert data["item_type"] == "product"
    assert data["organization_id"] == str(admin_user.organization_id)


def test_list_catalogue_items(client, admin_user):
    headers = auth_headers(admin_user)

    create_catalogue_item(client, headers)

    response = client.get(
        "/api/v1/catalogue",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["name"] == "Office Laptop"


def test_get_catalogue_item(client, admin_user):
    headers = auth_headers(admin_user)

    created = create_catalogue_item(client, headers)
    item_id = created.json()["id"]

    response = client.get(
        f"/api/v1/catalogue/{item_id}",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == item_id
    assert response.json()["name"] == "Office Laptop"


def test_update_catalogue_item(client, admin_user):
    headers = auth_headers(admin_user)

    created = create_catalogue_item(client, headers)
    item_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/catalogue/{item_id}",
        headers=headers,
        json={
            "name": "Updated Business Laptop",
            "tax_rate": "12.00",
        },
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Business Laptop"
    assert response.json()["tax_rate"] == "12.00"


def test_duplicate_catalogue_sku_returns_conflict(client, admin_user):
    headers = auth_headers(admin_user)

    first = create_catalogue_item(client, headers)
    assert first.status_code == 201

    second = create_catalogue_item(
        client,
        headers,
        name="Another Laptop",
        sku="LAP-001",
    )

    assert second.status_code == 409


def test_catalogue_item_cannot_be_accessed_by_another_organization(
    client,
    admin_user,
    second_admin,
):
    created = create_catalogue_item(
        client,
        auth_headers(admin_user),
    )

    item_id = created.json()["id"]

    response = client.get(
        f"/api/v1/catalogue/{item_id}",
        headers=auth_headers(second_admin),
    )

    assert response.status_code == 404


def test_catalogue_list_is_organization_isolated(
    client,
    admin_user,
    second_admin,
):
    create_catalogue_item(
        client,
        auth_headers(admin_user),
    )

    response = client.get(
        "/api/v1/catalogue",
        headers=auth_headers(second_admin),
    )

    assert response.status_code == 200
    assert response.json() == []


def test_catalogue_update_rejects_null_tax_rate(client, admin_user):
    headers = auth_headers(admin_user)

    created = create_catalogue_item(client, headers)
    item_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/catalogue/{item_id}",
        headers=headers,
        json={"tax_rate": None},
    )

    assert response.status_code == 422


# Vendor Catalogue Offering API Tests


def test_create_vendor_offering(client, admin_user, vendor):
    headers = auth_headers(admin_user)

    created = create_catalogue_item(client, headers)
    item_id = created.json()["id"]

    response = client.post(
        f"/api/v1/catalogue/{item_id}/offerings",
        headers=headers,
        json={
            "vendor_id": str(vendor.id),
            "supplier_sku": "SUP-LAP-001",
            "unit_price": "75000.00",
            "currency_code": "INR",
            "minimum_order_quantity": "2.000",
            "lead_time_days": 7,
            "is_preferred": True,
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["vendor_id"] == str(vendor.id)
    assert data["catalogue_item_id"] == item_id
    assert data["unit_price"] == "75000.00"
    assert data["currency_code"] == "INR"
    assert data["is_preferred"] is True


def test_list_vendor_offerings(client, admin_user, vendor):
    headers = auth_headers(admin_user)

    created = create_catalogue_item(client, headers)
    item_id = created.json()["id"]

    client.post(
        f"/api/v1/catalogue/{item_id}/offerings",
        headers=headers,
        json={
            "vendor_id": str(vendor.id),
            "unit_price": "75000.00",
        },
    )

    response = client.get(
        f"/api/v1/catalogue/{item_id}/offerings",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["vendor_id"] == str(vendor.id)


def test_update_vendor_offering(client, admin_user, vendor):
    headers = auth_headers(admin_user)

    created = create_catalogue_item(client, headers)
    item_id = created.json()["id"]

    offering = client.post(
        f"/api/v1/catalogue/{item_id}/offerings",
        headers=headers,
        json={
            "vendor_id": str(vendor.id),
            "unit_price": "75000.00",
        },
    )

    offering_id = offering.json()["id"]

    response = client.patch(
        f"/api/v1/catalogue/offerings/{offering_id}",
        headers=headers,
        json={
            "unit_price": "72000.00",
            "is_preferred": True,
        },
    )

    assert response.status_code == 200
    assert response.json()["unit_price"] == "72000.00"
    assert response.json()["is_preferred"] is True


def test_duplicate_vendor_offering_returns_conflict(
    client,
    admin_user,
    vendor,
):
    headers = auth_headers(admin_user)

    created = create_catalogue_item(client, headers)
    item_id = created.json()["id"]

    payload = {
        "vendor_id": str(vendor.id),
        "unit_price": "75000.00",
    }

    first = client.post(
        f"/api/v1/catalogue/{item_id}/offerings",
        headers=headers,
        json=payload,
    )

    second = client.post(
        f"/api/v1/catalogue/{item_id}/offerings",
        headers=headers,
        json=payload,
    )

    assert first.status_code == 201
    assert second.status_code == 409


def test_offering_rejects_vendor_from_another_organization(
    client,
    admin_user,
    second_vendor,
):
    headers = auth_headers(admin_user)

    created = create_catalogue_item(client, headers)
    item_id = created.json()["id"]

    response = client.post(
        f"/api/v1/catalogue/{item_id}/offerings",
        headers=headers,
        json={
            "vendor_id": str(second_vendor.id),
            "unit_price": "75000.00",
        },
    )

    assert response.status_code == 404


def test_offering_update_rejects_null_unit_price(
    client,
    admin_user,
    vendor,
):
    headers = auth_headers(admin_user)

    created = create_catalogue_item(client, headers)
    item_id = created.json()["id"]

    offering = client.post(
        f"/api/v1/catalogue/{item_id}/offerings",
        headers=headers,
        json={
            "vendor_id": str(vendor.id),
            "unit_price": "75000.00",
        },
    )

    offering_id = offering.json()["id"]

    response = client.patch(
        f"/api/v1/catalogue/offerings/{offering_id}",
        headers=headers,
        json={"unit_price": None},
    )

    assert response.status_code == 422


def test_offering_cannot_be_accessed_by_another_organization(
    client,
    admin_user,
    second_admin,
    vendor,
):
    headers = auth_headers(admin_user)

    created = create_catalogue_item(client, headers)
    item_id = created.json()["id"]

    offering = client.post(
        f"/api/v1/catalogue/{item_id}/offerings",
        headers=headers,
        json={
            "vendor_id": str(vendor.id),
            "unit_price": "75000.00",
        },
    )

    offering_id = offering.json()["id"]

    response = client.patch(
        f"/api/v1/catalogue/offerings/{offering_id}",
        headers=auth_headers(second_admin),
        json={"unit_price": "70000.00"},
    )

    assert response.status_code == 404
