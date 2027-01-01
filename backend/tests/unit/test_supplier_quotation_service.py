from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.db import Base
from app.models.rfq import (
    RequestForQuotation,
    RequestForQuotationItem,
    RequestForQuotationVendor,
)
from app.models.supplier_quotation import (
    SupplierQuotation,
    SupplierQuotationItem,
)
from app.models.organization import Organization
from app.schemas.rfq import RFQCreate
from app.schemas.supplier_quotation import (
    SupplierQuotationCreate,
    SupplierQuotationItemCreate,
    SupplierQuotationUpdate,
)
from app.services.rfq import RFQService
from app.services.supplier_quotation import SupplierQuotationService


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
        name="Quotation Test Organization",
        slug=f"quotation-test-{uuid4().hex[:8]}",
        is_active=True,
    )
    db_session.add(organization)
    db_session.flush()

    from app.models.approval import ApprovalInstance, ApprovalWorkflow
    from app.models.requisition import Requisition, RequisitionItem
    from app.models.user import User
    from app.models.vendor import Vendor

    requester = User(
        organization_id=organization.id,
        email=f"requester-{uuid4().hex[:8]}@example.com",
        full_name="Quotation Requester",
        password_hash="test-hash",
        role="admin",
        is_active=True,
    )
    db_session.add(requester)
    db_session.flush()

    workflow = ApprovalWorkflow(
        organization_id=organization.id,
        department_id=None,
        name="Quotation Test Workflow",
        description="Workflow for quotation tests",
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

    db_session.add_all([vendor_one, vendor_two])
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
    }


def future_deadline():
    return datetime.now(timezone.utc) + timedelta(days=7)


@pytest.fixture
def published_rfq(db_session, scenario):
    rfq_service = RFQService(db_session)

    payload = RFQCreate(
        requisition_id=scenario["requisition"].id,
        title="Laptop Quotation Request",
        description="Request for supplier quotations",
        response_deadline=future_deadline(),
        vendor_ids=[scenario["vendor_one"].id],
    )

    rfq = rfq_service.create_rfq(
        payload,
        scenario["organization"].id,
        scenario["requester"].id,
    )

    rfq.response_deadline = future_deadline()
    db_session.flush()

    published = rfq_service.publish_rfq(
        rfq.id,
        scenario["organization"].id,
    )

    assert published is not None
    assert published.status == "published"

    # SQLite drops timezone information on DateTime reload.
    # Restore the aware deadline for quotation service validation.
    published.response_deadline = future_deadline()
    db_session.flush()

    invitation = (
        db_session.query(RequestForQuotationVendor)
        .filter(
            RequestForQuotationVendor.rfq_id == published.id
        )
        .one()
    )

    rfq_item = (
        db_session.query(RequestForQuotationItem)
        .filter(
            RequestForQuotationItem.rfq_id == published.id
        )
        .one()
    )

    return {
        "rfq": published,
        "invitation": invitation,
        "rfq_item": rfq_item,
    }


def quotation_payload(published_rfq, **overrides):
    data = {
        "rfq_vendor_id": published_rfq["invitation"].id,
        "quotation_date": datetime.now(timezone.utc).date(),
        "valid_until": (datetime.now(timezone.utc) + timedelta(days=30)).date(),
        "delivery_lead_time_days": 14,
        "payment_terms": "Net 30",
        "delivery_terms": "Delivered to buyer location",
        "notes": "Quotation submitted for evaluation",
        "items": [
            SupplierQuotationItemCreate(
                rfq_item_id=published_rfq["rfq_item"].id,
                item_description="Business Laptop - Vendor Offer",
                quoted_quantity=Decimal("2.000"),
                unit_price=Decimal("600.00"),
                tax_rate=Decimal("18.00"),
            )
        ],
    }

    data.update(overrides)
    return SupplierQuotationCreate(**data)


def create_quotation(db_session, scenario, published_rfq):
    service = SupplierQuotationService(db_session)

    quotation = service.create_quotation(
        quotation_payload(published_rfq),
        scenario["organization"].id,
        scenario["requester"].id,
    )

    # SQLite drops timezone information after a database reload.
    # Restore an aware deadline for subsequent submission tests.
    published_rfq["rfq"].response_deadline = future_deadline()
    db_session.flush()

    return quotation


# Quotation Creation Tests


def test_create_draft_quotation(db_session, scenario, published_rfq):
    result = create_quotation(db_session, scenario, published_rfq)

    assert result is not None
    assert result.organization_id == scenario["organization"].id
    assert result.rfq_id == published_rfq["rfq"].id
    assert result.rfq_vendor_id == published_rfq["invitation"].id
    assert result.vendor_id == scenario["vendor_one"].id
    assert result.created_by_id == scenario["requester"].id
    assert result.status == "draft"
    assert result.currency_code == "INR"
    assert result.quotation_number.startswith("SQ-")
    assert len(result.items) == 1

    assert result.subtotal == Decimal("1200.00")
    assert result.tax_amount == Decimal("216.00")
    assert result.total_amount == Decimal("1416.00")

    item = result.items[0]

    assert item.rfq_item_id == published_rfq["rfq_item"].id
    assert item.quoted_quantity == Decimal("2.000")
    assert item.unit_price == Decimal("600.00")
    assert item.tax_rate == Decimal("18.00")
    assert item.line_subtotal == Decimal("1200.00")
    assert item.tax_amount == Decimal("216.00")
    assert item.line_total == Decimal("1416.00")

    assert published_rfq["invitation"].status == "invited"


def test_create_quotation_rejects_duplicate_invitation(
    db_session,
    scenario,
    published_rfq,
):
    create_quotation(db_session, scenario, published_rfq)

    service = SupplierQuotationService(db_session)

    with pytest.raises(
        ValueError,
        match="already exists",
    ):
        service.create_quotation(
            quotation_payload(published_rfq),
            scenario["organization"].id,
            scenario["requester"].id,
        )

    assert db_session.query(SupplierQuotation).count() == 1


def test_create_quotation_rejects_missing_rfq_item(
    db_session,
    scenario,
    published_rfq,
):
    payload = quotation_payload(
        published_rfq,
        items=[
            SupplierQuotationItemCreate(
                rfq_item_id=uuid4(),
                item_description="Unknown item",
                quoted_quantity=Decimal("2.000"),
                unit_price=Decimal("600.00"),
                tax_rate=Decimal("18.00"),
            )
        ],
    )

    service = SupplierQuotationService(db_session)

    with pytest.raises(
        ValueError,
        match="every RFQ item exactly once",
    ):
        service.create_quotation(
            payload,
            scenario["organization"].id,
            scenario["requester"].id,
        )

    assert db_session.query(SupplierQuotation).count() == 0


def test_create_quotation_rejects_quantity_mismatch(
    db_session,
    scenario,
    published_rfq,
):
    payload = quotation_payload(
        published_rfq,
        items=[
            SupplierQuotationItemCreate(
                rfq_item_id=published_rfq["rfq_item"].id,
                item_description="Business Laptop",
                quoted_quantity=Decimal("3.000"),
                unit_price=Decimal("600.00"),
                tax_rate=Decimal("18.00"),
            )
        ],
    )

    service = SupplierQuotationService(db_session)

    with pytest.raises(
        ValueError,
        match="quantity must match",
    ):
        service.create_quotation(
            payload,
            scenario["organization"].id,
            scenario["requester"].id,
        )

    assert db_session.query(SupplierQuotation).count() == 0


def test_create_quotation_rejects_non_published_rfq(
    db_session,
    scenario,
    published_rfq,
):
    published_rfq["rfq"].status = "draft"
    db_session.flush()

    service = SupplierQuotationService(db_session)

    with pytest.raises(
        ValueError,
        match="published RFQs",
    ):
        service.create_quotation(
            quotation_payload(published_rfq),
            scenario["organization"].id,
            scenario["requester"].id,
        )


def test_create_quotation_rejects_invalid_invitation_status(
    db_session,
    scenario,
    published_rfq,
):
    published_rfq["invitation"].status = "withdrawn"
    db_session.flush()

    service = SupplierQuotationService(db_session)

    with pytest.raises(
        ValueError,
        match="not eligible",
    ):
        service.create_quotation(
            quotation_payload(published_rfq),
            scenario["organization"].id,
            scenario["requester"].id,
        )


def test_create_quotation_rejects_expired_rfq_deadline(
    db_session,
    scenario,
    published_rfq,
):
    published_rfq["rfq"].response_deadline = (
        datetime.now(timezone.utc) - timedelta(days=1)
    )
    db_session.flush()

    service = SupplierQuotationService(db_session)

    with pytest.raises(
        ValueError,
        match="deadline has passed",
    ):
        service.create_quotation(
            quotation_payload(published_rfq),
            scenario["organization"].id,
            scenario["requester"].id,
        )


# Quotation Retrieval and Tenant Isolation Tests


def test_get_quotation_returns_none_for_other_organization(
    db_session,
    scenario,
    published_rfq,
):
    result = create_quotation(db_session, scenario, published_rfq)

    other_organization = Organization(
        name="Other Quotation Organization",
        slug=f"other-quotation-{uuid4().hex[:8]}",
        is_active=True,
    )
    db_session.add(other_organization)
    db_session.commit()

    service = SupplierQuotationService(db_session)

    assert service.get_quotation(
        result.id,
        other_organization.id,
    ) is None


def test_list_quotations_is_organization_scoped(
    db_session,
    scenario,
    published_rfq,
):
    create_quotation(db_session, scenario, published_rfq)

    service = SupplierQuotationService(db_session)

    results = service.list_quotations(
        scenario["organization"].id,
    )

    assert len(results) == 1
    assert results[0].organization_id == scenario["organization"].id


def test_list_by_rfq_returns_matching_quotations(
    db_session,
    scenario,
    published_rfq,
):
    create_quotation(db_session, scenario, published_rfq)

    service = SupplierQuotationService(db_session)

    results = service.list_by_rfq(
        published_rfq["rfq"].id,
        scenario["organization"].id,
    )

    assert len(results) == 1
    assert results[0].rfq_id == published_rfq["rfq"].id


def test_list_by_rfq_rejects_other_organization(
    db_session,
    scenario,
    published_rfq,
):
    other_organization = Organization(
        name="Other Organization",
        slug=f"other-org-{uuid4().hex[:8]}",
        is_active=True,
    )
    db_session.add(other_organization)
    db_session.commit()

    service = SupplierQuotationService(db_session)

    with pytest.raises(
        LookupError,
        match="RFQ not found",
    ):
        service.list_by_rfq(
            published_rfq["rfq"].id,
            other_organization.id,
        )


# Quotation Update Tests


def test_update_draft_quotation(
    db_session,
    scenario,
    published_rfq,
):
    result = create_quotation(db_session, scenario, published_rfq)

    service = SupplierQuotationService(db_session)

    updated = service.update_quotation(
        result.id,
        scenario["organization"].id,
        SupplierQuotationUpdate(
            payment_terms="Net 45",
            delivery_lead_time_days=21,
            notes="Updated quotation terms",
        ),
    )

    assert updated is not None
    assert updated.payment_terms == "Net 45"
    assert updated.delivery_lead_time_days == 21
    assert updated.notes == "Updated quotation terms"
    assert updated.status == "draft"


def test_update_quotation_recalculates_item_totals(
    db_session,
    scenario,
    published_rfq,
):
    result = create_quotation(db_session, scenario, published_rfq)

    service = SupplierQuotationService(db_session)

    updated = service.update_quotation(
        result.id,
        scenario["organization"].id,
        SupplierQuotationUpdate(
            items=[
                SupplierQuotationItemCreate(
                    rfq_item_id=published_rfq["rfq_item"].id,
                    item_description="Updated Laptop Offer",
                    quoted_quantity=Decimal("2.000"),
                    unit_price=Decimal("700.00"),
                    tax_rate=Decimal("18.00"),
                )
            ],
        ),
    )

    assert updated is not None
    assert updated.subtotal == Decimal("1400.00")
    assert updated.tax_amount == Decimal("252.00")
    assert updated.total_amount == Decimal("1652.00")
    assert updated.items[0].unit_price == Decimal("700.00")


def test_update_quotation_returns_none_for_missing_id(
    db_session,
    scenario,
):
    service = SupplierQuotationService(db_session)

    result = service.update_quotation(
        uuid4(),
        scenario["organization"].id,
        SupplierQuotationUpdate(notes="Updated"),
    )

    assert result is None


def test_update_submitted_quotation_is_rejected(
    db_session,
    scenario,
    published_rfq,
):
    result = create_quotation(db_session, scenario, published_rfq)

    result.status = "submitted"
    db_session.commit()

    service = SupplierQuotationService(db_session)

    with pytest.raises(
        ValueError,
        match="Only draft quotations",
    ):
        service.update_quotation(
            result.id,
            scenario["organization"].id,
            SupplierQuotationUpdate(notes="Not allowed"),
        )


# Quotation Submission Tests


def test_submit_quotation_updates_invitation_and_totals(
    db_session,
    scenario,
    published_rfq,
):
    result = create_quotation(db_session, scenario, published_rfq)

    service = SupplierQuotationService(db_session)

    submitted = service.submit_quotation(
        result.id,
        scenario["organization"].id,
    )

    assert submitted is not None
    assert submitted.status == "submitted"
    assert submitted.submitted_at is not None
    assert submitted.subtotal == Decimal("1200.00")
    assert submitted.tax_amount == Decimal("216.00")
    assert submitted.total_amount == Decimal("1416.00")

    invitation = db_session.query(RequestForQuotationVendor).filter(
        RequestForQuotationVendor.id == published_rfq["invitation"].id
    ).one()

    assert invitation.status == "responded"
    assert invitation.responded_at is not None

    item_count = db_session.query(SupplierQuotationItem).filter(
        SupplierQuotationItem.quotation_id == submitted.id
    ).count()

    assert item_count == 1


def test_submit_quotation_returns_none_for_missing_id(
    db_session,
    scenario,
):
    service = SupplierQuotationService(db_session)

    result = service.submit_quotation(
        uuid4(),
        scenario["organization"].id,
    )

    assert result is None


def test_submit_quotation_cannot_be_submitted_twice(
    db_session,
    scenario,
    published_rfq,
):
    result = create_quotation(db_session, scenario, published_rfq)

    service = SupplierQuotationService(db_session)

    service.submit_quotation(
        result.id,
        scenario["organization"].id,
    )

    with pytest.raises(
        ValueError,
        match="Only draft quotations",
    ):
        service.submit_quotation(
            result.id,
            scenario["organization"].id,
        )


def test_submit_quotation_preserves_existing_item_rows(
    db_session,
    scenario,
    published_rfq,
):
    result = create_quotation(db_session, scenario, published_rfq)
    original_item_id = result.items[0].id

    service = SupplierQuotationService(db_session)

    submitted = service.submit_quotation(
        result.id,
        scenario["organization"].id,
    )

    assert submitted is not None
    assert len(submitted.items) == 1
    assert submitted.items[0].id == original_item_id


def test_submit_quotation_rejects_closed_rfq(
    db_session,
    scenario,
    published_rfq,
):
    result = create_quotation(db_session, scenario, published_rfq)

    published_rfq["rfq"].status = "closed"
    db_session.flush()

    service = SupplierQuotationService(db_session)

    with pytest.raises(
        ValueError,
        match="published RFQs",
    ):
        service.submit_quotation(
            result.id,
            scenario["organization"].id,
        )
