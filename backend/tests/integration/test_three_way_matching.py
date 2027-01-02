pytest_plugins = ("test_goods_receipt_api",)

from decimal import Decimal

from test_goods_receipt_api import (
    create_issued_purchase_order,
    create_receipt,
)
from app.services.file_storage import FileStorageService


PDF_BYTES = b"%PDF-1.4\nThree way matching test\n%%EOF"


def mock_storage_upload(monkeypatch):
    monkeypatch.setattr(
        FileStorageService,
        "upload_file",
        lambda self, storage_key, file_data, content_type: None,
    )


def create_linked_invoice(
    client,
    headers,
    vendor_id,
    purchase_order_id,
    monkeypatch,
):
    mock_storage_upload(monkeypatch)

    response = client.post(
        "/api/v1/invoices",
        headers=headers,
        data={
            "vendor_id": str(vendor_id),
            "purchase_order_id": str(purchase_order_id),
        },
        files={
            "file": (
                "matching-invoice.pdf",
                PDF_BYTES,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 201, response.text
    return response.json()


def add_invoice_line(
    client,
    headers,
    invoice_id,
    purchase_order_item_id,
    quantity,
    unit_price,
    tax_rate,
):
    return client.put(
        f"/api/v1/invoices/{invoice_id}/items",
        headers=headers,
        json={
            "items": [
                {
                    "purchase_order_item_id": purchase_order_item_id,
                    "item_description": "Test invoice line",
                    "quantity": str(quantity),
                    "unit_price": str(unit_price),
                    "tax_rate": str(tax_rate),
                }
            ]
        },
    )


def test_three_way_match_success(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
    monkeypatch,
):
    purchase_order_id, item_id = create_issued_purchase_order(
        client,
        db_session,
        requester_headers,
        quotation_rfq,
    )

    po_response = client.get(
        f"/api/v1/purchase-orders/{purchase_order_id}",
        headers=requester_headers,
    )
    assert po_response.status_code == 200, po_response.text

    po_item = po_response.json()["items"][0]

    receipt = create_receipt(
        client,
        requester_headers,
        purchase_order_id,
        item_id,
        "2.000",
    )
    assert receipt.status_code == 201, receipt.text

    invoice = create_linked_invoice(
        client,
        requester_headers,
        po_response.json()["vendor_id"],
        purchase_order_id,
        monkeypatch,
    )

    lines = add_invoice_line(
        client,
        requester_headers,
        invoice["id"],
        item_id,
        "2.000",
        po_item["unit_price"],
        po_item["tax_rate"],
    )
    assert lines.status_code == 200, lines.text
    assert len(lines.json()["items"]) == 1
    assert lines.json()["items"][0]["verified"] is True

    match = client.post(
        f"/api/v1/three-way-matches/invoices/{invoice['id']}/run",
        headers=requester_headers,
    )

    assert match.status_code == 200, match.text
    assert match.json()["status"] == "matched"
    assert Decimal(match.json()["matched_amount"]) > Decimal("0")
    assert Decimal(match.json()["variance_amount"]) == Decimal("0.00")


def test_three_way_match_partial_invoice(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
    monkeypatch,
):
    purchase_order_id, item_id = create_issued_purchase_order(
        client,
        db_session,
        requester_headers,
        quotation_rfq,
    )

    po_response = client.get(
        f"/api/v1/purchase-orders/{purchase_order_id}",
        headers=requester_headers,
    )
    assert po_response.status_code == 200, po_response.text

    po_item = po_response.json()["items"][0]

    receipt = create_receipt(
        client,
        requester_headers,
        purchase_order_id,
        item_id,
        "1.000",
    )
    assert receipt.status_code == 201, receipt.text

    invoice = create_linked_invoice(
        client,
        requester_headers,
        po_response.json()["vendor_id"],
        purchase_order_id,
        monkeypatch,
    )

    lines = add_invoice_line(
        client,
        requester_headers,
        invoice["id"],
        item_id,
        "1.000",
        po_item["unit_price"],
        po_item["tax_rate"],
    )
    assert lines.status_code == 200, lines.text

    match = client.post(
        f"/api/v1/three-way-matches/invoices/{invoice['id']}/run",
        headers=requester_headers,
    )

    assert match.status_code == 200, match.text
    assert match.json()["status"] == "partially_matched"


def test_three_way_match_rejects_quantity_above_received(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
    monkeypatch,
):
    purchase_order_id, item_id = create_issued_purchase_order(
        client,
        db_session,
        requester_headers,
        quotation_rfq,
    )

    po_response = client.get(
        f"/api/v1/purchase-orders/{purchase_order_id}",
        headers=requester_headers,
    )
    assert po_response.status_code == 200, po_response.text

    po_item = po_response.json()["items"][0]

    receipt = create_receipt(
        client,
        requester_headers,
        purchase_order_id,
        item_id,
        "0.500",
    )
    assert receipt.status_code == 201, receipt.text

    invoice = create_linked_invoice(
        client,
        requester_headers,
        po_response.json()["vendor_id"],
        purchase_order_id,
        monkeypatch,
    )

    lines = add_invoice_line(
        client,
        requester_headers,
        invoice["id"],
        item_id,
        "1.000",
        po_item["unit_price"],
        po_item["tax_rate"],
    )
    assert lines.status_code == 200, lines.text

    match = client.post(
        f"/api/v1/three-way-matches/invoices/{invoice['id']}/run",
        headers=requester_headers,
    )

    assert match.status_code == 200, match.text
    assert match.json()["status"] == "exception"
    assert match.json()["match_details"]["exceptions"]
