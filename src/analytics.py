"""
Analytics Module — SQL-based KPIs and Business Intelligence queries.
All queries run against the star schema in SQLite.
"""

import sqlite3
import pandas as pd
from src.db import get_connection


def _q(sql: str, params: tuple = ()) -> list[dict]:
    """Execute SQL and return list of dicts."""
    conn = get_connection()
    cur  = conn.execute(sql, params)
    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    conn.close()
    return rows


# ── KPIs ───────────────────────────────────────────────────────────────────────

def get_kpis() -> dict:
    """Top-level business KPIs for the dashboard header cards."""
    row = _q("""
        SELECT
            ROUND(SUM(weekly_sales) / 1e6, 2)           AS total_sales_millions,
            ROUND(AVG(weekly_sales), 0)                  AS avg_weekly_sales,
            COUNT(DISTINCT store_key)                    AS total_stores,
            COUNT(DISTINCT date_key)                     AS total_weeks,
            ROUND(
                (SUM(CASE WHEN is_holiday=1 THEN weekly_sales END) /
                 NULLIF(SUM(CASE WHEN is_holiday=1 THEN 1 END),0)) /
                (SUM(CASE WHEN is_holiday=0 THEN weekly_sales END) /
                 NULLIF(SUM(CASE WHEN is_holiday=0 THEN 1 END),0)) - 1, 4
            ) * 100                                      AS holiday_lift_pct,
            ROUND(MAX(weekly_sales), 0)                  AS peak_weekly_sales,
            ROUND(MIN(weekly_sales), 0)                  AS min_weekly_sales
        FROM fact_sales
    """)[0]
    return row


def get_top_stores(limit: int = 10) -> list[dict]:
    return _q(f"""
        SELECT
            ds.store_id,
            ds.region,
            ds.size_tier,
            ds.city,
            ROUND(SUM(fs.weekly_sales) / 1e6, 3)  AS total_sales_m,
            ROUND(AVG(fs.weekly_sales), 0)          AS avg_weekly_sales,
            ROUND(MAX(fs.weekly_sales), 0)          AS peak_sales,
            COUNT(*)                                AS weeks_active,
            ROUND(100.0 * SUM(fs.weekly_sales) /
                  (SELECT SUM(weekly_sales) FROM fact_sales), 2) AS sales_share_pct
        FROM fact_sales fs
        JOIN dim_store ds ON fs.store_key = ds.store_key
        GROUP BY ds.store_id
        ORDER BY total_sales_m DESC
        LIMIT {limit}
    """)


# ── Sales Trend ────────────────────────────────────────────────────────────────

def get_monthly_trend() -> list[dict]:
    """Monthly aggregated sales for the trend chart."""
    return _q("""
        SELECT
            dd.year,
            dd.month,
            dd.month_name,
            dd.year || '-' || PRINTF('%02d', dd.month) AS period,
            ROUND(SUM(fs.weekly_sales) / 1e6, 3)       AS total_sales_m,
            ROUND(AVG(fs.weekly_sales), 0)              AS avg_weekly_sales,
            COUNT(DISTINCT fs.store_key)                AS stores_active
        FROM fact_sales fs
        JOIN dim_date dd ON fs.date_key = dd.date_key
        GROUP BY dd.year, dd.month
        ORDER BY dd.year, dd.month
    """)


def get_quarterly_trend() -> list[dict]:
    return _q("""
        SELECT
            dd.year,
            dd.quarter,
            dd.year || '-Q' || dd.quarter AS period,
            ROUND(SUM(fs.weekly_sales) / 1e6, 3) AS total_sales_m,
            ROUND(AVG(fs.weekly_sales), 0)        AS avg_weekly_sales,
            SUM(fs.is_holiday)                    AS holiday_weeks
        FROM fact_sales fs
        JOIN dim_date dd ON fs.date_key = dd.date_key
        GROUP BY dd.year, dd.quarter
        ORDER BY dd.year, dd.quarter
    """)


def get_weekly_trend(store_id: int = None) -> list[dict]:
    where = f"AND ds.store_id = {store_id}" if store_id else ""
    return _q(f"""
        SELECT
            dd.full_date                          AS date,
            ROUND(SUM(fs.weekly_sales) / 1e3, 1) AS total_sales_k,
            dd.is_holiday
        FROM fact_sales fs
        JOIN dim_date  dd ON fs.date_key  = dd.date_key
        JOIN dim_store ds ON fs.store_key = ds.store_key
        WHERE 1=1 {where}
        GROUP BY dd.full_date
        ORDER BY dd.full_date
    """)


# ── Seasonal Analysis ──────────────────────────────────────────────────────────

def get_seasonal_sales() -> list[dict]:
    return _q("""
        SELECT
            dd.season,
            ROUND(AVG(fs.weekly_sales), 0)         AS avg_weekly_sales,
            ROUND(SUM(fs.weekly_sales) / 1e6, 2)   AS total_sales_m,
            COUNT(*)                                AS rows_count
        FROM fact_sales fs
        JOIN dim_date dd ON fs.date_key = dd.date_key
        GROUP BY dd.season
        ORDER BY avg_weekly_sales DESC
    """)


def get_holiday_impact() -> list[dict]:
    return _q("""
        SELECT
            fs.is_holiday,
            CASE WHEN fs.is_holiday=1 THEN 'Holiday Week' ELSE 'Regular Week' END AS week_type,
            ROUND(AVG(fs.weekly_sales), 0) AS avg_sales,
            COUNT(*)                       AS count,
            ROUND(SUM(fs.weekly_sales) / 1e6, 2) AS total_sales_m
        FROM fact_sales fs
        GROUP BY fs.is_holiday
    """)


# ── Store Performance ──────────────────────────────────────────────────────────

def get_sales_by_region() -> list[dict]:
    return _q("""
        SELECT
            ds.region,
            COUNT(DISTINCT ds.store_id)             AS store_count,
            ROUND(SUM(fs.weekly_sales) / 1e6, 2)    AS total_sales_m,
            ROUND(AVG(fs.weekly_sales), 0)           AS avg_weekly_sales
        FROM fact_sales fs
        JOIN dim_store ds ON fs.store_key = ds.store_key
        GROUP BY ds.region
        ORDER BY total_sales_m DESC
    """)


def get_sales_by_tier() -> list[dict]:
    return _q("""
        SELECT
            ds.size_tier,
            COUNT(DISTINCT ds.store_id)              AS store_count,
            ROUND(AVG(fs.weekly_sales), 0)           AS avg_weekly_sales,
            ROUND(SUM(fs.weekly_sales) / 1e6, 2)    AS total_sales_m
        FROM fact_sales fs
        JOIN dim_store ds ON fs.store_key = ds.store_key
        GROUP BY ds.size_tier
        ORDER BY avg_weekly_sales DESC
    """)


def get_yoy_comparison() -> list[dict]:
    """Year-over-year sales comparison by store."""
    return _q("""
        SELECT
            ds.store_id,
            dd.year,
            ROUND(SUM(fs.weekly_sales) / 1e6, 3)    AS annual_sales_m,
            ROUND(AVG(fs.weekly_sales), 0)           AS avg_weekly
        FROM fact_sales fs
        JOIN dim_date  dd ON fs.date_key  = dd.date_key
        JOIN dim_store ds ON fs.store_key = ds.store_key
        GROUP BY ds.store_id, dd.year
        ORDER BY ds.store_id, dd.year
    """)


# ── Economic Analysis ──────────────────────────────────────────────────────────

def get_economic_trend() -> list[dict]:
    return _q("""
        SELECT
            dd.full_date                 AS date,
            dd.year,
            dd.month,
            de.cpi,
            de.cpi_category,
            de.unemployment_rate,
            de.unemployment_cat,
            ROUND(AVG(fs.weekly_sales), 0) AS avg_sales
        FROM fact_sales fs
        JOIN dim_date       dd ON fs.date_key  = dd.date_key
        LEFT JOIN dim_economics de ON fs.econ_key  = de.econ_key
        GROUP BY dd.full_date
        ORDER BY dd.full_date
    """)


def get_imf_cpi_trend(category: str = "All Items") -> list[dict]:
    return _q("""
        SELECT period, year, month, cpi_value, category
        FROM imf_cpi_monthly
        WHERE category = ?
        ORDER BY year, month
    """, (category,))


def get_imf_categories() -> list[str]:
    rows = _q("SELECT DISTINCT category FROM imf_cpi_monthly ORDER BY category")
    return [r["category"] for r in rows]


# ── Weather Impact ─────────────────────────────────────────────────────────────

def get_weather_sales_correlation() -> list[dict]:
    return _q("""
        SELECT
            dw.temperature_cat,
            ROUND(AVG(fs.weekly_sales), 0) AS avg_sales,
            COUNT(*)                        AS observations,
            ROUND(AVG(dw.temperature_f), 1) AS avg_temp_f,
            ROUND(AVG(dw.fuel_price), 3)    AS avg_fuel
        FROM fact_sales fs
        JOIN dim_weather dw ON fs.weather_key = dw.weather_key
        GROUP BY dw.temperature_cat
        ORDER BY avg_temp_f
    """)


def get_temp_sales_scatter() -> list[dict]:
    """Sample for temperature vs sales scatter chart."""
    return _q("""
        SELECT
            ROUND(dw.temperature_f, 0) AS temp_f,
            ROUND(AVG(fs.weekly_sales), 0) AS avg_sales,
            COUNT(*) AS count
        FROM fact_sales fs
        JOIN dim_weather dw ON fs.weather_key = dw.weather_key
        GROUP BY ROUND(dw.temperature_f, 0)
        ORDER BY temp_f
    """)


def get_fuel_sales_correlation() -> list[dict]:
    return _q("""
        SELECT
            dw.fuel_category,
            ROUND(AVG(fs.weekly_sales), 0) AS avg_sales,
            COUNT(*) AS observations,
            ROUND(AVG(dw.fuel_price), 3)   AS avg_fuel_price
        FROM fact_sales fs
        JOIN dim_weather dw ON fs.weather_key = dw.weather_key
        GROUP BY dw.fuel_category
        ORDER BY avg_fuel_price
    """)


# ── Forecasts ──────────────────────────────────────────────────────────────────

def get_forecasts(store_id: int = None) -> list[dict]:
    where = f"WHERE store_id = {store_id}" if store_id else ""
    return _q(f"""
        SELECT store_id, forecast_date, predicted_sales,
               lower_bound, upper_bound, model_version
        FROM forecasts
        {where}
        ORDER BY store_id, forecast_date
    """)


def get_forecast_stores() -> list[int]:
    rows = _q("SELECT DISTINCT store_id FROM forecasts ORDER BY store_id")
    return [r["store_id"] for r in rows]


# ── Data Warehouse Schema Info ─────────────────────────────────────────────────

def get_schema_info() -> dict:
    conn = get_connection()
    cur  = conn.cursor()

    schema = {}
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tables = [r[0] for r in cur.fetchall()]

    for table in tables:
        cur.execute(f"PRAGMA table_info({table})")
        cols = cur.fetchall()
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        count = cur.fetchone()[0]
        schema[table] = {
            "row_count": count,
            "columns": [
                {"name": c[1], "type": c[2], "primary_key": bool(c[5])}
                for c in cols
            ]
        }

    conn.close()
    return schema


# ── SQL Analytics Queries (for report) ─────────────────────────────────────────

SQL_QUERIES = {
    "q1_total_sales_by_store": """
        -- Q1: Total sales and ranking by store
        SELECT ds.store_id, ds.region, ds.size_tier,
               ROUND(SUM(fs.weekly_sales)/1e6,3) AS total_sales_millions,
               RANK() OVER (ORDER BY SUM(fs.weekly_sales) DESC) AS rank
        FROM fact_sales fs JOIN dim_store ds ON fs.store_key=ds.store_key
        GROUP BY ds.store_id ORDER BY rank;
    """,
    "q2_holiday_vs_regular": """
        -- Q2: Holiday vs regular week sales comparison
        SELECT CASE WHEN is_holiday=1 THEN 'Holiday' ELSE 'Regular' END AS week_type,
               ROUND(AVG(weekly_sales),0) AS avg_sales,
               ROUND(SUM(weekly_sales)/1e6,2) AS total_sales_m,
               COUNT(*) AS week_count
        FROM fact_sales GROUP BY is_holiday;
    """,
    "q3_seasonal_trends": """
        -- Q3: Average sales by season
        SELECT dd.season, ROUND(AVG(fs.weekly_sales),0) AS avg_weekly_sales,
               COUNT(*) AS observations
        FROM fact_sales fs JOIN dim_date dd ON fs.date_key=dd.date_key
        GROUP BY dd.season ORDER BY avg_weekly_sales DESC;
    """,
    "q4_weather_impact": """
        -- Q4: Sales by temperature category
        SELECT dw.temperature_cat,
               ROUND(AVG(dw.temperature_f),1) AS avg_temp_f,
               ROUND(AVG(fs.weekly_sales),0) AS avg_sales
        FROM fact_sales fs JOIN dim_weather dw ON fs.weather_key=dw.weather_key
        GROUP BY dw.temperature_cat ORDER BY avg_temp_f;
    """,
    "q5_yoy_growth": """
        -- Q5: Year-over-year sales growth
        WITH yearly AS (
            SELECT dd.year,
                   ROUND(SUM(fs.weekly_sales)/1e6,3) AS total_sales_m
            FROM fact_sales fs JOIN dim_date dd ON fs.date_key=dd.date_key
            GROUP BY dd.year
        )
        SELECT year, total_sales_m,
               ROUND(100.0*(total_sales_m - LAG(total_sales_m) OVER (ORDER BY year))
                     / LAG(total_sales_m) OVER (ORDER BY year), 2) AS growth_pct
        FROM yearly;
    """,
    "q6_top_10_weeks": """
        -- Q6: Top 10 highest-revenue weeks
        SELECT dd.full_date, dd.is_holiday, dd.season,
               ROUND(SUM(fs.weekly_sales)/1e6,3) AS total_sales_m
        FROM fact_sales fs JOIN dim_date dd ON fs.date_key=dd.date_key
        GROUP BY dd.full_date
        ORDER BY total_sales_m DESC LIMIT 10;
    """,
    "q7_unemployment_sales": """
        -- Q7: Sales grouped by unemployment category
        SELECT de.unemployment_cat,
               ROUND(AVG(de.unemployment_rate),2) AS avg_unemployment,
               ROUND(AVG(fs.weekly_sales),0) AS avg_sales,
               COUNT(*) AS observations
        FROM fact_sales fs JOIN dim_economics de ON fs.econ_key=de.econ_key
        GROUP BY de.unemployment_cat ORDER BY avg_unemployment;
    """,
    "q8_cpi_sales": """
        -- Q8: Sales grouped by CPI category
        SELECT de.cpi_category,
               ROUND(AVG(de.cpi),2) AS avg_cpi,
               ROUND(AVG(fs.weekly_sales),0) AS avg_sales
        FROM fact_sales fs JOIN dim_economics de ON fs.econ_key=de.econ_key
        GROUP BY de.cpi_category ORDER BY avg_cpi;
    """,
}
