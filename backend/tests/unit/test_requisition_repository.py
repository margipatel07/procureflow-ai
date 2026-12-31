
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
from app.models.requisition import Requisition, RequisitionItem
from app.repositories.requisition import RequisitionRepository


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
        role="admin",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def create_requisition(db_session, organization, requester):
    requisition = Requisition(
        organization_id=organization.id,
        requester_id=requester.id,
        requisition_number="REQ-001",
        title="Office Equipment",
    )

    repository = RequisitionRepository(db_session)
    return repository.create_requisition(requisition)


def create_requisition_item(db_session, requisition):
    item = RequisitionItem(
        requisition_id=requisition.id,
        line_number=1,
        item_name="Business Laptop",
        quantity=Decimal("2.000"),
        unit_of_measure="unit",
        estimated_unit_price=Decimal("75000.00"),
        tax_rate=Decimal("18.00"),
    )

    repository = RequisitionRepository(db_session)
    return repository.create_item(item)


# Requisition Repository Tests


def test_create_and_get_requisition(
    db_session,
    organization,
    requester,
):
    repository = RequisitionRepository(db_session)

    created = create_requisition(
        db_session,
        organization,
        requester,
    )

    result = repository.get_requisition_by_id(
        created.id,
        organization.id,
    )

    assert result is not None
    assert result.requisition_number == "REQ-001"
    assert result.title == "Office Equipment"


def test_get_requisition_by_number(
    db_session,
    organization,
    requester,
):
    repository = RequisitionRepository(db_session)

    create_requisition(db_session, organization, requester)

    result = repository.get_requisition_by_number(
        "REQ-001",
        organization.id,
    )

    assert result is not None
    assert result.title == "Office Equipment"


def test_requisition_cannot_be_accessed_by_another_organization(
    db_session,
    organization,
    second_organization,
    requester,
):
    repository = RequisitionRepository(db_session)

    created = create_requisition(
        db_session,
        organization,
        requester,
    )

    result = repository.get_requisition_by_id(
        created.id,
        second_organization.id,
    )

    assert result is None


def test_list_requisitions_by_organization(
    db_session,
    organization,
    requester,
):
    repository = RequisitionRepository(db_session)

    create_requisition(db_session, organization, requester)

    results = repository.list_requisitions_by_organization(
        organization.id,
    )

    assert len(results) == 1
    assert results[0].requisition_number == "REQ-001"


def test_update_requisition(
    db_session,
    organization,
    requester,
):
    repository = RequisitionRepository(db_session)

    created = create_requisition(
        db_session,
        organization,
        requester,
    )

    created.title = "Updated Equipment Request"
    updated = repository.update_requisition(created)

    assert updated.title == "Updated Equipment Request"


def test_delete_requisition(
    db_session,
    organization,
    requester,
):
    repository = RequisitionRepository(db_session)

    created = create_requisition(
        db_session,
        organization,
        requester,
    )

    requisition_id = created.id

    repository.delete_requisition(created)

    result = repository.get_requisition_by_id(
        requisition_id,
        organization.id,
    )

    assert result is None


# Requisition Item Repository Tests


def test_create_and_get_requisition_item(
    db_session,
    organization,
    requester,
):
    repository = RequisitionRepository(db_session)

    requisition = create_requisition(
        db_session,
        organization,
        requester,
    )

    created = create_requisition_item(db_session, requisition)

    result = repository.get_item_by_id(
        created.id,
        requisition.id,
    )

    assert result is not None
    assert result.item_name == "Business Laptop"
    assert result.quantity == Decimal("2.000")


def test_list_items_by_requisition(
    db_session,
    organization,
    requester,
):
    repository = RequisitionRepository(db_session)

    requisition = create_requisition(
        db_session,
        organization,
        requester,
    )

    create_requisition_item(db_session, requisition)

    results = repository.list_items_by_requisition(
        requisition.id,
    )

    assert len(results) == 1
    assert results[0].line_number == 1


def test_update_requisition_item(
    db_session,
    organization,
    requester,
):
    repository = RequisitionRepository(db_session)

    requisition = create_requisition(
        db_session,
        organization,
        requester,
    )

    item = create_requisition_item(db_session, requisition)

    item.quantity = Decimal("3.000")
    updated = repository.update_item(item)

    assert updated.quantity == Decimal("3.000")


def test_delete_requisition_item(
    db_session,
    organization,
    requester,
):
    repository = RequisitionRepository(db_session)

    requisition = create_requisition(
        db_session,
        organization,
        requester,
    )

    item = create_requisition_item(db_session, requisition)

    item_id = item.id

    repository.delete_item(item)

    result = repository.get_item_by_id(
        item_id,
        requisition.id,
    )

    assert result is None
