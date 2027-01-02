pytest_plugins = ("test_supplier_quotation_api",)

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest


def create_submitted_quotation(client, headers, quotation_rfq, db_session):
    rfq = quotation_rfq["rfq"]
    invitation = quotation_rfq["invitation"]
    rfq_item = rfq.items[0]

    created = client.post(
        "/api/v1/supplier-quotations",
        headers=headers,
        json={
            "rfq_vendor_id": str(invitation.id),
            "quotation_date": date.today().isoformat(),
            "valid_until": (date.today() + timedelta(days=30)).isoformat(),
            "delivery_lead_time_days": 14,
            "payment_terms": "Net 30",
            "delivery_terms": "Delivered to buyer location",
            "notes": "Purchase order integration test",
            "items": [
                {
                    "rfq_item_id": str(rfq_item.id),
                    "item_description": "Office Chair - Vendor Offer",
                    "quoted_quantity": str(rfq_item.quantity),
                    "unit_price": "600.00",
                    "tax_rate": "18.00",
                }
            ],
        },
    )
    assert created.status_code == 201, created.text

    rfq.response_deadline = datetime.now(timezone.utc) + timedelta(days=7)
    db_session.flush()

    submitted = client.post(
        f"/api/v1/supplier-quotations/{created.json()['id']}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "submitted"

    return submitted.json()


def create_purchase_order(client, headers, quotation_id, **overrides):
    payload = {
        "quotation_id": quotation_id,
        "order_date": date.today().isoformat(),
    }
    payload.update(overrides)

    return client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json=payload,
    )


def test_create_purchase_order_from_submitted_quotation(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    quotation = create_submitted_quotation(
        client, requester_headers, quotation_rfq, db_session
    )

    response = create_purchase_order(
        client,
        requester_headers,
        quotation["id"],
    )

    assert response.status_code == 201, response.text

    body = response.json()

    assert body["status"] == "draft"
    assert body["quotation_id"] == quotation["id"]
    assert body["rfq_id"] == str(quotation_rfq["rfq"].id)
    assert body["vendor_id"] == str(quotation_rfq["invitation"].vendor_id)
    assert body["currency_code"] == "INR"
    assert Decimal(str(body["subtotal"])) == Decimal("1200.00")
    assert Decimal(str(body["tax_amount"])) == Decimal("216.00")
    assert Decimal(str(body["total_amount"])) == Decimal("1416.00")

    expected_delivery = date.today() + timedelta(days=14)
    assert body["expected_delivery_date"] == expected_delivery.isoformat()


def test_purchase_order_detail_contains_quotation_item_snapshot(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    quotation = create_submitted_quotation(
        client, requester_headers, quotation_rfq, db_session
    )

    created = create_purchase_order(
        client, requester_headers, quotation["id"]
    )
    assert created.status_code == 201, created.text

    detail = client.get(
        f"/api/v1/purchase-orders/{created.json()['id']}",
        headers=requester_headers,
    )

    assert detail.status_code == 200, detail.text

    body = detail.json()
    assert len(body["items"]) == 1

    item = body["items"][0]
    assert item["rfq_item_id"] == str(quotation_rfq["rfq"].items[0].id)
    assert Decimal(str(item["quantity"])) == Decimal("2.000")
    assert Decimal(str(item["unit_price"])) == Decimal("600.00")
    assert Decimal(str(item["tax_rate"])) == Decimal("18.00")
    assert Decimal(str(item["line_total"])) == Decimal("1416.00")


def test_purchase_order_list_includes_created_order(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    quotation = create_submitted_quotation(
        client, requester_headers, quotation_rfq, db_session
    )

    created = create_purchase_order(
        client, requester_headers, quotation["id"]
    )
    assert created.status_code == 201, created.text

    response = client.get(
        "/api/v1/purchase-orders",
        headers=requester_headers,
    )

    assert response.status_code == 200, response.text
    assert any(
        item["id"] == created.json()["id"]
        for item in response.json()
    )


def test_one_quotation_cannot_generate_multiple_purchase_orders(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    quotation = create_submitted_quotation(
        client, requester_headers, quotation_rfq, db_session
    )

    first = create_purchase_order(
        client, requester_headers, quotation["id"]
    )
    assert first.status_code == 201, first.text

    second = create_purchase_order(
        client, requester_headers, quotation["id"]
    )
    assert second.status_code == 409, second.text


def test_draft_quotation_cannot_generate_purchase_order(
    client,
    requester_headers,
    quotation_rfq,
):
    rfq = quotation_rfq["rfq"]
    invitation = quotation_rfq["invitation"]
    rfq_item = rfq.items[0]

    created = client.post(
        "/api/v1/supplier-quotations",
        headers=requester_headers,
        json={
            "rfq_vendor_id": str(invitation.id),
            "quotation_date": date.today().isoformat(),
            "valid_until": (date.today() + timedelta(days=30)).isoformat(),
            "delivery_lead_time_days": 14,
            "items": [
                {
                    "rfq_item_id": str(rfq_item.id),
                    "item_description": "Draft quotation item",
                    "quoted_quantity": str(rfq_item.quantity),
                    "unit_price": "600.00",
                    "tax_rate": "18.00",
                }
            ],
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "draft"

    response = create_purchase_order(
        client,
        requester_headers,
        created.json()["id"],
    )

    assert response.status_code == 409, response.text


def test_purchase_order_can_be_issued_and_cannot_be_issued_twice(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    quotation = create_submitted_quotation(
        client, requester_headers, quotation_rfq, db_session
    )

    created = create_purchase_order(
        client, requester_headers, quotation["id"]
    )
    assert created.status_code == 201, created.text
    purchase_order_id = created.json()["id"]

    issued = client.patch(
        f"/api/v1/purchase-orders/{purchase_order_id}/status",
        headers=requester_headers,
        json={"status": "issued"},
    )

    assert issued.status_code == 200, issued.text
    assert issued.json()["status"] == "issued"
    assert issued.json()["issued_at"] is not None

    repeated = client.patch(
        f"/api/v1/purchase-orders/{purchase_order_id}/status",
        headers=requester_headers,
        json={"status": "issued"},
    )

    assert repeated.status_code == 409, repeated.text


def test_purchase_order_can_be_cancelled_while_draft(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    quotation = create_submitted_quotation(
        client, requester_headers, quotation_rfq, db_session
    )

    created = create_purchase_order(
        client, requester_headers, quotation["id"]
    )
    assert created.status_code == 201, created.text

    cancelled = client.patch(
        f"/api/v1/purchase-orders/{created.json()['id']}/status",
        headers=requester_headers,
        json={"status": "cancelled"},
    )

    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"


def test_purchase_order_creation_requires_authentication(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    quotation = create_submitted_quotation(
        client, requester_headers, quotation_rfq, db_session
    )

    response = create_purchase_order(
        client,
        {},
        quotation["id"],
    )

    assert response.status_code == 401


def test_purchase_order_items_remain_unchanged_after_quotation_edit(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    from uuid import UUID

    from app.models.supplier_quotation import SupplierQuotation

    quotation = create_submitted_quotation(
        client, requester_headers, quotation_rfq, db_session
    )

    created = create_purchase_order(
        client, requester_headers, quotation["id"]
    )
    assert created.status_code == 201, created.text

    purchase_order_id = created.json()["id"]

    source_quotation = db_session.get(
        SupplierQuotation,
        UUID(quotation["id"]),
    )
    assert source_quotation is not None

    source_item = source_quotation.items[0]

    # Simulate a later change to the supplier quotation.
    source_item.unit_price = Decimal("999.00")
    source_item.line_subtotal = Decimal("1998.00")
    source_item.tax_amount = Decimal("359.64")
    source_item.line_total = Decimal("2357.64")

    source_quotation.subtotal = Decimal("1998.00")
    source_quotation.tax_amount = Decimal("359.64")
    source_quotation.total_amount = Decimal("2357.64")

    db_session.commit()

    detail = client.get(
        f"/api/v1/purchase-orders/{purchase_order_id}",
        headers=requester_headers,
    )

    assert detail.status_code == 200, detail.text

    body = detail.json()

    # PO must retain the original quotation values as a snapshot.
    assert Decimal(str(body["subtotal"])) == Decimal("1200.00")
    assert Decimal(str(body["tax_amount"])) == Decimal("216.00")
    assert Decimal(str(body["total_amount"])) == Decimal("1416.00")

    assert len(body["items"]) == 1
    assert Decimal(str(body["items"][0]["unit_price"])) == Decimal("600.00")
    assert Decimal(str(body["items"][0]["line_total"])) == Decimal("1416.00")
