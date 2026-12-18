import json
from pathlib import Path

from data import aggregate, clean_rows, dashboard_data, load_data, trend_for

DATA_PATH = Path(__file__).parents[1] / "service-usage.json"


def test_exact_duplicate_is_removed_and_logged():
    row = {"date": "2026-10-12", "service": "payments-api", "region": "ap-south-1", "requests": 10, "errors": 1, "p95_ms": 20, "cost_usd": 2.0}
    rows, fixes = clean_rows([row, dict(row)])
    assert rows == [row]
    assert len([f for f in fixes if f["type"] == "duplicate"]) == 1


def test_negative_cost_is_excluded_and_logged():
    row = {"date": "2026-10-09", "service": "search", "region": "ap-southeast-1", "requests": 10, "errors": 2, "p95_ms": 30, "cost_usd": -4.0}
    rows, fixes = clean_rows([row])
    assert rows[0]["cost_usd"] is None
    assert aggregate(rows)["cost_usd"] == 0
    assert any(f["type"] == "invalid_cost" for f in fixes)


def test_null_latency_is_retained_and_logged():
    row = {"date": "2026-10-05", "service": "media-resize", "region": "us-east-1", "requests": 10, "errors": 2, "p95_ms": None, "cost_usd": 2.0}
    rows, fixes = clean_rows([row])
    assert len(rows) == 1 and rows[0]["p95_ms"] is None
    assert aggregate(rows)["p95_ms"] is None
    assert any(f["type"] == "missing_latency" for f in fixes)


def test_service_relabel_is_marked_as_assumption():
    row = {"date": "2026-10-19", "service": "Payments-API", "region": "ap-south-1", "requests": 588035, "errors": 737, "p95_ms": 46, "cost_usd": 147.03}
    rows, fixes = clean_rows([row])
    assert rows[0]["service"] == "web-gateway"
    assert len(fixes) == 1 and fixes[0]["type"] == "assumption"


def test_search_is_flagged_and_other_services_are_not():
    rows, _ = load_data(DATA_PATH)
    end_date = max(row["date"] for row in rows)
    assert trend_for(rows, "search", end_date)["worsening"] is True
    for service in {row["service"] for row in rows} - {"search"}:
        assert trend_for(rows, service, end_date)["worsening"] is False, service


def test_error_rate_uses_weighted_totals():
    rows = [
        {"date": "2026-10-01", "service": "auth-api", "region": "x", "requests": 100, "errors": 1, "p95_ms": 10, "cost_usd": 1},
        {"date": "2026-10-02", "service": "auth-api", "region": "x", "requests": 10, "errors": 5, "p95_ms": 10, "cost_usd": 1},
    ]
    assert aggregate(rows)["error_rate"] == 6 / 110


def test_p95_is_weighted_by_request_volume():
    rows = [
        {"date": "2026-10-01", "service": "auth-api", "region": "x", "requests": 100, "errors": 0, "p95_ms": 10, "cost_usd": 1},
        {"date": "2026-10-02", "service": "auth-api", "region": "x", "requests": 10, "errors": 0, "p95_ms": 100, "cost_usd": 1},
    ]
    assert aggregate(rows)["p95_ms"] == (100 * 10 + 10 * 100) / 110


def test_empty_or_reversed_date_range_returns_empty_metrics():
    rows, fixes = load_data(DATA_PATH)
    empty = dashboard_data(rows, fixes, "2026-11-01", "2026-11-03")
    reversed_range = dashboard_data(rows, fixes, "2026-10-20", "2026-10-10")
    for result in (empty, reversed_range):
        assert result["daily"] == []
        assert result["summary"]["requests"] == 0
        assert result["summary"]["p95_ms"] is None
