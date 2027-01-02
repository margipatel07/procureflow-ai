from collections import defaultdict
from datetime import date
from decimal import Decimal
from statistics import median
from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.supplier_risk import SupplierRiskRepository


class SupplierRiskService:
    PRICE_ANOMALY_THRESHOLD = Decimal("20.00")
    MINIMUM_HISTORICAL_OBSERVATIONS = 3
    PERCENTAGE_SCALE = Decimal("0.01")

    def __init__(self, db: Session):
        self.repository = SupplierRiskRepository(db)

    @staticmethod
    def _empty_delivery_assessment():
        return {
            "total_issued_orders": 0,
            "completed_with_expected_date": 0,
            "on_time_orders": 0,
            "delayed_orders": 0,
            "partially_received_orders": 0,
            "pending_orders": 0,
            "overdue_orders": 0,
            "completed_without_expected_date": 0,
            "on_time_delivery_rate": None,
        }

    @staticmethod
    def _median(values):
        ordered = sorted(values)
        count = len(ordered)
        middle = count // 2

        if count % 2:
            return ordered[middle]

        return (ordered[middle - 1] + ordered[middle]) / Decimal("2")

    @staticmethod
    def _uom_key(value):
        return (value or "").strip().casefold()

    def _build_delivery_assessments(self, rows, as_of_date):
        orders = {}

        for (
            purchase_order,
            purchase_order_item,
            vendor_name,
            goods_receipt,
            goods_receipt_item,
        ) in rows:
            order_id = purchase_order.id

            if order_id not in orders:
                orders[order_id] = {
                    "purchase_order": purchase_order,
                    "vendor_name": vendor_name,
                    "lines": {},
                }

            if purchase_order_item is None:
                continue

            line_id = purchase_order_item.id

            if line_id not in orders[order_id]["lines"]:
                orders[order_id]["lines"][line_id] = {
                    "ordered_quantity": purchase_order_item.quantity,
                    "receipts": [],
                }

            if goods_receipt is not None and goods_receipt_item is not None:
                orders[order_id]["lines"][line_id]["receipts"].append(
                    {
                        "received_date": goods_receipt.received_date,
                        "quantity": goods_receipt_item.quantity_received,
                    }
                )

        supplier_assessments = {}

        for order_data in orders.values():
            purchase_order = order_data["purchase_order"]
            supplier_id = purchase_order.vendor_id

            if supplier_id not in supplier_assessments:
                supplier_assessments[supplier_id] = {
                    "supplier_id": supplier_id,
                    "supplier_name": order_data["vendor_name"],
                    "delivery": self._empty_delivery_assessment(),
                }

            delivery = supplier_assessments[supplier_id]["delivery"]
            delivery["total_issued_orders"] += 1

            lines = order_data["lines"]
            all_lines_complete = bool(lines)
            any_quantity_received = False
            completion_dates = []

            for line in lines.values():
                ordered_quantity = line["ordered_quantity"]
                receipts = sorted(
                    line["receipts"],
                    key=lambda receipt: receipt["received_date"],
                )

                cumulative_quantity = Decimal("0")
                line_completion_date = None

                for receipt in receipts:
                    cumulative_quantity += receipt["quantity"]

                    if receipt["quantity"] > 0:
                        any_quantity_received = True

                    if (
                        line_completion_date is None
                        and cumulative_quantity >= ordered_quantity
                    ):
                        line_completion_date = receipt["received_date"]

                if line_completion_date is None:
                    all_lines_complete = False
                else:
                    completion_dates.append(line_completion_date)

            expected_date = purchase_order.expected_delivery_date

            if all_lines_complete and completion_dates:
                completion_date = max(completion_dates)

                if expected_date is None:
                    delivery["completed_without_expected_date"] += 1
                else:
                    delivery["completed_with_expected_date"] += 1

                    if completion_date <= expected_date:
                        delivery["on_time_orders"] += 1
                    else:
                        delivery["delayed_orders"] += 1

            else:
                if any_quantity_received:
                    delivery["partially_received_orders"] += 1
                else:
                    delivery["pending_orders"] += 1

                if expected_date is not None and expected_date < as_of_date:
                    delivery["overdue_orders"] += 1

        for assessment in supplier_assessments.values():
            delivery = assessment["delivery"]
            denominator = delivery["completed_with_expected_date"]

            if denominator:
                delivery["on_time_delivery_rate"] = (
                    Decimal(delivery["on_time_orders"])
                    * Decimal("100")
                    / Decimal(denominator)
                ).quantize(self.PERCENTAGE_SCALE)

        return supplier_assessments

    def _build_price_assessments(self, rows, source, as_of_date):
        groups = defaultdict(list)

        for row in rows:
            observed_date = (
                row.quotation_date
                if source == "submitted_quotation"
                else row.order_date
            )
            if observed_date > as_of_date:
                continue
            quantity = Decimal(str(row.quantity))
            currency = (row.currency_code or "").strip().upper()
            uom = self._uom_key(row.unit_of_measure)

            key = (
                row.vendor_id,
                row.catalogue_item_id,
                currency,
                uom,
                quantity,
            )

            groups[key].append(row)

        assessments = []

        for group_rows in groups.values():
            group_rows.sort(
                key=lambda row: (
                    row.quotation_date
                    if source == "submitted_quotation"
                    else row.order_date,
                    str(
                        row.quotation_id
                        if source == "submitted_quotation"
                        else row.purchase_order_id
                    ),
                )
            )

            latest_date = (
                group_rows[-1].quotation_date
                if source == "submitted_quotation"
                else group_rows[-1].order_date
            )

            historical_rows = [
                row
                for row in group_rows
                if (
                    row.quotation_date
                    if source == "submitted_quotation"
                    else row.order_date
                ) < latest_date
            ]

            latest_rows = [
                row
                for row in group_rows
                if (
                    row.quotation_date
                    if source == "submitted_quotation"
                    else row.order_date
                ) == latest_date
            ]

            historical_prices = [
                Decimal(str(row.unit_price))
                for row in historical_rows
            ]

            for current in latest_rows:
                current_price = Decimal(str(current.unit_price))
                historical_count = len(historical_prices)

                historical_median = None
                deviation = None
                direction = None

                if (
                    historical_count
                    < self.MINIMUM_HISTORICAL_OBSERVATIONS
                ):
                    assessment_status = "insufficient_history"

                else:
                    historical_median = self._median(historical_prices)

                    if historical_median <= 0:
                        assessment_status = "not_comparable"
                    else:
                        difference = current_price - historical_median

                        deviation = (
                            difference
                            / historical_median
                            * Decimal("100")
                        ).quantize(self.PERCENTAGE_SCALE)

                        if difference > 0:
                            direction = "higher"
                        elif difference < 0:
                            direction = "lower"

                        if abs(deviation) >= self.PRICE_ANOMALY_THRESHOLD:
                            assessment_status = "anomaly"
                        else:
                            assessment_status = "normal"

                if source == "submitted_quotation":
                    document_id = current.quotation_id
                    document_number = current.quotation_number
                    observed_at = current.quotation_date
                else:
                    document_id = current.purchase_order_id
                    document_number = current.po_number
                    observed_at = current.order_date

                assessments.append({
                    "supplier_id": current.vendor_id,
                    "supplier_name": current.vendor_name,
                    "assessment": {
                        "source": source,
                        "catalogue_item_id": current.catalogue_item_id,
                        "catalogue_item_name": current.catalogue_item_name,
                        "currency_code": (
                            current.currency_code.strip().upper()
                        ),
                        "unit_of_measure": current.unit_of_measure,
                        "comparison_quantity": Decimal(
                            str(current.quantity)
                        ),
                        "current_unit_price": current_price,
                        "historical_median_unit_price": historical_median,
                        "deviation_percentage": deviation,
                        "direction": direction,
                        "historical_observation_count": historical_count,
                        "assessment_status": assessment_status,
                        "threshold_percentage": self.PRICE_ANOMALY_THRESHOLD,
                        "current_document_id": document_id,
                        "current_document_number": document_number,
                        "observed_at": observed_at,
                    },
                })

        return assessments

    def generate_report(self, organization_id: UUID, as_of_date=None):
        analysis_date = as_of_date or date.today()

        delivery_rows = (
            self.repository.get_issued_purchase_orders_with_receipts(
                organization_id
            )
        )

        quotation_rows = (
            self.repository.get_submitted_quotation_price_history(
                organization_id
            )
        )

        purchase_order_price_rows = (
            self.repository.get_issued_purchase_order_price_history(
                organization_id
            )
        )

        suppliers = self._build_delivery_assessments(
            delivery_rows,
            analysis_date,
        )

        price_assessments = (
            self._build_price_assessments(
                quotation_rows,
                "submitted_quotation",
                analysis_date,
            )
            + self._build_price_assessments(
                purchase_order_price_rows,
                "issued_purchase_order",
                analysis_date,
            )
        )

        for row in price_assessments:
            supplier_id = row["supplier_id"]

            if supplier_id not in suppliers:
                suppliers[supplier_id] = {
                    "supplier_id": supplier_id,
                    "supplier_name": row["supplier_name"],
                    "delivery": self._empty_delivery_assessment(),
                }

        for row in price_assessments:
            suppliers[row["supplier_id"]].setdefault(
                "price_assessments",
                [],
            ).append(row["assessment"])

        supplier_responses = []

        for supplier_id in sorted(suppliers, key=str):
            supplier = suppliers[supplier_id]

            supplier_responses.append({
                "supplier_id": supplier["supplier_id"],
                "supplier_name": supplier["supplier_name"],
                "delivery": supplier["delivery"],
                "price_assessments": supplier.get(
                    "price_assessments",
                    [],
                ),
            })

        return {
            "as_of_date": analysis_date,
            "supplier_count": len(supplier_responses),
            "price_anomaly_threshold_percentage": (
                self.PRICE_ANOMALY_THRESHOLD
            ),
            "minimum_historical_observations": (
                self.MINIMUM_HISTORICAL_OBSERVATIONS
            ),
            "suppliers": supplier_responses,
        }
