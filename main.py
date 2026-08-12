"""
Demand Forecasting System — FastAPI Backend
Serves the BI dashboard and all REST API endpoints.
"""

import os
import sys
import json
from typing import Optional

sys.path.insert(0, os.path.dirname(__file__))

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates


app = FastAPI(
    title="Demand Forecasting System",
    description="Retail demand forecasting with DW + BI dashboard",
    version="1.0.0",
)

BASE_DIR = os.path.dirname(__file__)

templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "templates"))
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")

# ── Check DB exists ────────────────────────────────────────────────────────────
DB_PATH = os.path.join(os.path.dirname(__file__), "db", "demand_forecasting.db")

def _check_db():
    if not os.path.exists(DB_PATH):
        raise HTTPException(
            status_code=503,
            detail="Database not initialized. Please run: python setup.py"
        )


# ── Frontend ───────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    db_ready = os.path.exists(DB_PATH)
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"db_ready": db_ready}
    )


# ── Health ─────────────────────────────────────────────────────────────────────

@app.get("/api/health")
async def health():
    return {"status": "ok", "db_exists": os.path.exists(DB_PATH)}


# ── KPIs ───────────────────────────────────────────────────────────────────────

@app.get("/api/kpis")
async def kpis():
    _check_db()
    from src.analytics import get_kpis
    return get_kpis()


# ── Sales Trends ───────────────────────────────────────────────────────────────

@app.get("/api/sales/monthly")
async def sales_monthly():
    _check_db()
    from src.analytics import get_monthly_trend
    return get_monthly_trend()


@app.get("/api/sales/quarterly")
async def sales_quarterly():
    _check_db()
    from src.analytics import get_quarterly_trend
    return get_quarterly_trend()


@app.get("/api/sales/weekly")
async def sales_weekly(store_id: Optional[int] = None):
    _check_db()
    from src.analytics import get_weekly_trend
    return get_weekly_trend(store_id)


@app.get("/api/sales/seasonal")
async def sales_seasonal():
    _check_db()
    from src.analytics import get_seasonal_sales
    return get_seasonal_sales()


@app.get("/api/sales/holiday-impact")
async def holiday_impact():
    _check_db()
    from src.analytics import get_holiday_impact
    return get_holiday_impact()


# ── Store Performance ──────────────────────────────────────────────────────────

@app.get("/api/stores/top")
async def top_stores(limit: int = 10):
    _check_db()
    from src.analytics import get_top_stores
    return get_top_stores(limit)


@app.get("/api/stores/by-region")
async def stores_by_region():
    _check_db()
    from src.analytics import get_sales_by_region
    return get_sales_by_region()


@app.get("/api/stores/by-tier")
async def stores_by_tier():
    _check_db()
    from src.analytics import get_sales_by_tier
    return get_sales_by_tier()


@app.get("/api/stores/yoy")
async def stores_yoy():
    _check_db()
    from src.analytics import get_yoy_comparison
    return get_yoy_comparison()


# ── Economic Analysis ──────────────────────────────────────────────────────────

@app.get("/api/economics/trend")
async def economics_trend():
    _check_db()
    from src.analytics import get_economic_trend
    return get_economic_trend()


@app.get("/api/economics/imf")
async def imf_cpi(category: str = "All Items"):
    _check_db()
    from src.analytics import get_imf_cpi_trend
    return get_imf_cpi_trend(category)


@app.get("/api/economics/imf-categories")
async def imf_categories():
    _check_db()
    from src.analytics import get_imf_categories
    return get_imf_categories()


# ── Weather Impact ─────────────────────────────────────────────────────────────

@app.get("/api/weather/temperature-impact")
async def temperature_impact():
    _check_db()
    from src.analytics import get_weather_sales_correlation
    return get_weather_sales_correlation()


@app.get("/api/weather/scatter")
async def weather_scatter():
    _check_db()
    from src.analytics import get_temp_sales_scatter
    return get_temp_sales_scatter()


@app.get("/api/weather/fuel-impact")
async def fuel_impact():
    _check_db()
    from src.analytics import get_fuel_sales_correlation
    return get_fuel_sales_correlation()


# ── Forecasts ──────────────────────────────────────────────────────────────────

@app.get("/api/forecast")
async def forecast(store_id: Optional[int] = None):
    _check_db()
    from src.analytics import get_forecasts
    return get_forecasts(store_id)


@app.get("/api/forecast/stores")
async def forecast_stores():
    _check_db()
    from src.analytics import get_forecast_stores
    return get_forecast_stores()


@app.get("/api/forecast/model-metrics")
async def model_metrics():
    _check_db()
    from src.ml import load_model
    artifact = load_model()
    if not artifact:
        raise HTTPException(status_code=404, detail="Model not trained yet")
    return {
        **artifact["metrics"],
        "trained_at": artifact["trained_at"],
        "top_features": artifact["feature_importance"].head(10).reset_index().rename(
            columns={"index": "feature", "feature_importance": "importance"}
        ).to_dict(orient="records") if hasattr(artifact["feature_importance"], "reset_index") else [],
    }


# ── Data Warehouse Schema ──────────────────────────────────────────────────────

@app.get("/api/schema")
async def dw_schema():
    _check_db()
    from src.analytics import get_schema_info
    return get_schema_info()


# ── SQL Queries reference ──────────────────────────────────────────────────────

@app.get("/api/sql-queries")
async def sql_queries():
    from src.analytics import SQL_QUERIES
    return SQL_QUERIES


# ── Run a named analytics query ─────────────────────────────────────────────────

@app.get("/api/run-query/{query_name}")
async def run_named_query(query_name: str):
    _check_db()
    from src.analytics import SQL_QUERIES, _q
    if query_name not in SQL_QUERIES:
        raise HTTPException(status_code=404, detail=f"Query '{query_name}' not found")
    return _q(SQL_QUERIES[query_name])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
