from __future__ import annotations

from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from data import dashboard_data, load_data

app = FastAPI(title="Service Operations Dashboard")
ROWS, FIXES = load_data()
PAGE = Path(__file__).with_name("index.html")


@app.get("/api/dashboard")
def get_dashboard(
    start: str | None = None,
    end: str | None = None,
    service: str | None = None,
):
    dates = sorted({row["date"] for row in ROWS})
    start = start or dates[0]
    end = end or dates[-1]
    if service is not None and service not in {row["service"] for row in ROWS}:
        raise HTTPException(status_code=400, detail="Unknown service.")
    return dashboard_data(ROWS, FIXES, start, end, service)


@app.get("/", response_class=HTMLResponse)
def index():
    return PAGE.read_text(encoding="utf-8")


if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
