
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.db import Base
from app.models.approval import ApprovalInstance, ApprovalWorkflow
from app.models.organization import Organization
from app.models.requisition import Requisition, RequisitionItem
from app.models.rfq import (
    RequestForQuotation,
    RequestForQuotationItem,
    RequestForQuotationVendor,
)
from app.models.user import User
from app.models.vendor import Vendor
from app.schemas.rfq import RFQCreate, RFQUpdate
from app.services.rfq import RFQService


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestingSession = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    session = TestingSession()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def scenario(db_session):
    organization = Organization(
        name="RFQ Test Organization",
        slug=f"rfq-test-{uuid4().hex[:8]}",
        is_active=True,
    )
    db_session.add(organization)
    db_session.flush()

    requester = User(
        organization_id=organization.id,
        email=f"requester-{uuid4().hex[:8]}@example.com",
        full_name="RFQ Requester",
        password_hash="test-hash",
        role="admin",
        is_active=True,
    )
    db_session.add(requester)
    db_session.flush()

    workflow = ApprovalWorkflow(
        organization_id=organization.id,
        department_id=None,
        name="RFQ Test Workflow",
        description="Workflow for RFQ tests",
        version=1,
        is_active=True,
    )
    db_session.add(workflow)
    db_session.flush()

    requisition = Requisition(
        organization_id=organization.id,
        requester_id=requester.id,
        department_id=None,
        requisition_number=f"REQ-{uuid4().hex[:8]}",
        title="Laptop Purchase",
        description="Development team equipment",
        justification="Equipment requirement",
        status="approved",
        currency_code="INR",
        estimated_total=Decimal("1000.00"),
    )
    db_session.add(requisition)
    db_session.flush()

    requisition_item = RequisitionItem(
        requisition_id=requisition.id,
        catalogue_item_id=None,
        line_number=1,
        item_name="Business Laptop",
        category="IT Equipment",
        description="Development laptop",
        quantity=Decimal("2.000"),
        unit_of_measure="unit",
        estimated_unit_price=Decimal("500.00"),
        tax_rate=Decimal("18.00"),
        notes="Minimum 16GB RAM",
    )
    db_session.add(requisition_item)
    db_session.flush()

    approval_instance = ApprovalInstance(
        organization_id=organization.id,
        requisition_id=requisition.id,
        workflow_id=workflow.id,
        requester_id=requester.id,
        workflow_version=workflow.version,
        current_stage_order=1,
        status="approved",
    )
    db_session.add(approval_instance)

    vendor_one = Vendor(
        organization_id=organization.id,
        name="Vendor One",
        contact_email="vendor1@example.com",
        is_active=True,
    )

    vendor_two = Vendor(
        organization_id=organization.id,
        name="Vendor Two",
        contact_email="vendor2@example.com",
        is_active=True,
    )

    inactive_vendor = Vendor(
        organization_id=organization.id,
        name="Inactive Vendor",
        contact_email="inactive@example.com",
        is_active=False,
    )

    db_session.add_all(
        [vendor_one, vendor_two, inactive_vendor]
    )
    db_session.commit()

    return {
        "organization": organization,
        "requester": requester,
        "workflow": workflow,
        "requisition": requisition,
        "requisition_item": requisition_item,
        "approval_instance": approval_instance,
        "vendor_one": vendor_one,
        "vendor_two": vendor_two,
        "inactive_vendor": inactive_vendor,
    }


def future_deadline():
    return datetime.now(timezone.utc) + timedelta(days=7)


def create_payload(scenario, vendor_ids=None):
    if vendor_ids is None:
        vendor_ids = [scenario["vendor_one"].id]

    return RFQCreate(
        requisition_id=scenario["requisition"].id,
        title="Laptop Quotation Request",
        description="Request for laptop supplier quotations",
        response_deadline=future_deadline(),
        vendor_ids=vendor_ids,
    )


def create_rfq(db_session, scenario, vendor_ids=None):
    service = RFQService(db_session)

    return service.create_rfq(
        payload=create_payload(scenario, vendor_ids),
        organization_id=scenario["organization"].id,
        created_by_id=scenario["requester"].id,
    )


# RFQ Creation Tests


def test_create_rfq_from_approved_requisition(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    assert result is not None
    assert result.organization_id == scenario["organization"].id
    assert result.requisition_id == scenario["requisition"].id
    assert result.created_by_id == scenario["requester"].id
    assert result.status == "draft"
    assert result.currency_code == "INR"
    assert result.rfq_number.startswith("RFQ-")
    assert len(result.items) == 1
    assert len(result.invited_vendors) == 1

    item = result.items[0]

    assert item.item_name == "Business Laptop"
    assert item.category == "IT Equipment"
    assert item.quantity == Decimal("2.000")
    assert item.unit_of_measure == "unit"
    assert item.estimated_unit_price == Decimal("500.00")
    assert item.tax_rate == Decimal("18.00")
    assert item.source_requisition_item_id == (
        scenario["requisition_item"].id
    )

    invitation = result.invited_vendors[0]

    assert invitation.vendor_id == scenario["vendor_one"].id
    assert invitation.status == "pending"
    assert invitation.invited_at is None


def test_create_rfq_rejects_unapproved_requisition(
    db_session,
    scenario,
):
    scenario["requisition"].status = "submitted"
    db_session.commit()

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="approved requisition",
    ):
        service.create_rfq(
            create_payload(scenario),
            scenario["organization"].id,
            scenario["requester"].id,
        )

    assert db_session.query(RequestForQuotation).count() == 0


def test_create_rfq_rejects_unapproved_workflow(
    db_session,
    scenario,
):
    scenario["approval_instance"].status = "pending"
    db_session.commit()

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="approval workflow is not completed",
    ):
        service.create_rfq(
            create_payload(scenario),
            scenario["organization"].id,
            scenario["requester"].id,
        )

    assert db_session.query(RequestForQuotation).count() == 0


def test_create_rfq_rejects_duplicate_vendor_ids(
    db_session,
    scenario,
):
    vendor_id = scenario["vendor_one"].id

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="Duplicate vendor IDs",
    ):
        service.create_rfq(
            create_payload(
                scenario,
                [vendor_id, vendor_id],
            ),
            scenario["organization"].id,
            scenario["requester"].id,
        )

    assert db_session.query(RequestForQuotation).count() == 0


def test_create_rfq_rejects_inactive_vendor(
    db_session,
    scenario,
):
    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="inactive or do not belong",
    ):
        service.create_rfq(
            create_payload(
                scenario,
                [scenario["inactive_vendor"].id],
            ),
            scenario["organization"].id,
            scenario["requester"].id,
        )

    assert db_session.query(RequestForQuotation).count() == 0


def test_create_rfq_rejects_naive_deadline(
    db_session,
    scenario,
):
    payload = create_payload(scenario)
    payload.response_deadline = datetime.now() + timedelta(days=7)

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="timezone information",
    ):
        service.create_rfq(
            payload,
            scenario["organization"].id,
            scenario["requester"].id,
        )


def test_create_rfq_rejects_missing_requisition(
    db_session,
    scenario,
):
    payload = create_payload(scenario)
    payload.requisition_id = uuid4()

    service = RFQService(db_session)

    with pytest.raises(
        LookupError,
        match="Requisition not found",
    ):
        service.create_rfq(
            payload,
            scenario["organization"].id,
            scenario["requester"].id,
        )


def test_create_rfq_rejects_requisition_without_items(
    db_session,
    scenario,
):
    db_session.query(RequisitionItem).filter(
        RequisitionItem.requisition_id
        == scenario["requisition"].id
    ).delete()

    db_session.commit()

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="does not contain any items",
    ):
        service.create_rfq(
            create_payload(scenario),
            scenario["organization"].id,
            scenario["requester"].id,
        )


def test_create_rfq_rejects_missing_approval_instance(
    db_session,
    scenario,
):
    db_session.query(ApprovalInstance).filter(
        ApprovalInstance.requisition_id
        == scenario["requisition"].id
    ).delete()

    db_session.commit()

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="approval record was not found",
    ):
        service.create_rfq(
            create_payload(scenario),
            scenario["organization"].id,
            scenario["requester"].id,
        )


# RFQ Retrieval and Organization Isolation Tests


def test_get_rfq_returns_none_for_other_organization(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    other_organization = Organization(
        name="Other Organization",
        slug=f"other-{uuid4().hex[:8]}",
        is_active=True,
    )
    db_session.add(other_organization)
    db_session.commit()

    service = RFQService(db_session)

    assert service.get_rfq(
        result.id,
        other_organization.id,
    ) is None


def test_list_rfqs_is_organization_scoped(
    db_session,
    scenario,
):
    create_rfq(db_session, scenario)

    service = RFQService(db_session)

    results = service.list_rfqs(
        scenario["organization"].id,
    )

    assert len(results) == 1
    assert results[0].organization_id == scenario["organization"].id


def test_list_by_requisition_returns_matching_rfqs(
    db_session,
    scenario,
):
    create_rfq(db_session, scenario)
    create_rfq(
        db_session,
        scenario,
        [scenario["vendor_two"].id],
    )

    service = RFQService(db_session)

    results = service.list_by_requisition(
        scenario["requisition"].id,
        scenario["organization"].id,
    )

    assert len(results) == 2
    assert all(
        rfq.requisition_id == scenario["requisition"].id
        for rfq in results
    )


# RFQ Update Tests


def test_update_draft_rfq(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    service = RFQService(db_session)

    updated = service.update_rfq(
        result.id,
        scenario["organization"].id,
        RFQUpdate(
            title="Updated Laptop RFQ",
            description="Updated quotation requirements",
        ),
    )

    assert updated is not None
    assert updated.title == "Updated Laptop RFQ"
    assert updated.description == "Updated quotation requirements"
    assert updated.status == "draft"


def test_update_rfq_rejects_naive_deadline(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="timezone information",
    ):
        service.update_rfq(
            result.id,
            scenario["organization"].id,
            RFQUpdate(
                response_deadline=(
                    datetime.now() + timedelta(days=5)
                ),
            ),
        )


def test_update_rfq_returns_none_for_missing_rfq(
    db_session,
    scenario,
):
    service = RFQService(db_session)

    result = service.update_rfq(
        uuid4(),
        scenario["organization"].id,
        RFQUpdate(title="Updated RFQ"),
    )

    assert result is None


# Vendor Invitation Tests


def test_add_vendors_to_draft_rfq(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    service = RFQService(db_session)

    invitations = service.add_vendors(
        result.id,
        scenario["organization"].id,
        [scenario["vendor_two"].id],
    )

    assert invitations is not None
    assert len(invitations) == 2

    vendor_ids = {item.vendor_id for item in invitations}

    assert scenario["vendor_one"].id in vendor_ids
    assert scenario["vendor_two"].id in vendor_ids


def test_add_vendors_rejects_existing_vendor(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="already been added",
    ):
        service.add_vendors(
            result.id,
            scenario["organization"].id,
            [scenario["vendor_one"].id],
        )


def test_add_vendors_rejects_duplicate_ids(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)
    vendor_id = scenario["vendor_two"].id

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="Duplicate vendor IDs",
    ):
        service.add_vendors(
            result.id,
            scenario["organization"].id,
            [vendor_id, vendor_id],
        )


def test_get_vendor_invitations(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    service = RFQService(db_session)

    invitations = service.get_vendor_invitations(
        result.id,
        scenario["organization"].id,
    )

    assert invitations is not None
    assert len(invitations) == 1
    assert invitations[0].status == "pending"


# RFQ Publication Tests


def test_publish_rfq_updates_status_and_invitations(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    # SQLite does not preserve timezone information when reading
    # DateTime(timezone=True). Restore the aware value in this session
    # so the service's timezone validation is tested correctly.
    result.response_deadline = future_deadline()
    db_session.flush()

    service = RFQService(db_session)

    published = service.publish_rfq(
        result.id,
        scenario["organization"].id,
    )

    assert published is not None
    assert published.status == "published"
    assert published.published_at is not None

    invitation = published.invited_vendors[0]

    assert invitation.status == "invited"
    assert invitation.invited_at is not None


def test_publish_rfq_rejects_missing_rfq(
    db_session,
    scenario,
):
    service = RFQService(db_session)

    result = service.publish_rfq(
        uuid4(),
        scenario["organization"].id,
    )

    assert result is None


def test_publish_rfq_rejects_rfq_without_items(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    db_session.query(RequestForQuotationItem).filter(
        RequestForQuotationItem.rfq_id == result.id
    ).delete()

    result.response_deadline = future_deadline()
    db_session.commit()

    # Restore the aware deadline after SQLite reload.
    result.response_deadline = future_deadline()
    db_session.flush()

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="at least one item",
    ):
        service.publish_rfq(
            result.id,
            scenario["organization"].id,
        )


def test_publish_rfq_rejects_rfq_without_vendors(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    db_session.query(RequestForQuotationVendor).filter(
        RequestForQuotationVendor.rfq_id == result.id
    ).delete()

    result.response_deadline = future_deadline()
    db_session.commit()

    result.response_deadline = future_deadline()
    db_session.flush()

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="At least one vendor",
    ):
        service.publish_rfq(
            result.id,
            scenario["organization"].id,
        )


# RFQ Closure and Cancellation Tests


def test_close_published_rfq(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    result.response_deadline = future_deadline()
    db_session.flush()

    service = RFQService(db_session)

    published = service.publish_rfq(
        result.id,
        scenario["organization"].id,
    )

    assert published.status == "published"

    closed = service.close_rfq(
        result.id,
        scenario["organization"].id,
    )

    assert closed is not None
    assert closed.status == "closed"
    assert closed.closed_at is not None


def test_close_rfq_rejects_draft_status(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="Only published RFQs",
    ):
        service.close_rfq(
            result.id,
            scenario["organization"].id,
        )


def test_cancel_draft_rfq(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    service = RFQService(db_session)

    cancelled = service.cancel_rfq(
        result.id,
        scenario["organization"].id,
    )

    assert cancelled is not None
    assert cancelled.status == "cancelled"
    assert cancelled.closed_at is not None

    invitation = cancelled.invited_vendors[0]

    assert invitation.status == "withdrawn"


def test_cancel_published_rfq_withdraws_pending_invitations(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    result.response_deadline = future_deadline()
    db_session.flush()

    service = RFQService(db_session)

    service.publish_rfq(
        result.id,
        scenario["organization"].id,
    )

    cancelled = service.cancel_rfq(
        result.id,
        scenario["organization"].id,
    )

    assert cancelled is not None
    assert cancelled.status == "cancelled"

    invitation = cancelled.invited_vendors[0]

    assert invitation.status == "withdrawn"


def test_cancel_rfq_rejects_closed_status(
    db_session,
    scenario,
):
    result = create_rfq(db_session, scenario)

    result.status = "closed"
    db_session.commit()

    service = RFQService(db_session)

    with pytest.raises(
        ValueError,
        match="Only draft or published",
    ):
        service.cancel_rfq(
            result.id,
            scenario["organization"].id,
        )


def test_cancel_rfq_returns_none_for_missing_rfq(
    db_session,
    scenario,
):
    service = RFQService(db_session)

    result = service.cancel_rfq(
        uuid4(),
        scenario["organization"].id,
    )

    assert result is None
