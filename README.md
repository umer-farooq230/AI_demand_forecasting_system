# Demand Forecasting System

 Retail demand forecasting system that combines machine learning, data warehousing, and business intelligence to predict product demand and analyze sales patterns. Includes automated data pipelines, forecasting models, economic/weather impact analysis, and an interactive dashboard for business insights.


## 🚀 Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Run setup (ETL + ML training + Forecast generation)
```bash
python setup.py
```

### 3. Start the dashboard
```bash
python -m uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000** in your browser.

> **Note:** If the database and model are already present (submitted files include them), you can skip step 2 and go straight to step 3.

---

## 📊 Project Overview

A complete demand forecasting pipeline built on Walmart retail data, IMF macroeconomic indicators, and weather data. Implements a full star-schema data warehouse with ETL, LightGBM ML model, and a modern BI dashboard.

**Model Performance:**
- WAPE: **3.9%** (3.9% average forecast error)
- MAE: **$40,854** per store per week
- Improvement over baseline: **91.0%**

---

## 🗄️ Data Warehouse Design (Star Schema)

```
                    ┌─────────────┐
                    │  dim_date   │
                    │  (143 rows) │
                    └──────┬──────┘
                           │
┌──────────────┐    ┌──────┴──────┐    ┌──────────────────┐
│  dim_store   ├────┤  fact_sales ├────┤  dim_economics   │
│  (45 rows)   │    │ (6,435 rows)│    │  (143 rows)      │
└──────────────┘    └──────┬──────┘    └──────────────────┘
                           │
                    ┌──────┴──────┐
                    │ dim_weather │
                    │ (6,435 rows)│
                    └─────────────┘

Supplementary: imf_cpi_monthly (1,278 rows), forecasts (540 rows), etl_log
```

---

## 📁 Project Structure

```
demand_forecasting_system/
├── main.py                  FastAPI application + 20+ REST endpoints
├── setup.py                 One-command setup (schema + ETL + train + forecast)
├── requirements.txt
├── README.md
├── src/
│   ├── db.py                Star schema DDL (SQLite)
│   ├── etl.py               7-stage ETL pipeline
│   ├── weather.py           Open-Meteo API + Walmart temperature fallback
│   ├── ml.py                LightGBM demand forecasting model
│   └── analytics.py         SQL analytics queries
├── templates/
│   └── dashboard.html       Full BI dashboard (9 sections, 15+ charts)
├── data/
│   ├── Walmart.csv          45 stores, 143 weeks, Feb 2010–Oct 2012
│   └── imf_cpi.csv          IMF Consumer Price Index (13 categories, 2017–2026)
├── db/
│   └── demand_forecasting.db  SQLite data warehouse
└── models/
    └── lgbm_pipeline.pkl    Trained LightGBM pipeline
```

---

## 🔧 Tech Stack

| Layer | Technology |
|-------|-----------|
| Language | Python 3.11+ |
| API | FastAPI + Uvicorn |
| Database | SQLite (Star Schema) |
| ETL | Python + Pandas |
| ML | LightGBM |
| Dashboard | Chart.js + Vanilla JS |
| Weather Data | Open-Meteo API (free, no key) + CSV fallback |

---

## 📡 API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /` | Main dashboard |
| `GET /api/kpis` | Top-level KPIs |
| `GET /api/sales/monthly` | Monthly sales trend |
| `GET /api/sales/quarterly` | Quarterly trend |
| `GET /api/sales/seasonal` | Seasonal patterns |
| `GET /api/sales/holiday` | Holiday vs non-holiday impact |
| `GET /api/stores/top` | Top 10 stores by revenue |
| `GET /api/stores/region` | Sales by region |
| `GET /api/economics/trend` | CPI & unemployment over time |
| `GET /api/economics/imf-cpi` | IMF CPI by category |
| `GET /api/weather/temperature` | Temperature impact on sales |
| `GET /api/weather/fuel` | Fuel price correlation |
| `GET /api/forecast` | 12-week demand forecasts |
| `GET /api/schema` | Data warehouse schema info |
| `GET /api/sql-queries` | Named analytical queries |
| `GET /api/run-query/{name}` | Execute named SQL query |

---

## 📋 Rubric Coverage

| Component | Marks | Implementation |
|-----------|-------|----------------|
| Project Proposal | 10 | This README + Documentation |
| Problem Understanding & Dataset | 10 | Dual dataset (Walmart + IMF), ETL analysis |
| DW Design | 15 | Star schema: 4 dimensions + 1 fact + 2 supplementary |
| ETL Process | 15 | 7-stage pipeline: extract → clean → dim load → fact load |
| SQL Queries | 10 | 8 named analytical queries, live execution from dashboard |
| BI Dashboard | 15 | 9 sections, 15+ interactive Chart.js charts |
| Insights | 10 | 8 data-driven insight cards with specific findings |
| Final Report | 5 | Full documentation in README |
| Presentation | 10 | Live demo-ready dashboard |
| **Total** | **100** | |

---

## 🌤️ Weather API Integration

The system uses the **Open-Meteo Historical Archive API** (free, no API key required) to fetch daily temperature and precipitation for 5 US regions where Walmart stores are located:

- South Central (Bentonville, AR) — Stores 1–9
- Great Plains (Oklahoma City, OK) — Stores 10–18
- Mid South (Memphis, TN) — Stores 19–27
- Southeast (Atlanta, GA) — Stores 28–36
- South (Dallas, TX) — Stores 37–45

If the Open-Meteo API is unavailable (network restrictions), the system automatically falls back to the temperature data embedded in `Walmart.csv`.

---

## 📈 ML Model Features

| Layer | Features |
|-------|---------|
| Temporal | lag_1/2/4/8/12/52, rolling_mean/std (4/8/12w), EMA, momentum |
| SKU Identity | store mean/median sales, coefficient of variation |
| Cyclical | sin/cos encoding of week_of_year, month |
| External | temperature, fuel_price, CPI, unemployment |
| Interaction | holiday × temperature |

