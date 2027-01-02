pytest_plugins = ("test_three_way_matching",)

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models.user import User
from test_three_way_matching import (
    add_invoice_line,
    create_linked_invoice,
)
from test_goods_receipt_api import (
    create_issued_purchase_order,
    create_receipt,
)


@pytest.fixture
def finance_headers(client, db_session, approver):
    approver.role = "finance"
    db_session.commit()

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": approver.email,
            "password": "CorrectPassword123!",
            "organization_slug": "acme",
        },
    )
    assert response.status_code == 200, response.text

    return {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }


def create_matched_invoice(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
    monkeypatch,
    quantity="2.000",
    received_quantity="2.000",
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
        received_quantity,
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
        quantity,
        po_item["unit_price"],
        po_item["tax_rate"],
    )
    assert lines.status_code == 200, lines.text

    matched = client.post(
        f"/api/v1/three-way-matches/invoices/{invoice['id']}/run",
        headers=requester_headers,
    )
    assert matched.status_code == 200, matched.text

    return {
        "invoice": invoice,
        "purchase_order_id": purchase_order_id,
        "item_id": item_id,
        "po_item": po_item,
        "match": matched.json(),
    }


def test_finance_queue_contains_matched_invoice(
    client,
    db_session,
    requester_headers,
    finance_headers,
    quotation_rfq,
    monkeypatch,
):
    created = create_matched_invoice(
        client,
        db_session,
        requester_headers,
        quotation_rfq,
        monkeypatch,
    )

    response = client.get(
        "/api/v1/finance-approvals/queue",
        headers=finance_headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()

    assert body["total"] == 1
    assert any(
        item["invoice_id"] == created["invoice"]["id"]
        for item in body["items"]
    )


def test_finance_can_approve_matched_invoice(
    client,
    db_session,
    requester_headers,
    finance_headers,
    quotation_rfq,
    monkeypatch,
):
    created = create_matched_invoice(
        client,
        db_session,
        requester_headers,
        quotation_rfq,
        monkeypatch,
    )
    invoice_id = created["invoice"]["id"]

    response = client.post(
        f"/api/v1/finance-approvals/invoices/{invoice_id}/approve",
        headers=finance_headers,
        json={"remarks": "Verified by finance."},
    )

    assert response.status_code == 200, response.text
    body = response.json()

    assert body["status"] == "approved"
    assert body["payment_status"] == "ready"
    assert body["status"] == "approved"
    assert body["remarks"] == "Verified by finance."

    history = client.get(
        f"/api/v1/finance-approvals/invoices/{invoice_id}/history",
        headers=requester_headers,
    )
    assert history.status_code == 200, history.text
    assert len(history.json()["decisions"]) == 1
    assert history.json()["decisions"][0]["action"] == "approved"


def test_finance_can_reject_invoice_with_reason(
    client,
    db_session,
    requester_headers,
    finance_headers,
    quotation_rfq,
    monkeypatch,
):
    created = create_matched_invoice(
        client,
        db_session,
        requester_headers,
        quotation_rfq,
        monkeypatch,
    )
    invoice_id = created["invoice"]["id"]

    response = client.post(
        f"/api/v1/finance-approvals/invoices/{invoice_id}/reject",
        headers=finance_headers,
        json={"remarks": "Invoice requires clarification."},
    )

    assert response.status_code == 200, response.text
    body = response.json()

    assert body["status"] == "rejected"
    assert body["payment_status"] == "on_hold"
    assert body["status"] == "rejected"
    assert body["remarks"] == "Invoice requires clarification."


def test_duplicate_finance_decision_is_blocked(
    client,
    db_session,
    requester_headers,
    finance_headers,
    quotation_rfq,
    monkeypatch,
):
    created = create_matched_invoice(
        client,
        db_session,
        requester_headers,
        quotation_rfq,
        monkeypatch,
    )
    invoice_id = created["invoice"]["id"]

    first = client.post(
        f"/api/v1/finance-approvals/invoices/{invoice_id}/approve",
        headers=finance_headers,
        json={"remarks": "Approved."},
    )
    assert first.status_code == 200, first.text

    second = client.post(
        f"/api/v1/finance-approvals/invoices/{invoice_id}/reject",
        headers=finance_headers,
        json={"remarks": "Trying a second decision."},
    )

    assert second.status_code == 409, second.text


def test_invoice_uploader_cannot_approve_own_invoice(
    client,
    db_session,
    requester_headers,
    quotation_rfq,
    monkeypatch,
):
    created = create_matched_invoice(
        client,
        db_session,
        requester_headers,
        quotation_rfq,
        monkeypatch,
    )
    invoice_id = created["invoice"]["id"]

    response = client.post(
        f"/api/v1/finance-approvals/invoices/{invoice_id}/approve",
        headers=requester_headers,
        json={"remarks": "Self approval attempt."},
    )

    assert response.status_code == 409, response.text


def test_finance_decision_locks_invoice_matching_and_lines(
    client,
    db_session,
    requester_headers,
    finance_headers,
    quotation_rfq,
    monkeypatch,
):
    created = create_matched_invoice(
        client,
        db_session,
        requester_headers,
        quotation_rfq,
        monkeypatch,
    )
    invoice_id = created["invoice"]["id"]

    approved = client.post(
        f"/api/v1/finance-approvals/invoices/{invoice_id}/approve",
        headers=finance_headers,
        json={"remarks": "Approved for payment."},
    )
    assert approved.status_code == 200, approved.text

    edit_lines = add_invoice_line(
        client,
        requester_headers,
        invoice_id,
        created["item_id"],
        "2.000",
        created["po_item"]["unit_price"],
        created["po_item"]["tax_rate"],
    )
    assert edit_lines.status_code == 409, edit_lines.text

    rerun = client.post(
        f"/api/v1/three-way-matches/invoices/{invoice_id}/run",
        headers=requester_headers,
    )
    assert rerun.status_code == 409, rerun.text
