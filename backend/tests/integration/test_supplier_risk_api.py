pytest_plugins = ("test_supplier_quotation_api",)

from decimal import Decimal


def test_supplier_risk_report_requires_authentication(client):
    response = client.get("/api/v1/supplier-risk")

    assert response.status_code == 401


def test_supplier_risk_report_returns_empty_organization_report(
    client,
    requester_headers,
):
    response = client.get(
        "/api/v1/supplier-risk?as_of_date=2027-01-02",
        headers=requester_headers,
    )

    assert response.status_code == 200, response.text

    body = response.json()

    assert body["as_of_date"] == "2027-01-02"
    assert body["supplier_count"] == 0
    assert body["suppliers"] == []
    assert Decimal(str(body["price_anomaly_threshold_percentage"])) == Decimal("20.00")
    assert body["minimum_historical_observations"] == 3


def test_supplier_risk_report_rejects_invalid_as_of_date(
    client,
    requester_headers,
):
    response = client.get(
        "/api/v1/supplier-risk?as_of_date=not-a-date",
        headers=requester_headers,
    )

    assert response.status_code == 422
