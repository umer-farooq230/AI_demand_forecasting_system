"""
ETL Pipeline — Extract, Transform, Load
Loads Walmart sales + IMF CPI + Weather data into the star schema.
"""

import sqlite3
import os
import sys
import pandas as pd
import numpy as np
from datetime import datetime

# Add parent to path so src imports work regardless of cwd
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.db import get_connection, DB_PATH
from src.weather import (
    fetch_all_region_weather, build_weekly_weather,
    categorize_temperature, categorize_fuel, get_store_region
)

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
WALMART_CSV = os.path.join(DATA_DIR, "Walmart.csv")
IMF_CSV     = os.path.join(DATA_DIR, "imf_cpi.csv")


# ── Helpers ────────────────────────────────────────────────────────────────────

def _log(conn, stage, rows, status, message=""):
    conn.execute(
        "INSERT INTO etl_log (stage, rows_processed, status, message, run_at) VALUES (?,?,?,?,?)",
        (stage, rows, status, message, datetime.utcnow().isoformat())
    )
    conn.commit()


def _season(month: int) -> str:
    if month in (12, 1, 2):  return "Winter"
    if month in (3, 4, 5):   return "Spring"
    if month in (6, 7, 8):   return "Summer"
    return "Fall"


def _fiscal_quarter(month: int, year: int) -> str:
    """Retail fiscal year (Feb start)."""
    fq = ((month - 2) % 12) // 3 + 1
    fy = year if month >= 2 else year - 1
    return f"FY{fy}-Q{fq}"


def _cpi_category(cpi: float) -> str:
    if cpi < 150: return "Low"
    if cpi < 175: return "Moderate"
    if cpi < 200: return "High"
    return "Very High"


def _unemployment_category(rate: float) -> str:
    if rate < 5:   return "Low"
    if rate < 7:   return "Moderate"
    if rate < 10:  return "High"
    return "Very High"


def _sales_tier(sales: float) -> str:
    if sales < 500_000:   return "Low"
    if sales < 1_000_000: return "Medium"
    if sales < 1_500_000: return "High"
    return "Very High"


# ── Stage 1: Extract & clean Walmart CSV ──────────────────────────────────────

def extract_walmart() -> pd.DataFrame:
    print("[ETL] Loading Walmart.csv...")
    df = pd.read_csv(WALMART_CSV)

    # Parse dates (DD-MM-YYYY format)
    df["Date"] = pd.to_datetime(df["Date"], format="%d-%m-%Y")

    # Sort by store then date
    df.sort_values(["Store", "Date"], inplace=True)
    df.reset_index(drop=True, inplace=True)

    # Basic cleaning
    df = df[df["Weekly_Sales"] > 0].copy()    # remove rare zero/negative rows
    df["Store"]        = df["Store"].astype(int)
    df["Holiday_Flag"] = df["Holiday_Flag"].astype(int)

    print(f"  → {len(df)} clean rows | {df['Store'].nunique()} stores | "
          f"{df['Date'].nunique()} weeks | "
          f"{df['Date'].min().date()} to {df['Date'].max().date()}")
    return df


# ── Stage 2: Load dim_date ─────────────────────────────────────────────────────

def load_dim_date(conn, df: pd.DataFrame):
    print("[ETL] Loading dim_date...")
    dates = df["Date"].drop_duplicates().sort_values()
    rows = []
    for d in dates:
        rows.append((
            int(d.strftime("%Y%m%d")),   # date_key: YYYYMMDD integer
            d.strftime("%Y-%m-%d"),
            d.year,
            d.quarter,
            d.month,
            d.strftime("%B"),
            d.isocalendar().week,
            d.weekday(),
            d.strftime("%A"),
            0,                            # is_holiday — updated from fact_sales
            _season(d.month),
            _fiscal_quarter(d.month, d.year),
        ))

    conn.executemany(
        """INSERT OR IGNORE INTO dim_date
           (date_key,full_date,year,quarter,month,month_name,week_of_year,
            day_of_week,day_name,is_holiday,season,fiscal_quarter)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        rows
    )
    conn.commit()

    # Mark holiday dates
    holiday_dates = df.loc[df["Holiday_Flag"] == 1, "Date"].dt.strftime("%Y-%m-%d").unique()
    for hd in holiday_dates:
        conn.execute("UPDATE dim_date SET is_holiday=1 WHERE full_date=?", (hd,))
    conn.commit()
    print(f"  → {len(rows)} date rows | {len(holiday_dates)} holiday weeks marked")
    return _log(conn, "dim_date", len(rows), "SUCCESS")


# ── Stage 3: Load dim_store ────────────────────────────────────────────────────

def load_dim_store(conn, df: pd.DataFrame):
    print("[ETL] Loading dim_store...")
    stores = sorted(df["Store"].unique())
    rows = []
    for store_id in stores:
        store_id = int(store_id)  # ensure Python int, not numpy int64
        region_info = get_store_region(store_id)
        # Size tier based on average weekly sales
        avg_sales = df.loc[df["Store"] == store_id, "Weekly_Sales"].mean()
        if avg_sales < 700_000:   size_tier = "Small"
        elif avg_sales < 1_200_000: size_tier = "Medium"
        else:                      size_tier = "Large"

        rows.append((
            store_id,
            region_info["region_name"],
            size_tier,
            region_info["lat"],
            region_info["lon"],
            region_info["city"],
        ))

    conn.executemany(
        """INSERT OR IGNORE INTO dim_store
           (store_id, region, size_tier, latitude, longitude, city)
           VALUES (?,?,?,?,?,?)""",
        rows
    )
    conn.commit()
    print(f"  → {len(rows)} stores")
    return _log(conn, "dim_store", len(rows), "SUCCESS")


# ── Stage 4: Load dim_weather (calls Open-Meteo API) ─────────────────────────

def load_dim_weather(conn, df: pd.DataFrame):
    print("[ETL] Loading dim_weather (calling Open-Meteo API)...")

    # Fetch from API
    api_weather = fetch_all_region_weather("2010-02-01", "2012-10-31")

    # Build weekly weather DataFrame
    weather_df = build_weekly_weather(df, api_weather)
    api_rows = len(weather_df[weather_df["data_source"] == "Open-Meteo API"])
    fb_rows  = len(weather_df[weather_df["data_source"] != "Open-Meteo API"])
    print(f"  → {api_rows} rows from Open-Meteo API | {fb_rows} rows from Walmart CSV fallback")

    rows = []
    for _, row in weather_df.iterrows():
        date_key  = int(row["date"].strftime("%Y%m%d"))
        store_key = conn.execute(
            "SELECT store_key FROM dim_store WHERE store_id=?", (int(row["store_id"]),)
        ).fetchone()
        if store_key is None:
            continue
        store_key = store_key[0]

        # Fuel price from Walmart CSV
        wp = df.loc[(df["Store"] == row["store_id"]) &
                    (df["Date"] == row["date"]), "Fuel_Price"]
        fuel_price = float(wp.iloc[0]) if not wp.empty else None

        rows.append((
            date_key,
            store_key,
            float(row["temperature_f"]),
            float(row["temperature_c"]),
            categorize_temperature(float(row["temperature_f"])),
            float(row["precipitation_mm"]) if row["precipitation_mm"] is not None else 0.0,
            fuel_price,
            categorize_fuel(fuel_price) if fuel_price else None,
            row["data_source"],
        ))

    conn.executemany(
        """INSERT OR IGNORE INTO dim_weather
           (date_key, store_key, temperature_f, temperature_c, temperature_cat,
            precipitation_mm, fuel_price, fuel_category, data_source)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        rows
    )
    conn.commit()
    print(f"  → {len(rows)} weather rows inserted")
    return _log(conn, "dim_weather", len(rows), "SUCCESS")


# ── Stage 5: Load dim_economics ───────────────────────────────────────────────

def load_dim_economics(conn, df: pd.DataFrame):
    print("[ETL] Loading dim_economics...")
    # One economics record per unique date (CPI/unemployment are same for same date)
    econ = df[["Date", "CPI", "Unemployment"]].drop_duplicates(subset="Date").copy()
    econ.sort_values("Date", inplace=True)

    rows = []
    for _, row in econ.iterrows():
        date_key = int(row["Date"].strftime("%Y%m%d"))
        rows.append((
            date_key,
            float(row["CPI"]),
            _cpi_category(float(row["CPI"])),
            float(row["Unemployment"]),
            _unemployment_category(float(row["Unemployment"])),
        ))

    conn.executemany(
        """INSERT OR IGNORE INTO dim_economics
           (date_key, cpi, cpi_category, unemployment_rate, unemployment_cat)
           VALUES (?,?,?,?,?)""",
        rows
    )
    conn.commit()
    print(f"  → {len(rows)} economics rows")
    return _log(conn, "dim_economics", len(rows), "SUCCESS")


# ── Stage 6: Load fact_sales ───────────────────────────────────────────────────

def load_fact_sales(conn, df: pd.DataFrame):
    print("[ETL] Loading fact_sales...")
    rows = []
    for _, row in df.iterrows():
        date_key  = int(row["Date"].strftime("%Y%m%d"))
        store_key = conn.execute(
            "SELECT store_key FROM dim_store WHERE store_id=?", (int(row["Store"]),)
        ).fetchone()
        if store_key is None:
            continue
        store_key = store_key[0]

        weather_key = conn.execute(
            "SELECT weather_key FROM dim_weather WHERE date_key=? AND store_key=?",
            (date_key, store_key)
        ).fetchone()
        weather_key = weather_key[0] if weather_key else None

        econ_key = conn.execute(
            "SELECT econ_key FROM dim_economics WHERE date_key=?", (date_key,)
        ).fetchone()
        econ_key = econ_key[0] if econ_key else None

        rows.append((
            date_key,
            store_key,
            weather_key,
            econ_key,
            float(row["Weekly_Sales"]),
            int(row["Holiday_Flag"]),
            _sales_tier(float(row["Weekly_Sales"])),
        ))

    conn.executemany(
        """INSERT OR IGNORE INTO fact_sales
           (date_key, store_key, weather_key, econ_key, weekly_sales, is_holiday, sales_tier)
           VALUES (?,?,?,?,?,?,?)""",
        rows
    )
    conn.commit()
    print(f"  → {len(rows)} fact rows")
    return _log(conn, "fact_sales", len(rows), "SUCCESS")


# ── Stage 7: Load IMF CPI supplementary ──────────────────────────────────────

def load_imf_cpi(conn):
    print("[ETL] Loading IMF CPI supplementary data...")
    df = pd.read_csv(IMF_CSV)

    # Filter: Monthly Index series
    monthly_idx = df[
        (df["FREQUENCY"] == "Monthly") &
        (df["TYPE_OF_TRANSFORMATION"] == "Index")
    ].copy()

    rows = []
    # Get monthly columns (format: YYYY-M##)
    time_cols = [c for c in df.columns if c.startswith("20") and "-M" in c]

    for _, row in monthly_idx.iterrows():
        category    = str(row["COICOP_1999"])
        series_code = str(row["SERIES_CODE"])
        for col in time_cols:
            val = row[col]
            if pd.isna(val):
                continue
            parts = col.split("-M")
            year  = int(parts[0])
            month = int(parts[1])
            period = col
            rows.append((period, year, month, float(val), category, series_code, "Monthly"))

    conn.executemany(
        """INSERT OR IGNORE INTO imf_cpi_monthly
           (period, year, month, cpi_value, category, series_code, frequency)
           VALUES (?,?,?,?,?,?,?)""",
        rows
    )
    conn.commit()
    print(f"  → {len(rows)} IMF CPI monthly rows ({monthly_idx['COICOP_1999'].nunique()} categories)")
    return _log(conn, "imf_cpi_monthly", len(rows), "SUCCESS")


# ── Main ETL orchestrator ─────────────────────────────────────────────────────

def run_etl():
    print("\n" + "="*60)
    print(" DEMAND FORECASTING SYSTEM — ETL PIPELINE")
    print("="*60)
    t0 = datetime.now()

    conn = get_connection()

    # Extract
    walmart_df = extract_walmart()

    # Load dimensions (order matters for FK integrity)
    load_dim_date(conn, walmart_df)
    load_dim_store(conn, walmart_df)
    load_dim_weather(conn, walmart_df)   # calls Open-Meteo API
    load_dim_economics(conn, walmart_df)

    # Load fact
    load_fact_sales(conn, walmart_df)

    # Supplementary
    load_imf_cpi(conn)

    elapsed = (datetime.now() - t0).total_seconds()
    print(f"\n[ETL] Complete in {elapsed:.1f}s")
    print("="*60 + "\n")
    conn.close()
    return walmart_df
