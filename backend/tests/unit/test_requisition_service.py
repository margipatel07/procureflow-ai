
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.core.db import Base
from app.core.security import hash_password
from app.models.organization import Organization
from app.models.user import User
from app.models.catalogue_item import CatalogueItem
from app.models.requisition import Requisition, RequisitionItem
from app.schemas.requisition import (
    RequisitionCreate,
    RequisitionUpdate,
    RequisitionItemCreate,
    RequisitionItemUpdate,
)
from app.services.requisition import RequisitionService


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
def requester(db_session, organization):
    user = User(
        organization_id=organization.id,
        email="requester@acme.com",
        full_name="Test Requester",
        password_hash=hash_password("TestPassword123!"),
        role="member",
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
        password_hash=hash_password("TestPassword123!"),
        role="member",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def service(db_session):
    return RequisitionService(db_session)


def create_requisition(service, organization, requester):
    return service.create_requisition(
        RequisitionCreate(title="Office Equipment"),
        organization.id,
        requester.id,
    )


def create_catalogue_item(db_session, organization):
    item = CatalogueItem(
        organization_id=organization.id,
        name="Business Laptop",
        description="Professional laptop",
        item_type="product",
        unit_of_measure="unit",
        tax_rate=Decimal("18.00"),
        is_active=True,
    )
    db_session.add(item)
    db_session.commit()
    db_session.refresh(item)
    return item


def create_item_payload():
    return RequisitionItemCreate(
        item_name="Office Chair",
        quantity=Decimal("2.000"),
        unit_of_measure="unit",
        estimated_unit_price=Decimal("100.00"),
        tax_rate=Decimal("18.00"),
    )


# Requisition Service Tests


def test_create_requisition(service, organization, requester):
    requisition = create_requisition(service, organization, requester)

    assert requisition.id is not None
    assert requisition.organization_id == organization.id
    assert requisition.requester_id == requester.id
    assert requisition.title == "Office Equipment"
    assert requisition.status == "draft"
    assert requisition.estimated_total == Decimal("0.00")
    assert requisition.requisition_number.startswith("REQ-")


def test_requester_cannot_access_another_requesters_requisition(
    service,
    organization,
    requester,
    another_requester,
):
    requisition = create_requisition(service, organization, requester)

    result = service.get_requisition(
        requisition.id,
        organization.id,
        another_requester.id,
    )

    assert result is None


def test_list_requisitions_returns_only_requesters_records(
    service,
    organization,
    requester,
    another_requester,
):
    create_requisition(service, organization, requester)
    create_requisition(service, organization, another_requester)

    results = service.list_requisitions(
        organization.id,
        requester.id,
    )

    assert len(results) == 1
    assert results[0].requester_id == requester.id


def test_update_draft_requisition(service, organization, requester):
    requisition = create_requisition(service, organization, requester)

    updated = service.update_requisition(
        requisition.id,
        organization.id,
        requester.id,
        RequisitionUpdate(title="Updated Equipment Request"),
    )

    assert updated is not None
    assert updated.title == "Updated Equipment Request"


def test_non_draft_requisition_cannot_be_updated(
    db_session,
    service,
    organization,
    requester,
):
    requisition = create_requisition(service, organization, requester)
    requisition.status = "submitted"
    db_session.commit()

    with pytest.raises(ValueError, match="Only draft requisitions"):
        service.update_requisition(
            requisition.id,
            organization.id,
            requester.id,
            RequisitionUpdate(title="Changed Title"),
        )


def test_delete_draft_requisition(service, organization, requester):
    requisition = create_requisition(service, organization, requester)

    deleted = service.delete_requisition(
        requisition.id,
        organization.id,
        requester.id,
    )

    assert deleted is True
    assert service.get_requisition(
        requisition.id,
        organization.id,
        requester.id,
    ) is None


# Requisition Item Service Tests


def test_add_item_and_calculate_total(
    db_session,
    service,
    organization,
    requester,
):
    requisition = create_requisition(service, organization, requester)

    item = service.add_item(
        requisition.id,
        organization.id,
        requester.id,
        create_item_payload(),
    )

    db_session.refresh(requisition)

    assert item is not None
    assert item.item_name == "Office Chair"
    assert item.line_number == 1
    assert requisition.estimated_total == Decimal("236.00")


def test_add_catalogue_item_uses_catalogue_snapshot(
    db_session,
    service,
    organization,
    requester,
):
    requisition = create_requisition(service, organization, requester)
    catalogue_item = create_catalogue_item(db_session, organization)

    payload = RequisitionItemCreate(
        catalogue_item_id=catalogue_item.id,
        item_name="Fallback Item",
        quantity=Decimal("2.000"),
        unit_of_measure="unit",
        estimated_unit_price=Decimal("100.00"),
        tax_rate=Decimal("18.00"),
    )

    item = service.add_item(
        requisition.id,
        organization.id,
        requester.id,
        payload,
    )

    assert item.catalogue_item_id == catalogue_item.id
    assert item.item_name == catalogue_item.name
    assert item.description == catalogue_item.description
    assert item.unit_of_measure == catalogue_item.unit_of_measure


def test_cannot_add_another_organizations_catalogue_item(
    service,
    organization,
    second_organization,
    requester,
    db_session,
):
    requisition = create_requisition(service, organization, requester)
    catalogue_item = create_catalogue_item(
        db_session,
        second_organization,
    )

    payload = RequisitionItemCreate(
        catalogue_item_id=catalogue_item.id,
        item_name="Other Organization Item",
        quantity=Decimal("1.000"),
        unit_of_measure="unit",
        estimated_unit_price=Decimal("100.00"),
        tax_rate=Decimal("18.00"),
    )

    with pytest.raises(LookupError):
        service.add_item(
            requisition.id,
            organization.id,
            requester.id,
            payload,
        )


def test_update_item_recalculates_total(
    db_session,
    service,
    organization,
    requester,
):
    requisition = create_requisition(service, organization, requester)

    item = service.add_item(
        requisition.id,
        organization.id,
        requester.id,
        create_item_payload(),
    )

    updated = service.update_item(
        requisition.id,
        item.id,
        organization.id,
        requester.id,
        RequisitionItemUpdate(
            quantity=Decimal("3.000"),
        ),
    )

    db_session.refresh(requisition)

    assert updated is not None
    assert updated.quantity == Decimal("3.000")
    assert requisition.estimated_total == Decimal("354.00")


def test_delete_item_recalculates_total(
    db_session,
    service,
    organization,
    requester,
):
    requisition = create_requisition(service, organization, requester)

    item = service.add_item(
        requisition.id,
        organization.id,
        requester.id,
        create_item_payload(),
    )

    deleted = service.delete_item(
        requisition.id,
        item.id,
        organization.id,
        requester.id,
    )

    db_session.refresh(requisition)

    assert deleted is True
    assert requisition.estimated_total == Decimal("0.00")


def test_cannot_submit_empty_requisition(
    service,
    organization,
    requester,
):
    requisition = create_requisition(service, organization, requester)

    with pytest.raises(ValueError, match="at least one item"):
        service.submit_requisition(
            requisition.id,
            organization.id,
            requester.id,
        )


def test_submit_requisition_with_items(
    db_session,
    service,
    organization,
    requester,
):
    requisition = create_requisition(service, organization, requester)

    service.add_item(
        requisition.id,
        organization.id,
        requester.id,
        create_item_payload(),
    )

    submitted = service.submit_requisition(
        requisition.id,
        organization.id,
        requester.id,
    )

    assert submitted.status == "submitted"
    assert submitted.submitted_at is not None


def test_failed_item_operation_rolls_back(
    db_session,
    service,
    organization,
    requester,
    monkeypatch,
):
    requisition = create_requisition(service, organization, requester)

    def fail_recalculation(_requisition):
        raise RuntimeError("Simulated calculation failure")

    monkeypatch.setattr(
        service,
        "_recalculate_total",
        fail_recalculation,
    )

    with pytest.raises(RuntimeError, match="Simulated calculation failure"):
        service.add_item(
            requisition.id,
            organization.id,
            requester.id,
            create_item_payload(),
        )

    item_count = (
        db_session.query(RequisitionItem)
        .filter(RequisitionItem.requisition_id == requisition.id)
        .count()
    )

    assert item_count == 0
