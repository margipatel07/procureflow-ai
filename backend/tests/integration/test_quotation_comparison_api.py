pytest_plugins = ("test_supplier_quotation_api",)

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from app.models.rfq import RequestForQuotation


def _create_comparison_quotation(client, headers, data):
    rfq = data["rfq"]
    rfq_item = rfq.items[0]

    payload = {
        "rfq_vendor_id": str(data["invitation"].id),
        "quotation_date": datetime.now(timezone.utc).date().isoformat(),
        "valid_until": (
            datetime.now(timezone.utc) + timedelta(days=30)
        ).date().isoformat(),
        "delivery_lead_time_days": 14,
        "payment_terms": "Net 30",
        "delivery_terms": "Delivered to buyer location",
        "notes": "Comparison integration test",
        "items": [
            {
                "rfq_item_id": str(rfq_item.id),
                "item_description": "Office Chair",
                "quoted_quantity": str(rfq_item.quantity),
                "unit_price": "600.00",
                "tax_rate": "18.00",
            }
        ],
    }

    return client.post(
        "/api/v1/supplier-quotations",
        json=payload,
        headers=headers,
    )


def test_comparison_returns_submitted_quotations_only(
    client,
    requester_headers,
    quotation_rfq,
    db_session,
):
    created = _create_comparison_quotation(
        client,
        requester_headers,
        quotation_rfq,
    )
    assert created.status_code == 201, created.text

    quotation_id = created.json()["id"]

    rfq = quotation_rfq["rfq"]
    rfq.response_deadline = datetime.now(timezone.utc) + timedelta(days=7)
    db_session.flush()

    submitted = client.post(
        f"/api/v1/supplier-quotations/{quotation_id}/submit",
        headers=requester_headers,
    )
    assert submitted.status_code == 200, submitted.text

    response = client.get(
        f"/api/v1/quotation-comparisons/by-rfq/{rfq.id}",
        headers=requester_headers,
    )

    assert response.status_code == 200, response.text

    body = response.json()
    assert body["quotation_count"] == 1
    assert len(body["quotations"]) == 1
    assert body["quotations"][0]["quotation_id"] == quotation_id
    assert body["quotations"][0]["is_lowest_total"] is True
    assert body["lowest_total_quotation_id"] == quotation_id

    item = body["items"][0]
    assert len(item["quotations"]) == 1
    assert item["quotations"][0]["is_lowest_unit_price"] is True
    assert item["quotations"][0]["is_lowest_line_total"] is True
    assert Decimal(str(item["quotations"][0]["unit_price"])) == Decimal("600.00")


def test_comparison_excludes_draft_quotations(
    client,
    requester_headers,
    quotation_rfq,
):
    created = _create_comparison_quotation(
        client,
        requester_headers,
        quotation_rfq,
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "draft"

    response = client.get(
        f"/api/v1/quotation-comparisons/by-rfq/{quotation_rfq['rfq'].id}",
        headers=requester_headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()

    assert body["quotation_count"] == 0
    assert body["quotations"] == []
    assert body["lowest_total_quotation_id"] is None
    assert body["items"][0]["quotations"] == []


def test_comparison_requires_authentication(
    client,
    quotation_rfq,
):
    response = client.get(
        f"/api/v1/quotation-comparisons/by-rfq/{quotation_rfq['rfq'].id}"
    )

    assert response.status_code == 401


def test_comparison_returns_404_for_unknown_rfq(
    client,
    requester_headers,
):
    response = client.get(
        f"/api/v1/quotation-comparisons/by-rfq/{uuid4()}",
        headers=requester_headers,
    )

    assert response.status_code == 404
