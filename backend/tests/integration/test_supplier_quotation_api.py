pytest_plugins = ("test_rfq_api",)

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.models.rfq import RequestForQuotation, RequestForQuotationVendor


@pytest.fixture
def quotation_rfq(
    client,
    db_session,
    approved_requisition,
    requester_headers,
    vendor,
):
    response = client.post(
        "/api/v1/rfqs",
        headers=requester_headers,
        json={
            "requisition_id": str(approved_requisition),
            "title": "Supplier Quotation Integration RFQ",
            "description": "Integration test",
            "response_deadline": (
                datetime.now(timezone.utc) + timedelta(days=7)
            ).isoformat(),
            "vendor_ids": [str(vendor.id)],
        },
    )
    assert response.status_code == 201, response.text
    rfq_id = response.json()["id"]

    rfq = db_session.get(RequestForQuotation, UUID(rfq_id))
    rfq.response_deadline = datetime.now(timezone.utc) + timedelta(days=7)
    db_session.flush()

    published = client.post(
        f"/api/v1/rfqs/{rfq_id}/publish",
        headers=requester_headers,
    )
    assert published.status_code == 200, published.text

    rfq.response_deadline = datetime.now(timezone.utc) + timedelta(days=7)
    db_session.flush()

    invitation = (
        db_session.query(RequestForQuotationVendor)
        .filter_by(rfq_id=rfq.id)
        .one()
    )

    return {"rfq": rfq, "invitation": invitation}


def quotation_payload(data, **overrides):
    rfq_item = data["rfq"].items[0]

    payload = {
        "rfq_vendor_id": str(data["invitation"].id),
        "quotation_date": datetime.now(timezone.utc).date().isoformat(),
        "valid_until": (
            datetime.now(timezone.utc) + timedelta(days=30)
        ).date().isoformat(),
        "delivery_lead_time_days": 14,
        "payment_terms": "Net 30",
        "delivery_terms": "Delivered to buyer location",
        "notes": "Integration test quotation",
        "items": [
            {
                "rfq_item_id": str(rfq_item.id),
                "item_description": "Office Chair - Vendor Offer",
                "quoted_quantity": str(rfq_item.quantity),
                "unit_price": "600.00",
                "tax_rate": "18.00",
            }
        ],
    }
    payload.update(overrides)
    return payload


def create_quotation(client, headers, data):
    return client.post(
        "/api/v1/supplier-quotations",
        json=quotation_payload(data),
        headers=headers,
    )


def test_create_list_get_and_submit_supplier_quotation(
    client, requester_headers, quotation_rfq, db_session
):
    created = create_quotation(client, requester_headers, quotation_rfq)
    assert created.status_code == 201, created.text

    body = created.json()
    quotation_id = body["id"]

    assert body["status"] == "draft"
    assert Decimal(str(body["total_amount"])) == Decimal("1416.00")

    listed = client.get(
        "/api/v1/supplier-quotations",
        headers=requester_headers,
    )
    assert listed.status_code == 200, listed.text
    assert any(item["id"] == quotation_id for item in listed.json())

    detail = client.get(
        f"/api/v1/supplier-quotations/{quotation_id}",
        headers=requester_headers,
    )
    assert detail.status_code == 200, detail.text

    by_rfq = client.get(
        f"/api/v1/supplier-quotations/by-rfq/{quotation_rfq['rfq'].id}",
        headers=requester_headers,
    )
    assert by_rfq.status_code == 200, by_rfq.text
    assert any(item["id"] == quotation_id for item in by_rfq.json())

    quotation_rfq["rfq"].response_deadline = (
        datetime.now(timezone.utc) + timedelta(days=7)
    )
    db_session.flush()

    submitted = client.post(
        f"/api/v1/supplier-quotations/{quotation_id}/submit",
        headers=requester_headers,
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "submitted"

    db_session.refresh(quotation_rfq["invitation"])
    assert quotation_rfq["invitation"].status == "responded"

    duplicate_submit = client.post(
        f"/api/v1/supplier-quotations/{quotation_id}/submit",
        headers=requester_headers,
    )
    assert duplicate_submit.status_code == 409


def test_create_supplier_quotation_requires_authentication(
    client, quotation_rfq
):
    response = client.post(
        "/api/v1/supplier-quotations",
        json=quotation_payload(quotation_rfq),
    )
    assert response.status_code == 401


def test_member_can_read_and_update_supplier_quotation(
    client, requester_headers, approver_headers, quotation_rfq
):
    created = create_quotation(client, requester_headers, quotation_rfq)
    assert created.status_code == 201, created.text
    quotation_id = created.json()["id"]

    detail = client.get(
        f"/api/v1/supplier-quotations/{quotation_id}",
        headers=approver_headers,
    )
    assert detail.status_code == 200, detail.text

    updated = client.patch(
        f"/api/v1/supplier-quotations/{quotation_id}",
        json={"notes": "Updated by organization member"},
        headers=approver_headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["notes"] == "Updated by organization member"


def test_duplicate_supplier_quotation_is_rejected(
    client, requester_headers, quotation_rfq
):
    first = create_quotation(client, requester_headers, quotation_rfq)
    assert first.status_code == 201, first.text

    second = create_quotation(client, requester_headers, quotation_rfq)
    assert second.status_code == 409, second.text
