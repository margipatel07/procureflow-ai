from decimal import Decimal

from sqlalchemy.orm import Session

from app.repositories.quotation_comparison import (
    QuotationComparisonRepository,
)


class QuotationComparisonService:
    def __init__(self, db: Session):
        self.repository = QuotationComparisonRepository(db)

    def compare_quotations(self, rfq_id, organization_id):
        rfq = self.repository.get_rfq(
            rfq_id=rfq_id,
            organization_id=organization_id,
        )

        if rfq is None:
            raise LookupError("RFQ not found")

        rfq_items = self.repository.list_rfq_items(rfq.id)
        quotation_rows = self.repository.list_submitted_quotations(
            rfq_id=rfq.id,
            organization_id=organization_id,
        )

        quotations = [
            {"quotation": quotation, "vendor_name": vendor_name}
            for quotation, vendor_name in quotation_rows
        ]

        lowest_total = min(
            (row["quotation"].total_amount for row in quotations),
            default=None,
        )

        lowest_total_quotation_id = None

        if lowest_total is not None:
            lowest_total_quotation_id = next(
                row["quotation"].id
                for row in quotations
                if row["quotation"].total_amount == lowest_total
            )

        quotation_responses = []

        for row in quotations:
            quotation = row["quotation"]

            quotation_responses.append({
                "quotation_id": quotation.id,
                "vendor_id": quotation.vendor_id,
                "vendor_name": row["vendor_name"],
                "quotation_number": quotation.quotation_number,
                "currency_code": quotation.currency_code,
                "quotation_date": quotation.quotation_date,
                "valid_until": quotation.valid_until,
                "delivery_lead_time_days": quotation.delivery_lead_time_days,
                "payment_terms": quotation.payment_terms,
                "delivery_terms": quotation.delivery_terms,
                "subtotal": quotation.subtotal,
                "tax_amount": quotation.tax_amount,
                "total_amount": quotation.total_amount,
                "submitted_at": quotation.submitted_at,
                "is_lowest_total": (
                    lowest_total is not None
                    and quotation.total_amount == lowest_total
                ),
            })

        item_responses = []

        for rfq_item in rfq_items:
            matching_lines = []

            for row in quotations:
                quotation = row["quotation"]

                matching_line = next(
                    (
                        item
                        for item in quotation.items
                        if item.rfq_item_id == rfq_item.id
                    ),
                    None,
                )

                if matching_line is not None:
                    matching_lines.append({
                        "quotation_id": quotation.id,
                        "vendor_id": quotation.vendor_id,
                        "vendor_name": row["vendor_name"],
                        "quoted_quantity": matching_line.quoted_quantity,
                        "unit_price": matching_line.unit_price,
                        "tax_rate": matching_line.tax_rate,
                        "line_subtotal": matching_line.line_subtotal,
                        "tax_amount": matching_line.tax_amount,
                        "line_total": matching_line.line_total,
                    })

            lowest_unit_price = min(
                (line["unit_price"] for line in matching_lines),
                default=None,
            )
            lowest_line_total = min(
                (line["line_total"] for line in matching_lines),
                default=None,
            )

            for line in matching_lines:
                line["is_lowest_unit_price"] = (
                    lowest_unit_price is not None
                    and line["unit_price"] == lowest_unit_price
                )
                line["is_lowest_line_total"] = (
                    lowest_line_total is not None
                    and line["line_total"] == lowest_line_total
                )

            item_responses.append({
                "rfq_item_id": rfq_item.id,
                "line_number": rfq_item.line_number,
                "item_name": rfq_item.item_name,
                "category": rfq_item.category,
                "description": rfq_item.description,
                "specifications": rfq_item.specifications,
                "quantity": rfq_item.quantity,
                "unit_of_measure": rfq_item.unit_of_measure,
                "quotations": matching_lines,
            })

        return {
            "rfq_id": rfq.id,
            "rfq_number": rfq.rfq_number,
            "rfq_title": rfq.title,
            "currency_code": rfq.currency_code,
            "quotation_count": len(quotation_responses),
            "lowest_total_quotation_id": lowest_total_quotation_id,
            "quotations": quotation_responses,
            "items": item_responses,
        }
