# Service operations dashboard

A small FastAPI dashboard for the 30 days of service usage in `service-usage.json`. It opens on an all-services watchlist; choose a service to focus the summary numbers and chart, or use the date inputs to narrow the reporting range.

## Run

Install Python 3.10 or newer, then from this folder run:

```bash
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:8000>. The page loads Chart.js from jsDelivr, so chart rendering needs an internet connection.

## What the dashboard shows

- Error rate is total errors divided by total requests, never an average of daily rates.
- The headline and table show request-weighted p95: available daily p95 measurements weighted by each row's request volume. This is a practical roll-up from daily aggregates, not a percentile recomputed from raw request latencies, which are not in the source data. Missing values are skipped.
- Cost per 1k requests uses valid costs only. A negative cost is excluded.
- The trend flag compares the seven calendar days ending on the selected end date with the previous seven days. It flags error rate increases above 50% or p95 increases above 30%, with the comparison shown next to the service. For example, `error rate 1.0% to 3.1%`.
- The Data quality box appears above the metric cards and lists every correction. The `Payments-API` to `web-gateway` relabel is explicitly marked as an assumption.
- Services over the alert thresholds appear first in the watchlist. A short alert summary above the cards names the flagged services and reasons.
- Empty and reversed date ranges produce an empty dashboard state rather than an error. Clearing a date input restores that range boundary to the available data.

## Data cleaning

Cleaning runs when the app starts and does not modify the source JSON. One exact duplicate is removed; negative cost is set to unavailable; null p95 values remain missing; and the anomalous `Payments-API` row on 2026-10-19 is relabeled as `web-gateway` as an assumption based on its request volume and metrics. All actions are shown in the page's Data quality box.

## Tests

```bash
python -m pytest
```
