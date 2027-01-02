import hashlib
import uuid
from pathlib import PurePath
from uuid import UUID

from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.invoice import Invoice
from app.models.purchase_order import PurchaseOrder
from app.models.vendor import Vendor
from app.repositories.invoice import InvoiceRepository
from app.services.file_storage import FileStorageService
from app.services.invoice_ocr import InvoiceOCRService


ALLOWED_FILE_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".webp": "image/webp",
}


class InvoiceService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = InvoiceRepository(db)
        self.storage = FileStorageService()
        self.ocr = InvoiceOCRService()

    @staticmethod
    def _validate_file(
        file_data: bytes,
        filename: str,
        content_type: str,
    ) -> tuple[str, str]:
        if not file_data:
            raise ValueError("Uploaded file is empty.")

        if len(file_data) > settings.invoice_max_file_size_bytes:
            raise ValueError("Invoice file exceeds the 15 MB upload limit.")

        extension = PurePath(filename.replace("\\", "/")).suffix.lower()
        expected_type = ALLOWED_FILE_TYPES.get(extension)

        if expected_type is None or content_type.lower() != expected_type:
            raise ValueError("Only PDF, JPEG, PNG, TIFF and WEBP files are allowed.")

        if expected_type == "application/pdf":
            if not file_data.startswith(b"%PDF-"):
                raise ValueError("Uploaded file is not a valid PDF.")
        else:
            try:
                with Image.open(__import__("io").BytesIO(file_data)) as image:
                    image.verify()
                    image_format = (image.format or "").upper()
            except (UnidentifiedImageError, OSError) as exc:
                raise ValueError("Uploaded image is invalid or corrupted.") from exc

            valid_formats = {
                "image/jpeg": {"JPEG"},
                "image/png": {"PNG"},
                "image/tiff": {"TIFF"},
                "image/webp": {"WEBP"},
            }
            if image_format not in valid_formats[expected_type]:
                raise ValueError("File content does not match its declared type.")

        safe_filename = PurePath(filename.replace("\\", "/")).name
        safe_filename = safe_filename.replace("\x00", "").strip()[:255]

        if not safe_filename:
            raise ValueError("A valid filename is required.")

        return safe_filename, expected_type

    def upload_invoice(
        self,
        organization_id: UUID,
        vendor_id: UUID,
        uploaded_by_id: UUID,
        file_data: bytes,
        filename: str,
        content_type: str,
        purchase_order_id: UUID | None = None,
    ) -> Invoice:
        safe_filename, validated_type = self._validate_file(
            file_data,
            filename,
            content_type,
        )

        vendor = (
            self.db.query(Vendor)
            .filter(
                Vendor.id == vendor_id,
                Vendor.organization_id == organization_id,
                Vendor.is_active.is_(True),
            )
            .first()
        )
        if vendor is None:
            raise LookupError("Active vendor was not found in this organization.")

        if purchase_order_id is not None:
            purchase_order = (
                self.db.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.id == purchase_order_id,
                    PurchaseOrder.organization_id == organization_id,
                    PurchaseOrder.vendor_id == vendor_id,
                )
                .first()
            )
            if purchase_order is None:
                raise LookupError(
                    "Purchase order was not found for the selected vendor "
                    "in this organization."
                )
            if purchase_order.status == "cancelled":
                raise ValueError("An invoice cannot be linked to a cancelled PO.")

        file_hash = hashlib.sha256(file_data).hexdigest()
        duplicate = self.repository.get_duplicate(
            organization_id,
            vendor_id,
            file_hash,
        )
        if duplicate is not None:
            raise ValueError("This invoice file has already been uploaded.")

        object_id = uuid.uuid4()
        extension = PurePath(safe_filename).suffix.lower()
        storage_key = (
            f"organizations/{organization_id}/invoices/"
            f"{object_id}{extension}"
        )

        invoice = Invoice(
            organization_id=organization_id,
            vendor_id=vendor_id,
            purchase_order_id=purchase_order_id,
            uploaded_by_id=uploaded_by_id,
            original_filename=safe_filename,
            content_type=validated_type,
            file_size_bytes=len(file_data),
            storage_key=storage_key,
            sha256_hash=file_hash,
            ocr_status="pending",
        )

        file_uploaded = False
        try:
            self.storage.upload_file(
                storage_key,
                file_data,
                validated_type,
            )
            file_uploaded = True

            self.db.add(invoice)
            self.db.commit()
            self.db.refresh(invoice)
            return invoice
        except Exception:
            self.db.rollback()
            if file_uploaded:
                try:
                    self.storage.delete_file(storage_key)
                except Exception:
                    pass
            raise

    def list_invoices(
        self,
        organization_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[Invoice], int]:
        invoices = self.repository.list_by_organization(
            organization_id,
            skip,
            limit,
        )
        total = self.repository.count_by_organization(organization_id)
        return invoices, total

    def get_invoice(
        self,
        invoice_id: UUID,
        organization_id: UUID,
    ) -> Invoice:
        invoice = self.repository.get_by_id(invoice_id, organization_id)
        if invoice is None:
            raise LookupError("Invoice not found.")
        return invoice

    def download_invoice(
        self,
        invoice_id: UUID,
        organization_id: UUID,
    ) -> tuple[bytes, Invoice]:
        invoice = self.get_invoice(invoice_id, organization_id)
        file_data = self.storage.download_file(invoice.storage_key)
        return file_data, invoice

    def extract_invoice(
        self,
        invoice_id: UUID,
        organization_id: UUID,
    ) -> Invoice:
        invoice = self.get_invoice(invoice_id, organization_id)

        invoice.ocr_status = "processing"
        invoice.ocr_error = None
        self.db.commit()
        self.db.refresh(invoice)

        try:
            file_data = self.storage.download_file(invoice.storage_key)
            result = self.ocr.extract(file_data, invoice.content_type)

            invoice.ocr_text = result["text"]
            invoice.ocr_data = result["fields"]
            invoice.ocr_status = "completed"
            invoice.ocr_error = None
        except Exception as exc:
            self.db.rollback()
            invoice = self.get_invoice(invoice_id, organization_id)
            invoice.ocr_status = "failed"
            invoice.ocr_error = str(exc)[:2000]
        self.db.commit()
        self.db.refresh(invoice)
        return invoice
