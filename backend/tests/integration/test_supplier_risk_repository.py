pytest_plugins = ("test_goods_receipt_api",)

from datetime import date
from decimal import Decimal
from uuid import uuid4

from app.models.catalogue_item import CatalogueItem
from app.models.requisition import RequisitionItem
from app.repositories.supplier_risk import SupplierRiskRepository

from test_goods_receipt_api import (
    create_issued_purchase_order,
    create_receipt,
)
from test_purchase_order_api import create_submitted_quotation


def attach_catalogue_item(db_session, organization, quotation_rfq):
    """Link the RFQ source requisition line to a real catalogue item."""
    requisition_id = quotation_rfq["rfq"].requisition_id

    requisition_item = (
        db_session.query(RequisitionItem)
        .filter_by(requisition_id=requisition_id)
        .one()
    )

    catalogue_item = CatalogueItem(
        organization_id=organization.id,
        name="Office Chair",
        sku=f"RISK-TEST-{uuid4().hex[:8]}",
        item_type="product",
        category="Office Supplies",
        unit_of_measure="unit",
        is_active=True,
    )

    db_session.add(catalogue_item)
    db_session.flush()

    requisition_item.catalogue_item_id = catalogue_item.id
    db_session.flush()

    return catalogue_item


def test_submitted_quotation_price_history(
    client,
    db_session,
    organization,
    requester_headers,
    quotation_rfq,
):
    catalogue_item = attach_catalogue_item(
        db_session, organization, quotation_rfq
    )

    quotation = create_submitted_quotation(
        client,
        requester_headers,
        quotation_rfq,
        db_session,
    )

    repository = SupplierRiskRepository(db_session)
    rows = repository.get_submitted_quotation_price_history(
        organization.id
    )

    matching = [
        row for row in rows
        if row.quotation_id == __import__("uuid").UUID(quotation["id"])
    ]

    assert len(matching) == 1

    row = matching[0]
    assert row.catalogue_item_id == catalogue_item.id
    assert row.catalogue_item_name == "Office Chair"
    assert row.vendor_name == "Acme Office Supplies"
    assert row.currency_code == "INR"
    assert Decimal(str(row.unit_price)) == Decimal("600.00")
    assert row.unit_of_measure == "unit"


def test_issued_purchase_order_price_history(
    client,
    db_session,
    organization,
    requester_headers,
    quotation_rfq,
):
    catalogue_item = attach_catalogue_item(
        db_session, organization, quotation_rfq
    )

    purchase_order_id, _ = create_issued_purchase_order(
        client,
        db_session,
        requester_headers,
        quotation_rfq,
    )

    from uuid import UUID

    repository = SupplierRiskRepository(db_session)
    rows = repository.get_issued_purchase_order_price_history(
        organization.id
    )

    matching = [
        row for row in rows
        if row.purchase_order_id == UUID(purchase_order_id)
    ]

    assert len(matching) == 1

    row = matching[0]
    assert row.catalogue_item_id == catalogue_item.id
    assert row.catalogue_item_name == "Office Chair"
    assert row.vendor_name == "Acme Office Supplies"
    assert row.currency_code == "INR"
    assert Decimal(str(row.unit_price)) == Decimal("600.00")
    assert Decimal(str(row.quantity)) == Decimal("2.000")
    assert row.unit_of_measure == "unit"


def test_issued_purchase_order_receipt_history(
    client,
    db_session,
    organization,
    requester_headers,
    quotation_rfq,
):
    attach_catalogue_item(db_session, organization, quotation_rfq)

    purchase_order_id, purchase_order_item_id = (
        create_issued_purchase_order(
            client,
            db_session,
            requester_headers,
            quotation_rfq,
        )
    )

    repository = SupplierRiskRepository(db_session)

    # An issued PO with no receipt must still appear in the result.
    before_receipt = (
        repository.get_issued_purchase_orders_with_receipts(
            organization.id
        )
    )

    unreceived = [
        row for row in before_receipt
        if str(row[0].id) == purchase_order_id
    ]

    assert len(unreceived) == 1
    assert str(unreceived[0][1].id) == purchase_order_item_id
    assert unreceived[0][3] is None
    assert unreceived[0][4] is None

    receipt_response = create_receipt(
        client,
        requester_headers,
        purchase_order_id,
        purchase_order_item_id,
        "0.750",
    )
    assert receipt_response.status_code == 201, receipt_response.text

    after_receipt = (
        repository.get_issued_purchase_orders_with_receipts(
            organization.id
        )
    )

    received = [
        row for row in after_receipt
        if str(row[0].id) == purchase_order_id
    ]

    assert len(received) == 1

    row = received[0]
    assert str(row[1].id) == purchase_order_item_id
    assert row[2] == "Acme Office Supplies"
    assert row[3] is not None
    assert row[4] is not None
    assert row[3].received_date == date.today()
    assert Decimal(str(row[4].quantity_received)) == Decimal("0.750")


def test_supplier_risk_repository_is_organization_scoped(
    client,
    db_session,
    organization,
    requester_headers,
    quotation_rfq,
):
    attach_catalogue_item(db_session, organization, quotation_rfq)

    create_submitted_quotation(
        client,
        requester_headers,
        quotation_rfq,
        db_session,
    )

    repository = SupplierRiskRepository(db_session)
    unrelated_organization_id = uuid4()

    assert (
        repository.get_submitted_quotation_price_history(
            unrelated_organization_id
        )
        == []
    )

    assert (
        repository.get_issued_purchase_order_price_history(
            unrelated_organization_id
        )
        == []
    )

    assert (
        repository.get_issued_purchase_orders_with_receipts(
            unrelated_organization_id
        )
        == []
    )
