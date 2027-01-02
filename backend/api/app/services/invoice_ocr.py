import re
from io import BytesIO

import pypdfium2 as pdfium
import pytesseract
from PIL import Image, UnidentifiedImageError

from app.core.config import settings


MAX_PDF_PAGES = 20


class InvoiceOCRService:
    """Extracts text and unverified invoice candidates using Tesseract."""

    def __init__(self) -> None:
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd

    def extract(self, file_data: bytes, content_type: str) -> dict:
        try:
            if content_type == "application/pdf":
                text = self._extract_pdf(file_data)
            else:
                text = self._extract_image(file_data)

            return {
                "text": text.strip(),
                "fields": self._extract_candidate_fields(text),
            }
        except Exception as exc:
            raise RuntimeError(
                f"Invoice OCR extraction failed: {exc}"
            ) from exc

    def _extract_image(self, file_data: bytes) -> str:
        try:
            with Image.open(BytesIO(file_data)) as image:
                image.verify()

            with Image.open(BytesIO(file_data)) as image:
                return pytesseract.image_to_string(
                    image.convert("RGB")
                )
        except (UnidentifiedImageError, OSError) as exc:
            raise ValueError(
                "Uploaded image cannot be decoded."
            ) from exc

    def _extract_pdf(self, file_data: bytes) -> str:
        document = pdfium.PdfDocument(file_data)

        try:
            if len(document) > MAX_PDF_PAGES:
                raise ValueError(
                    f"PDF exceeds the {MAX_PDF_PAGES}-page OCR limit."
                )

            page_texts = []

            for page_index in range(len(document)):
                page = document[page_index]

                try:
                    text_page = page.get_textpage()
                    try:
                        page_text = text_page.get_text_range().strip()
                    finally:
                        text_page.close()

                    if not page_text:
                        bitmap = page.render(scale=2)
                        image = bitmap.to_pil()
                        page_text = pytesseract.image_to_string(
                            image.convert("RGB")
                        )

                    page_texts.append(page_text)
                finally:
                    page.close()

            return "\n".join(page_texts)
        finally:
            document.close()

    @staticmethod
    def _extract_candidate_fields(text: str) -> dict:
        fields = {}

        invoice_match = re.search(
            r"(?im)\b(?:invoice\s*(?:no|number|#)|inv\s*no)"
            r"\s*[:#\-]?\s*([A-Z0-9][A-Z0-9/\-]{2,})",
            text,
        )
        if invoice_match:
            fields["invoice_number"] = invoice_match.group(1).strip()

        date_pattern = (
            r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
            r"|\d{4}[/-]\d{1,2}[/-]\d{1,2})\b"
        )

        for field_name, label_pattern in (
            ("invoice_date", r"invoice\s*date|date\s*of\s*invoice"),
            ("due_date", r"due\s*date|payment\s*due"),
        ):
            match = re.search(
                rf"(?im)(?:{label_pattern})\s*[:\-]?\s*({date_pattern})",
                text,
            )
            if match:
                fields[field_name] = match.group(1)

        amount_patterns = {
            "total_amount": (
                r"(?im)\b(?:grand\s*total|total\s*amount|amount\s*due|"
                r"invoice\s*total|total)\s*[:\-]?\s*"
                r"(?:INR|Rs\.?|\u20b9|\$)?\s*([\d,]+(?:\.\d{1,2})?)"
            ),
            "subtotal": (
                r"(?im)\b(?:sub\s*total|subtotal)\s*[:\-]?\s*"
                r"(?:INR|Rs\.?|\u20b9|\$)?\s*([\d,]+(?:\.\d{1,2})?)"
            ),
            "tax_amount": (
                r"(?im)\b(?:tax\s*amount|total\s*tax|gst\s*amount)"
                r"\s*[:\-]?\s*(?:INR|Rs\.?|\u20b9|\$)?\s*"
                r"([\d,]+(?:\.\d{1,2})?)"
            ),
        }

        for field_name, pattern in amount_patterns.items():
            matches = re.findall(pattern, text)
            if matches:
                fields[field_name] = matches[-1].replace(",", "")

        if re.search(r"(?i)(INR|Rs\.?|\u20b9)", text):
            fields["currency_code"] = "INR"
        elif "$" in text:
            fields["currency_code"] = "USD"
        elif "\u20ac" in text:
            fields["currency_code"] = "EUR"

        fields["review_required"] = True
        return fields
