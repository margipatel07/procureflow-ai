from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from app.services.supplier_risk import SupplierRiskService


def make_service():
    return SupplierRiskService(db=None)


def make_delivery_row(
    order_id,
    supplier_id,
    order_item_id,
    expected_date,
    ordered_quantity,
    vendor_name="Test Supplier",
    receipt_date=None,
    received_quantity=None,
):
    purchase_order = SimpleNamespace(
        id=order_id,
        vendor_id=supplier_id,
        expected_delivery_date=expected_date,
    )

    purchase_order_item = (
        SimpleNamespace(
            id=order_item_id,
            quantity=Decimal(str(ordered_quantity)),
        )
        if order_item_id is not None
        else None
    )

    goods_receipt = (
        SimpleNamespace(received_date=receipt_date)
        if receipt_date is not None
        else None
    )

    goods_receipt_item = (
        SimpleNamespace(
            quantity_received=Decimal(str(received_quantity))
        )
        if received_quantity is not None
        else None
    )

    return (
        purchase_order,
        purchase_order_item,
        vendor_name,
        goods_receipt,
        goods_receipt_item,
    )


def make_price_row(observed_date, price, document_id=None):
    return SimpleNamespace(
        quotation_id=document_id or uuid4(),
        vendor_id=uuid4(),
        vendor_name="Test Supplier",
        quotation_number=f"Q-{observed_date}",
        quotation_date=observed_date,
        currency_code="INR",
        quantity=Decimal("10"),
        unit_price=Decimal(str(price)),
        unit_of_measure="Kg",
        catalogue_item_id=uuid4(),
        catalogue_item_name="Steel",
    )


def test_delivery_assessment_handles_partial_receipts_and_overdue_orders():
    service = make_service()
    supplier_id = uuid4()

    completed_order_id = uuid4()
    completed_line_id = uuid4()

    pending_order_id = uuid4()
    pending_line_id = uuid4()

    partial_order_id = uuid4()
    partial_line_id = uuid4()

    no_expected_date_order_id = uuid4()
    no_expected_date_line_id = uuid4()

    rows = [
        # One order completed through two receipts.
        make_delivery_row(
            completed_order_id, supplier_id, completed_line_id,
            date(2027, 1, 5), 10, receipt_date=date(2027, 1, 2),
            received_quantity=4,
        ),
        make_delivery_row(
            completed_order_id, supplier_id, completed_line_id,
            date(2027, 1, 5), 10, receipt_date=date(2027, 1, 5),
            received_quantity=6,
        ),

        # No receipt: pending and overdue.
        make_delivery_row(
            pending_order_id, supplier_id, pending_line_id,
            date(2027, 1, 4), 10,
        ),

        # Some quantity received: partial and overdue.
        make_delivery_row(
            partial_order_id, supplier_id, partial_line_id,
            date(2027, 1, 4), 10, receipt_date=date(2027, 1, 3),
            received_quantity=3,
        ),

        # Completed order without an expected date.
        make_delivery_row(
            no_expected_date_order_id, supplier_id,
            no_expected_date_line_id, None, 5,
            receipt_date=date(2027, 1, 4), received_quantity=5,
        ),
    ]

    result = service._build_delivery_assessments(
        rows,
        date(2027, 1, 6),
    )

    delivery = result[supplier_id]["delivery"]

    assert delivery["total_issued_orders"] == 4
    assert delivery["completed_with_expected_date"] == 1
    assert delivery["on_time_orders"] == 1
    assert delivery["delayed_orders"] == 0
    assert delivery["partially_received_orders"] == 1
    assert delivery["pending_orders"] == 1
    assert delivery["overdue_orders"] == 2
    assert delivery["completed_without_expected_date"] == 1
    assert delivery["on_time_delivery_rate"] == Decimal("100.00")


def test_price_assessment_detects_anomaly_and_excludes_future_observations():
    service = make_service()

    supplier_id = uuid4()
    catalogue_item_id = uuid4()

    def row(observed_date, price):
        return SimpleNamespace(
            quotation_id=uuid4(),
            vendor_id=supplier_id,
            vendor_name="Test Supplier",
            quotation_number=f"Q-{observed_date}",
            quotation_date=observed_date,
            currency_code="INR",
            quantity=Decimal("10"),
            unit_price=Decimal(str(price)),
            unit_of_measure="Kg",
            catalogue_item_id=catalogue_item_id,
            catalogue_item_name="Steel",
        )

    rows = [
        row(date(2027, 1, 1), 100),
        row(date(2027, 1, 2), 110),
        row(date(2027, 1, 3), 90),
        row(date(2027, 1, 5), 125),
        row(date(2027, 1, 6), 500),  # Must not affect the report.
    ]

    result = service._build_price_assessments(
        rows,
        "submitted_quotation",
        date(2027, 1, 5),
    )

    assert len(result) == 1

    assessment = result[0]["assessment"]

    assert assessment["historical_observation_count"] == 3
    assert assessment["historical_median_unit_price"] == Decimal("100")
    assert assessment["current_unit_price"] == Decimal("125")
    assert assessment["deviation_percentage"] == Decimal("25.00")
    assert assessment["direction"] == "higher"
    assert assessment["assessment_status"] == "anomaly"


def test_price_assessment_reports_insufficient_history():
    service = make_service()
    supplier_id = uuid4()
    catalogue_item_id = uuid4()

    def row(observed_date, price):
        return SimpleNamespace(
            quotation_id=uuid4(),
            vendor_id=supplier_id,
            vendor_name="Test Supplier",
            quotation_number=f"Q-{observed_date}",
            quotation_date=observed_date,
            currency_code="INR",
            quantity=Decimal("10"),
            unit_price=Decimal(str(price)),
            unit_of_measure="Kg",
            catalogue_item_id=catalogue_item_id,
            catalogue_item_name="Steel",
        )

    rows = [
        row(date(2027, 1, 1), 100),
        row(date(2027, 1, 2), 110),
        row(date(2027, 1, 3), 150),
    ]

    result = service._build_price_assessments(
        rows,
        "submitted_quotation",
        date(2027, 1, 3),
    )

    assert len(result) == 1

    assessment = result[0]["assessment"]

    assert assessment["historical_observation_count"] == 2
    assert assessment["historical_median_unit_price"] is None
    assert assessment["deviation_percentage"] is None
    assert assessment["assessment_status"] == "insufficient_history"
