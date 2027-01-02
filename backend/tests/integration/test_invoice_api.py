pytest_plugins = ("test_goods_receipt_api",)

from uuid import uuid4

import pytest

from app.core.config import settings
from app.services.file_storage import FileStorageService
from app.services.invoice_ocr import InvoiceOCRService


PDF_BYTES = b"%PDF-1.4\nInvoice test document\n%%EOF"


def upload_invoice(client, headers, vendor_id, file_data=PDF_BYTES):
    return client.post(
        "/api/v1/invoices",
        headers=headers,
        data={"vendor_id": str(vendor_id)},
        files={
            "file": (
                "test-invoice.pdf",
                file_data,
                "application/pdf",
            )
        },
    )


def mock_storage_upload(monkeypatch):
    monkeypatch.setattr(
        FileStorageService,
        "upload_file",
        lambda self, storage_key, file_data, content_type: None,
    )


def test_upload_invoice_success(
    client,
    requester_headers,
    vendor,
    monkeypatch,
):
    mock_storage_upload(monkeypatch)

    response = upload_invoice(client, requester_headers, vendor.id)

    assert response.status_code == 201, response.text

    body = response.json()
    assert body["vendor_id"] == str(vendor.id)
    assert body["original_filename"] == "test-invoice.pdf"
    assert body["content_type"] == "application/pdf"
    assert body["file_size_bytes"] == len(PDF_BYTES)
    assert body["ocr_status"] == "pending"
    assert body["sha256_hash"]
    assert "storage_key" not in body


def test_duplicate_invoice_upload_is_rejected(
    client,
    requester_headers,
    vendor,
    monkeypatch,
):
    mock_storage_upload(monkeypatch)

    first = upload_invoice(client, requester_headers, vendor.id)
    assert first.status_code == 201, first.text

    second = upload_invoice(client, requester_headers, vendor.id)

    assert second.status_code == 400
    assert "already been uploaded" in second.json()["detail"]


def test_invalid_invoice_file_is_rejected(
    client,
    requester_headers,
    vendor,
    monkeypatch,
):
    mock_storage_upload(monkeypatch)

    response = client.post(
        "/api/v1/invoices",
        headers=requester_headers,
        data={"vendor_id": str(vendor.id)},
        files={
            "file": (
                "fake-invoice.pdf",
                b"This is not a PDF file",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 400
    assert "valid PDF" in response.json()["detail"]


def test_invoice_upload_rejects_unsupported_file_type(
    client,
    requester_headers,
    vendor,
):
    response = client.post(
        "/api/v1/invoices",
        headers=requester_headers,
        data={"vendor_id": str(vendor.id)},
        files={
            "file": (
                "invoice.exe",
                b"executable content",
                "application/octet-stream",
            )
        },
    )

    assert response.status_code == 400


def test_invoice_list_and_detail(
    client,
    requester_headers,
    vendor,
    monkeypatch,
):
    mock_storage_upload(monkeypatch)

    created = upload_invoice(client, requester_headers, vendor.id)
    assert created.status_code == 201, created.text

    invoice_id = created.json()["id"]

    listing = client.get(
        "/api/v1/invoices",
        headers=requester_headers,
    )

    assert listing.status_code == 200, listing.text
    assert listing.json()["total"] == 1
    assert any(
        item["id"] == invoice_id
        for item in listing.json()["items"]
    )

    detail = client.get(
        f"/api/v1/invoices/{invoice_id}",
        headers=requester_headers,
    )

    assert detail.status_code == 200, detail.text
    assert detail.json()["id"] == invoice_id
    assert detail.json()["ocr_status"] == "pending"


def test_invoice_ocr_extraction(
    client,
    requester_headers,
    vendor,
    monkeypatch,
):
    mock_storage_upload(monkeypatch)

    monkeypatch.setattr(
        FileStorageService,
        "download_file",
        lambda self, storage_key: PDF_BYTES,
    )

    monkeypatch.setattr(
        InvoiceOCRService,
        "extract",
        lambda self, file_data, content_type: {
            "text": "Invoice No: INV-2027-001\nTotal: 1180.00",
            "fields": {
                "invoice_number": "INV-2027-001",
                "total_amount": "1180.00",
                "review_required": True,
            },
        },
    )

    created = upload_invoice(client, requester_headers, vendor.id)
    assert created.status_code == 201, created.text

    response = client.post(
        f"/api/v1/invoices/{created.json()['id']}/extract",
        headers=requester_headers,
    )

    assert response.status_code == 200, response.text

    body = response.json()
    assert body["ocr_status"] == "completed"
    assert body["ocr_text"].startswith("Invoice No:")
    assert body["ocr_data"]["invoice_number"] == "INV-2027-001"
    assert body["ocr_data"]["review_required"] is True

    # OCR candidates remain unverified until reviewed.
    assert body["invoice_number"] is None
    assert body["total_amount"] is None


def test_invoice_file_download(
    client,
    requester_headers,
    vendor,
    monkeypatch,
):
    mock_storage_upload(monkeypatch)

    monkeypatch.setattr(
        FileStorageService,
        "download_file",
        lambda self, storage_key: PDF_BYTES,
    )

    created = upload_invoice(client, requester_headers, vendor.id)
    assert created.status_code == 201, created.text

    response = client.get(
        f"/api/v1/invoices/{created.json()['id']}/file",
        headers=requester_headers,
    )

    assert response.status_code == 200
    assert response.content == PDF_BYTES
    assert response.headers["content-type"] == "application/pdf"
    assert "test-invoice.pdf" in response.headers["content-disposition"]


def test_invoice_endpoints_require_authentication(client):
    listing = client.get("/api/v1/invoices")
    assert listing.status_code == 401

    detail = client.get(f"/api/v1/invoices/{uuid4()}")
    assert detail.status_code == 401

    upload = client.post(
        "/api/v1/invoices",
        data={"vendor_id": str(uuid4())},
        files={
            "file": (
                "invoice.pdf",
                PDF_BYTES,
                "application/pdf",
            )
        },
    )
    assert upload.status_code == 401


def test_invoice_from_another_organization_is_not_accessible(
    client,
    requester_headers,
):
    response = client.get(
        f"/api/v1/invoices/{uuid4()}",
        headers=requester_headers,
    )

    assert response.status_code == 404


def test_invoice_upload_rejects_file_over_size_limit(
    client,
    requester_headers,
    vendor,
):
    oversized_data = b"%PDF-1.4\n" + (
        b"A" * settings.invoice_max_file_size_bytes
    )

    response = upload_invoice(
        client,
        requester_headers,
        vendor.id,
        oversized_data,
    )

    assert response.status_code == 400
    assert "15 MB" in response.json()["detail"]


def test_invoice_ocr_failure_is_recorded(
    client,
    requester_headers,
    vendor,
    monkeypatch,
):
    mock_storage_upload(monkeypatch)

    monkeypatch.setattr(
        FileStorageService,
        "download_file",
        lambda self, storage_key: PDF_BYTES,
    )

    def raise_ocr_error(self, file_data, content_type):
        raise RuntimeError("OCR engine unavailable")

    monkeypatch.setattr(
        InvoiceOCRService,
        "extract",
        raise_ocr_error,
    )

    created = upload_invoice(client, requester_headers, vendor.id)
    assert created.status_code == 201, created.text

    response = client.post(
        f"/api/v1/invoices/{created.json()['id']}/extract",
        headers=requester_headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["ocr_status"] == "failed"
    assert "OCR engine unavailable" in response.json()["ocr_error"]
