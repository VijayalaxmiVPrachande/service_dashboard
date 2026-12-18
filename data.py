"""Loading, cleaning, and aggregating service usage data."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

DATA_FILE = Path(__file__).with_name("service-usage.json")
EXPECTED_SERVICES = (
    "auth-api", "payments-api", "search", "notifications",
    "reports", "media-resize", "web-gateway", "ledger",
)


def clean_rows(source: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Return cleaned copies of rows and a human-readable audit log."""
    rows: list[dict[str, Any]] = []
    fixes: list[dict[str, str]] = []
    seen: set[str] = set()

    for original in source:
        row = dict(original)
        if row.get("service") == "Payments-API":
            row["service"] = "web-gateway"
            fixes.append({
                "type": "assumption",
                "message": "2026-10-19: relabeled Payments-API as web-gateway (assumption; request volume and metrics resemble web-gateway).",
            })

        key = json.dumps(row, sort_keys=True, separators=(",", ":"))
        if key in seen:
            fixes.append({
                "type": "duplicate",
                "message": f"{row['date']}: removed an exact duplicate {row['service']} row.",
            })
            continue
        seen.add(key)

        if row.get("cost_usd") is not None and row["cost_usd"] < 0:
            fixes.append({
                "type": "invalid_cost",
                "message": f"{row['date']} {row['service']}: excluded negative cost ${row['cost_usd']:.2f} from cost totals.",
            })
            row["cost_usd"] = None

        if row.get("p95_ms") is None:
            fixes.append({
                "type": "missing_latency",
                "message": f"{row['date']} {row['service']}: p95 latency is missing and excluded from latency calculations.",
            })

        rows.append(row)

    rows.sort(key=lambda item: (item["date"], item["service"]))
    return rows, fixes


def load_data(path: Path = DATA_FILE) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    return clean_rows(json.loads(path.read_text(encoding="utf-8")))


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    requests = sum(row["requests"] for row in rows)
    errors = sum(row["errors"] for row in rows)
    latency_rows = [row for row in rows if row["p95_ms"] is not None]
    costs = [row["cost_usd"] for row in rows if row["cost_usd"] is not None]
    cost = sum(costs)
    return {
        "requests": requests,
        "errors": errors,
        "error_rate": errors / requests if requests else None,
        # Daily p95s cannot be combined into a true fleet-wide percentile without
        # the underlying request latency distributions. Use request-weighted p95
        # as the dashboard's comparable roll-up and label it accordingly.
        "p95_ms": (
            sum(row["p95_ms"] * row["requests"] for row in latency_rows)
            / sum(row["requests"] for row in latency_rows)
            if latency_rows and sum(row["requests"] for row in latency_rows)
            else None
        ),
        "cost_usd": cost,
        "cost_per_1k": cost / requests * 1000 if requests else None,
    }


def trend_for(rows: list[dict[str, Any]], service: str, end_date: str) -> dict[str, Any]:
    """Compare the 7 complete days ending at end_date with the prior 7 days."""
    end = date.fromisoformat(end_date)
    recent_start = end - timedelta(days=6)
    prior_end = recent_start - timedelta(days=1)
    prior_start = prior_end - timedelta(days=6)

    def window(start: date, finish: date) -> list[dict[str, Any]]:
        return [r for r in rows if r["service"] == service and start <= date.fromisoformat(r["date"]) <= finish]

    previous = aggregate(window(prior_start, prior_end))
    recent = aggregate(window(recent_start, end))
    reasons: list[str] = []
    old_error, new_error = previous["error_rate"], recent["error_rate"]
    if old_error is not None and old_error > 0 and new_error is not None and new_error > old_error * 1.5:
        reasons.append(f"error rate {old_error * 100:.1f}% {chr(8594)} {new_error * 100:.1f}%")
    old_p95, new_p95 = previous["p95_ms"], recent["p95_ms"]
    if old_p95 is not None and old_p95 > 0 and new_p95 is not None and new_p95 > old_p95 * 1.3:
        reasons.append(f"p95 {old_p95:.0f} {chr(8594)} {new_p95:.0f} ms")
    return {"worsening": bool(reasons), "reasons": reasons}


def dashboard_data(
    rows: list[dict[str, Any]],
    fixes: list[dict[str, str]],
    start: str | None = None,
    end: str | None = None,
    service: str | None = None,
) -> dict[str, Any]:
    dates = sorted({row["date"] for row in rows})
    start, end = start or dates[0], end or dates[-1]
    selected = [r for r in rows if start <= r["date"] <= end] if start <= end else []
    services = [service] if service else list(EXPECTED_SERVICES)
    summaries = []
    for name in services:
        service_rows = [r for r in selected if r["service"] == name]
        trend_end = min(max(end, dates[0]), dates[-1])
        trend = trend_for(rows, name, trend_end) if selected else {"worsening": False, "reasons": []}
        summaries.append({"service": name, **aggregate(service_rows), **trend})

    by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in selected:
        if service is None or row["service"] == service:
            by_day[row["date"]].append(row)
    chart = [{"date": day, **aggregate(day_rows)} for day, day_rows in sorted(by_day.items())]
    totals = aggregate(selected if service is None else [r for r in selected if r["service"] == service])
    return {
        "start": start, "end": end, "available_dates": dates,
        "services": list(EXPECTED_SERVICES), "selected_service": service,
        "summary": totals, "service_summaries": summaries,
        "daily": chart, "quality_log": fixes,
    }
