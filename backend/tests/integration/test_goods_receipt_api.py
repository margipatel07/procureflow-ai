pytest_plugins = ("test_purchase_order_api",)

from datetime import date
from decimal import Decimal
from uuid import uuid4

from test_purchase_order_api import (
    create_purchase_order,
    create_submitted_quotation,
)


def create_issued_purchase_order(
    client, db_session, headers, quotation_rfq
):
    quotation = create_submitted_quotation(
        client, headers, quotation_rfq, db_session
    )

    created = create_purchase_order(
        client, headers, quotation["id"]
    )
    assert created.status_code == 201, created.text

    purchase_order_id = created.json()["id"]

    issued = client.patch(
        f"/api/v1/purchase-orders/{purchase_order_id}/status",
        headers=headers,
        json={"status": "issued"},
    )
    assert issued.status_code == 200, issued.text

    detail = client.get(
        f"/api/v1/purchase-orders/{purchase_order_id}",
        headers=headers,
    )
    assert detail.status_code == 200, detail.text

    item_id = detail.json()["items"][0]["id"]

    return purchase_order_id, item_id


def create_receipt(
    client,
    headers,
    purchase_order_id,
    item_id,
    quantity,
):
    return client.post(
        "/api/v1/goods-receipts",
        headers=headers,
        json={
            "purchase_order_id": purchase_order_id,
            "received_date": date.today().isoformat(),
            "delivery_note_number": "DN-TEST-001",
            "notes": "Goods receipt integration test",
            "items": [
                {
                    "purchase_order_item_id": item_id,
                    "quantity_received": str(quantity),
                }
            ],
        },
    )


def test_partial_receipts_complete_purchase_order(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    purchase_order_id, item_id = create_issued_purchase_order(
        client, db_session, requester_headers, quotation_rfq
    )

    first = create_receipt(
        client, requester_headers, purchase_order_id, item_id, "0.750"
    )
    assert first.status_code == 201, first.text
    assert first.json()["receipt_number"].startswith("GR-")
    assert len(first.json()["items"]) == 1

    summary = client.get(
        f"/api/v1/goods-receipts/purchase-orders/{purchase_order_id}/summary",
        headers=requester_headers,
    )
    assert summary.status_code == 200, summary.text

    body = summary.json()
    assert body["overall_status"] == "partially_received"
    assert Decimal(str(body["items"][0]["ordered_quantity"])) == Decimal("2.000")
    assert Decimal(str(body["items"][0]["received_quantity"])) == Decimal("0.750")
    assert Decimal(str(body["items"][0]["outstanding_quantity"])) == Decimal("1.250")
    assert body["items"][0]["status"] == "partially_received"

    second = create_receipt(
        client, requester_headers, purchase_order_id, item_id, "1.250"
    )
    assert second.status_code == 201, second.text

    final_summary = client.get(
        f"/api/v1/goods-receipts/purchase-orders/{purchase_order_id}/summary",
        headers=requester_headers,
    )
    assert final_summary.status_code == 200, final_summary.text

    final_body = final_summary.json()
    assert final_body["overall_status"] == "fully_received"
    assert Decimal(str(final_body["items"][0]["received_quantity"])) == Decimal("2.000")
    assert Decimal(str(final_body["items"][0]["outstanding_quantity"])) == Decimal("0.000")
    assert final_body["items"][0]["status"] == "fully_received"


def test_cumulative_receipt_quantity_cannot_exceed_ordered_quantity(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    purchase_order_id, item_id = create_issued_purchase_order(
        client, db_session, requester_headers, quotation_rfq
    )

    first = create_receipt(
        client, requester_headers, purchase_order_id, item_id, "1.500"
    )
    assert first.status_code == 201, first.text

    excessive = create_receipt(
        client, requester_headers, purchase_order_id, item_id, "0.600"
    )
    assert excessive.status_code == 409, excessive.text

    summary = client.get(
        f"/api/v1/goods-receipts/purchase-orders/{purchase_order_id}/summary",
        headers=requester_headers,
    )
    assert summary.status_code == 200, summary.text
    assert Decimal(str(summary.json()["items"][0]["received_quantity"])) == Decimal("1.500")


def test_goods_receipt_rejected_for_draft_purchase_order(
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

    detail = client.get(
        f"/api/v1/purchase-orders/{purchase_order_id}",
        headers=requester_headers,
    )
    assert detail.status_code == 200, detail.text

    item_id = detail.json()["items"][0]["id"]

    response = create_receipt(
        client, requester_headers, purchase_order_id, item_id, "1.000"
    )
    assert response.status_code == 409, response.text


def test_goods_receipt_rejects_item_not_belonging_to_purchase_order(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    purchase_order_id, _ = create_issued_purchase_order(
        client, db_session, requester_headers, quotation_rfq
    )

    response = create_receipt(
        client,
        requester_headers,
        purchase_order_id,
        str(uuid4()),
        "1.000",
    )

    assert response.status_code == 409, response.text


def test_goods_receipt_rejects_duplicate_purchase_order_item_ids(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    purchase_order_id, item_id = create_issued_purchase_order(
        client, db_session, requester_headers, quotation_rfq
    )

    response = client.post(
        "/api/v1/goods-receipts",
        headers=requester_headers,
        json={
            "purchase_order_id": purchase_order_id,
            "received_date": date.today().isoformat(),
            "items": [
                {
                    "purchase_order_item_id": item_id,
                    "quantity_received": "0.500",
                },
                {
                    "purchase_order_item_id": item_id,
                    "quantity_received": "0.500",
                },
            ],
        },
    )

    assert response.status_code == 409, response.text


def test_goods_receipt_detail_and_list(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
):
    purchase_order_id, item_id = create_issued_purchase_order(
        client, db_session, requester_headers, quotation_rfq
    )

    created = create_receipt(
        client, requester_headers, purchase_order_id, item_id, "1.000"
    )
    assert created.status_code == 201, created.text

    receipt_id = created.json()["id"]

    detail = client.get(
        f"/api/v1/goods-receipts/{receipt_id}",
        headers=requester_headers,
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["id"] == receipt_id
    assert detail.json()["purchase_order_id"] == purchase_order_id

    listing = client.get(
        "/api/v1/goods-receipts",
        headers=requester_headers,
    )
    assert listing.status_code == 200, listing.text
    assert any(item["id"] == receipt_id for item in listing.json())


def test_goods_receipt_endpoints_require_authentication(
    client,
):
    listing = client.get("/api/v1/goods-receipts")
    assert listing.status_code == 401

    creation = client.post(
        "/api/v1/goods-receipts",
        json={
            "purchase_order_id": str(uuid4()),
            "received_date": date.today().isoformat(),
            "items": [
                {
                    "purchase_order_item_id": str(uuid4()),
                    "quantity_received": "1.000",
                }
            ],
        },
    )
    assert creation.status_code == 401
