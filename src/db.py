"""
Data Warehouse Schema — Star Schema Design
Tables: dim_date, dim_store, dim_weather, dim_economics, fact_sales
Supplementary: imf_cpi_monthly, forecasts, etl_log
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "db", "demand_forecasting.db")


def get_connection():
    """Return a SQLite connection with row_factory enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def create_schema():
    """Create all dimension and fact tables (idempotent)."""
    conn = get_connection()
    cur = conn.cursor()

    # ─── Dimension: Date ───────────────────────────────────────────────────────
    cur.execute("""
    CREATE TABLE IF NOT EXISTS dim_date (
        date_key        INTEGER PRIMARY KEY,
        full_date       TEXT    NOT NULL UNIQUE,
        year            INTEGER NOT NULL,
        quarter         INTEGER NOT NULL,
        month           INTEGER NOT NULL,
        month_name      TEXT    NOT NULL,
        week_of_year    INTEGER NOT NULL,
        day_of_week     INTEGER NOT NULL,
        day_name        TEXT    NOT NULL,
        is_holiday      INTEGER NOT NULL DEFAULT 0,
        season          TEXT    NOT NULL,
        fiscal_quarter  TEXT    NOT NULL
    )
    """)

    # ─── Dimension: Store ──────────────────────────────────────────────────────
    cur.execute("""
    CREATE TABLE IF NOT EXISTS dim_store (
        store_key       INTEGER PRIMARY KEY,
        store_id        INTEGER NOT NULL UNIQUE,
        region          TEXT    NOT NULL,
        size_tier       TEXT    NOT NULL,
        latitude        REAL    NOT NULL,
        longitude       REAL    NOT NULL,
        city            TEXT    NOT NULL
    )
    """)

    # ─── Dimension: Weather ────────────────────────────────────────────────────
    cur.execute("""
    CREATE TABLE IF NOT EXISTS dim_weather (
        weather_key         INTEGER PRIMARY KEY,
        date_key            INTEGER NOT NULL,
        store_key           INTEGER NOT NULL,
        temperature_f       REAL,
        temperature_c       REAL,
        temperature_cat     TEXT,
        precipitation_mm    REAL,
        fuel_price          REAL,
        fuel_category       TEXT,
        data_source         TEXT    NOT NULL DEFAULT 'Walmart CSV',
        FOREIGN KEY (date_key)  REFERENCES dim_date(date_key),
        FOREIGN KEY (store_key) REFERENCES dim_store(store_key),
        UNIQUE (date_key, store_key)
    )
    """)

    # ─── Dimension: Economics ─────────────────────────────────────────────────
    cur.execute("""
    CREATE TABLE IF NOT EXISTS dim_economics (
        econ_key            INTEGER PRIMARY KEY,
        date_key            INTEGER NOT NULL UNIQUE,
        cpi                 REAL,
        cpi_category        TEXT,
        unemployment_rate   REAL,
        unemployment_cat    TEXT,
        FOREIGN KEY (date_key) REFERENCES dim_date(date_key)
    )
    """)

    # ─── Fact: Sales ──────────────────────────────────────────────────────────
    cur.execute("""
    CREATE TABLE IF NOT EXISTS fact_sales (
        sales_key       INTEGER PRIMARY KEY,
        date_key        INTEGER NOT NULL,
        store_key       INTEGER NOT NULL,
        weather_key     INTEGER,
        econ_key        INTEGER,
        weekly_sales    REAL    NOT NULL,
        is_holiday      INTEGER NOT NULL DEFAULT 0,
        sales_tier      TEXT    NOT NULL,
        FOREIGN KEY (date_key)  REFERENCES dim_date(date_key),
        FOREIGN KEY (store_key) REFERENCES dim_store(store_key),
        FOREIGN KEY (weather_key) REFERENCES dim_weather(weather_key),
        FOREIGN KEY (econ_key)  REFERENCES dim_economics(econ_key),
        UNIQUE (date_key, store_key)
    )
    """)

    # ─── Supplementary: IMF CPI Monthly ──────────────────────────────────────
    cur.execute("""
    CREATE TABLE IF NOT EXISTS imf_cpi_monthly (
        id              INTEGER PRIMARY KEY,
        period          TEXT    NOT NULL,
        year            INTEGER NOT NULL,
        month           INTEGER NOT NULL,
        cpi_value       REAL,
        category        TEXT    NOT NULL,
        series_code     TEXT,
        frequency       TEXT    NOT NULL DEFAULT 'Monthly'
    )
    """)

    # ─── Forecasts ────────────────────────────────────────────────────────────
    cur.execute("""
    CREATE TABLE IF NOT EXISTS forecasts (
        forecast_key    INTEGER PRIMARY KEY,
        store_id        INTEGER NOT NULL,
        forecast_date   TEXT    NOT NULL,
        predicted_sales REAL    NOT NULL,
        lower_bound     REAL,
        upper_bound     REAL,
        model_version   TEXT    NOT NULL DEFAULT 'lgbm_v1',
        created_at      TEXT    NOT NULL,
        UNIQUE (store_id, forecast_date)
    )
    """)

    # ─── ETL Log ──────────────────────────────────────────────────────────────
    cur.execute("""
    CREATE TABLE IF NOT EXISTS etl_log (
        log_id          INTEGER PRIMARY KEY,
        stage           TEXT    NOT NULL,
        rows_processed  INTEGER,
        status          TEXT    NOT NULL,
        message         TEXT,
        run_at          TEXT    NOT NULL
    )
    """)

    conn.commit()
    conn.close()
    print("[DB] Schema created successfully.")


def drop_all():
    """Drop all tables — used for fresh reload."""
    conn = get_connection()
    cur = conn.cursor()
    tables = [
        "fact_sales", "dim_weather", "dim_economics",
        "dim_date", "dim_store", "imf_cpi_monthly",
        "forecasts", "etl_log"
    ]
    for t in tables:
        cur.execute(f"DROP TABLE IF EXISTS {t}")
    conn.commit()
    conn.close()
    print("[DB] All tables dropped.")
